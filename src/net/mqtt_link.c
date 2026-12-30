/*
 * mqtt_link.c - see mqtt_link.h.
 *
 * Notes about lwIP 2.2.1 mqtt.c that shaped this file:
 *  - Callbacks run inside lwIP processing, so they only set flags; ml_poll() acts on them.
 *  - It always uses a clean session, so the broker never queues commands for an offline
 *    board and the subscription is repeated after every connect.
 *  - It has no timeout for the TCP handshake: ML_STEP_TIMEOUT_MS covers connect + subscribe.
 *  - Closing over a dead link would leave PCBs waiting for FIN acknowledgments, so this
 *    file aborts (RST) instead; mqtt_tcp_err_cb then cleans up and reports the close.
 *  - A completely full output ring looks empty to it: out_room() always leaves space.
 *  - QoS 1 publishes are not repeated after a reconnect. Lost telemetry appears as a gap in
 *    seq; status is published again on every connect; a client without an ack must treat
 *    the result as unknown.
 */
#include "mqtt_link.h"
#include "mini_printf.h"
#include "lwip/apps/mqtt.h"
#include "lwip/apps/mqtt_priv.h"
#include "lwip/altcp.h"
#include "lwip/ip_addr.h"
#include <string.h>

#define ML_KEEPALIVE_S      15u
#define ML_STEP_TIMEOUT_MS  10000u
#define ML_TOPIC_MAX        64u

ml_stats_t g_ml_stats;

static ml_cfg_t s_cfg;
static mqtt_client_t s_client;
static ip_addr_t s_addr;
static ml_state_t s_state;
static char s_topic[ML__CHANNELS][ML_TOPIC_MAX], s_topic_cmd[ML_TOPIC_MAX], s_client_id[24];
static char s_session[WM_SESSION_MAX + 1], s_will[WM_WILL_MAX + 1];
static uint32_t s_session_n, s_step_ms, s_retry_ms;
static bool s_retry_wait, s_have_addr;
static volatile bool f_connected, f_closed, f_sub_ok, f_sub_fail;

static char s_rx[WM_CMD_MAX_LEN];
static size_t s_rx_len;
static bool s_rx_ours, s_rx_over;

static void note(const char *what, int code) { if (s_cfg.on_log) s_cfg.on_log(what, code); }

/* ---- lwIP callbacks (flags and copies only) ---------------------------------------- */
static void conn_cb(mqtt_client_t *c, void *arg, mqtt_connection_status_t st)
{
    (void)c; (void)arg;
    if (st == MQTT_CONNECT_ACCEPTED) {
        f_connected = true;
    } else {
        g_ml_stats.last_reason = (int)st;
        f_closed = true;
    }
}

static void sub_cb(void *arg, err_t err)
{
    if ((uintptr_t)arg != s_session_n) return;        /* answer for an older connection */
    if (err == ERR_OK) f_sub_ok = true;
    else f_sub_fail = true;
}

static void pub_cb(void *arg, err_t err)
{
    (void)arg;
    if (err == ERR_OK) g_ml_stats.pub_acked++;
    else g_ml_stats.pub_failed++;
}

static void in_publish(void *arg, const char *topic, u32_t tot_len)
{
    (void)arg;
    s_rx_len = 0;
    s_rx_ours = strcmp(topic, s_topic_cmd) == 0;
    s_rx_over = tot_len > sizeof s_rx;
    if (!s_rx_ours) g_ml_stats.foreign_topic++;
}

static void in_data(void *arg, const u8_t *data, u16_t len, u8_t flags)
{
    (void)arg;
    if (!s_rx_ours) return;
    if (!s_rx_over) {
        if (len > sizeof s_rx - s_rx_len) {
            s_rx_over = true;
        } else if (len) {
            memcpy(s_rx + s_rx_len, data, len);
            s_rx_len += len;
        }
    }
    if (flags & MQTT_DATA_FLAG_LAST) {
        s_cfg.on_command(s_rx, s_rx_over ? 0 : s_rx_len, s_rx_over, s_session);
        s_rx_ours = false;
    }
}

/* ---- state machine ------------------------------------------------------------------- */
static void drop(uint32_t now, bool failed)
{
    if (s_client.conn) altcp_abort(s_client.conn);    /* -> mqtt_tcp_err_cb -> conn_cb */
    f_connected = f_closed = f_sub_ok = f_sub_fail = false;
    s_rx_ours = false;
    if (s_state == ML_READY) g_ml_stats.disconnects++;
    s_state = ML_IDLE;
    s_session[0] = '\0';
    if (failed) {
        g_ml_stats.failures++;
        g_ml_stats.consecutive_failures++;
    }
    /* At least one second, also after a clean drop: a broker that accepts and immediately
     * closes (for example a duplicate client id) must not cause a reconnect storm. */
    s_retry_ms = now + wm_backoff_ms(g_ml_stats.consecutive_failures ? g_ml_stats.consecutive_failures : 1u);
    s_retry_wait = true;
}

static void start_connect(uint32_t now)
{
    s_session_n++;
    sig_snprintf(s_session, sizeof s_session, "%s-%lu", s_cfg.id.boot_id, (unsigned long)s_session_n);
    s_cfg.id.session = s_session;
    f_connected = f_closed = f_sub_ok = f_sub_fail = false;
    struct mqtt_connect_client_info_t ci;
    memset(&ci, 0, sizeof ci);
    ci.client_id = s_client_id;
    ci.client_user = s_cfg.user;
    ci.client_pass = s_cfg.pass;
    ci.keep_alive = ML_KEEPALIVE_S;
    if (wm_json_will(s_will, sizeof s_will, &s_cfg.id) > 0) {
        ci.will_topic = s_topic[ML_STATUS];
        ci.will_msg = s_will;
        ci.will_qos = 1;
        ci.will_retain = 1;
    }
    mqtt_set_inpub_callback(&s_client, in_publish, in_data, NULL);
    s_state = ML_CONNECTING;
    s_step_ms = now;
    err_t e = mqtt_client_connect(&s_client, &s_addr, s_cfg.port, conn_cb, NULL, &ci);
    if (e != ERR_OK) {
        note("connect_start_failed", (int)e);
        drop(now, true);
    }
}

static bool mk_topic(char *out, const char *leaf)
{
    int n = sig_snprintf(out, ML_TOPIC_MAX, "%s/%s/%s", s_cfg.topic_root, s_cfg.id.device_id, leaf);
    return n > 0 && n < (int)ML_TOPIC_MAX;
}

bool ml_init(const ml_cfg_t *cfg)
{
    s_cfg = *cfg;
    s_cfg.id.session = s_session;
    s_state = ML_IDLE;
    s_retry_wait = false;
    /* "auto": no address yet; ml_set_broker() supplies the one from a verified announcement. */
    bool discover = cfg->host && strcmp(cfg->host, "auto") == 0;
    s_have_addr = !discover && cfg->host && ipaddr_aton(cfg->host, &s_addr);
    int n = sig_snprintf(s_client_id, sizeof s_client_id, "%s", cfg->id.device_id);
    return (discover || s_have_addr) && n > 0 && n < (int)sizeof s_client_id &&
           mk_topic(s_topic[ML_TELEMETRY], "telemetry") && mk_topic(s_topic[ML_STATUS], "status") &&
           mk_topic(s_topic[ML_ACK], "ack") && mk_topic(s_topic_cmd, "cmd/indicator");
}

void ml_poll(uint32_t now, bool net_up)
{
    if (!net_up) {
        if (s_state != ML_IDLE) {
            note("network_down", (int)s_state);
            drop(now, false);
        }
        return;
    }
    if (s_state != ML_IDLE && f_closed) {
        note(s_state == ML_READY ? "disconnected" : "connect_failed", g_ml_stats.last_reason);
        drop(now, s_state != ML_READY);
        return;
    }
    switch (s_state) {
    case ML_IDLE:
        if (!s_have_addr) return;
        if (s_retry_wait && !wm_time_reached(now, s_retry_ms)) return;
        s_retry_wait = false;
        start_connect(now);
        return;
    case ML_CONNECTING:
        if (f_connected) {
            err_t e = mqtt_subscribe(&s_client, s_topic_cmd, 1, sub_cb, (void *)(uintptr_t)s_session_n);
            if (e != ERR_OK) {
                note("subscribe_failed", (int)e);
                drop(now, true);
                return;
            }
            s_state = ML_SUBSCRIBING;
            s_step_ms = now;
            return;
        }
        break;
    case ML_SUBSCRIBING:
        if (f_sub_ok) {
            s_state = ML_READY;
            g_ml_stats.connects_ok++;
            g_ml_stats.consecutive_failures = 0;
            note("ready", (int)s_session_n);
            if (s_cfg.on_ready) s_cfg.on_ready();
            return;
        }
        if (f_sub_fail) {
            note("subscribe_refused", 0);
            drop(now, true);
            return;
        }
        break;
    case ML_READY:
        return;
    }
    if ((uint32_t)(now - s_step_ms) >= ML_STEP_TIMEOUT_MS) {
        note("timeout", (int)s_state);
        drop(now, true);
    }
}

bool ml_set_broker(const char *ip, uint16_t port, uint32_t now)
{
    ip_addr_t a;
    if (!ip || !ipaddr_aton(ip, &a) || port == 0) return false;
    bool same = s_have_addr && port == s_cfg.port &&
                ip4_addr_get_u32(ip_2_ip4(&a)) == ip4_addr_get_u32(ip_2_ip4(&s_addr));
    if (same) return true;
    if (s_state != ML_IDLE) {
        note("broker_changed", (int)s_state);
        drop(now, false);
    }
    s_addr = a;
    s_cfg.port = port;
    s_have_addr = true;
    s_retry_wait = false;                              /* try the new address at once */
    g_ml_stats.consecutive_failures = 0;
    return true;
}

bool ml_has_broker(void) { return s_have_addr; }

ml_state_t ml_state(void) { return s_state; }
const char *ml_session(void) { return s_session; }

static size_t out_room(void)
{
    const struct mqtt_ringbuf_t *rb = &s_client.output;
    size_t used = (size_t)((rb->put + MQTT_OUTPUT_RINGBUF_SIZE - rb->get) % MQTT_OUTPUT_RINGBUF_SIZE);
    return MQTT_OUTPUT_RINGBUF_SIZE - used;
}

bool ml_publish(ml_channel_t ch, const char *payload, size_t len, bool retain)
{
    if (s_state != ML_READY || f_closed || (unsigned)ch >= ML__CHANNELS || len == 0 || len > WM_JSON_MAX) return false;
    if (out_room() < len + ML_TOPIC_MAX + 32u) {      /* header, ids, later PUBACK/PINGREQ */
        g_ml_stats.pub_refused++;
        return false;
    }
    if (mqtt_publish(&s_client, s_topic[ch], payload, (u16_t)len, 1, retain ? 1 : 0, pub_cb, NULL) != ERR_OK) {
        g_ml_stats.pub_refused++;
        return false;
    }
    g_ml_stats.published++;
    return true;
}
