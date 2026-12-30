/*
 * task_net.c - the only task that calls the RW007 driver, lwIP and the MQTT client.
 *
 * Wi-Fi bring-up may block this task for up to about 35 s. Sensing, control and display do
 * not wait for it: they only use queues with zero timeout towards this task.
 * Telemetry that cannot be published is counted (telemetry_unsent) and visible as a gap in
 * seq. It is not buffered, because InfluxDB timestamps are assigned on arrival.
 *
 * Broker address: WM_MQTT_HOST is an IPv4 literal, or "auto". With WM_BEACON_KEY the task listens on
 * UDP 41883 for the laptop's signed announcement (src/core/wm_beacon.h) and follows the newest
 * verified address, so a new DHCP address for the laptop does not need a new image.
 */
#include "app.h"
#include "bsp.h"
#include "i2c_buses.h"
#include "mini_printf.h"
#include "mqtt_link.h"
#include "net_port.h"
#include "wm_beacon.h"
#include <string.h>

char g_broker_ip[16];                     /* written by this task only; shown on the LCD */
volatile uint8_t g_broker_src;            /* BROKER_NONE / BROKER_FIXED / BROKER_BEACON */

#if defined(WM_SECRETS_SYNTHETIC)
#include "wm_secrets_synthetic.h"
#define HAVE_SECRETS 1
#elif __has_include("wm_secrets.h")
#include "wm_secrets.h"
#define HAVE_SECRETS 1
#endif

#ifdef HAVE_SECRETS
static char s_json[WM_JSON_MAX];
static bool s_status_due;
static uint32_t s_status_ms, s_last_seq, s_rejected_busy;

static void on_command(const char *payload, size_t len, bool oversize, const char *session)
{
    static ctl_msg_t m;
    memset(&m, 0, sizeof m);
    m.kind = CTL_COMMAND;
    m.t_ms = bm_time_ms();
    m.t_us = bm_time_us();
    m.oversize = oversize;
    m.len = (uint16_t)len;
    memcpy(m.payload, payload, len);                        /* len <= WM_CMD_MAX_LEN (mqtt_link.c) */
    sig_snprintf(m.session, sizeof m.session, "%s", session);
    if (xQueueSend(g_ctl_q, &m, 0) == pdTRUE) return;
    /* Control queue full: reject with the last known actual state instead of staying silent. */
    g_ctl_drops++;
    s_rejected_busy++;
    wm_command_t c;
    wm_indicator_t ind = {0};
    out_msg_t out = {.kind = OUT_ACK};
    (void)wm_command_parse(payload, oversize ? 0 : len, &c);
    (void)xQueuePeek(g_ind_mb, &ind, 0);
    memcpy(out.ack.cmd_id, c.cmd_id, sizeof out.ack.cmd_id);
    out.ack.action = c.action;
    out.ack.reason = WM_REJ_BUSY;
    out.ack.actual = ind.actual;
    out.ack.source = ind.source;
    out.ack.uptime_ms = m.t_ms;
    if (xQueueSend(g_out_q, &out, 0) != pdTRUE) g_out_drops++;
}

static void on_ready(void) { s_status_due = true; }

#ifdef WM_BEACON_KEY
#include "lwip/pbuf.h"
#include "lwip/udp.h"
static uint8_t s_bkey[WM_BEACON_KEY_LEN];
static struct udp_pcb *s_bpcb;
static char s_bmsg[WM_BEACON_MAX_LEN];
static uint16_t s_blen;
static bool s_bnew;
static wm_broker_sel_t s_bsel;
static uint32_t s_brej_log_ms;

/* lwIP callback, inside net_service(): copy only. A datagram arriving before the previous one was
 * checked is dropped; the laptop repeats its announcement every 2 s. */
static void beacon_rx(void *arg, struct udp_pcb *pcb, struct pbuf *p, const ip_addr_t *addr, u16_t port)
{
    (void)arg; (void)pcb; (void)addr; (void)port;
    if (!s_bnew && p->tot_len <= sizeof s_bmsg) {
        s_blen = pbuf_copy_partial(p, s_bmsg, p->tot_len, 0);
        s_bnew = true;
    }
    pbuf_free(p);
}

static void beacon_service(uint32_t now)
{
    if (!s_bpcb) {                                         /* lwIP is initialised by the first bring-up */
        s_bpcb = udp_new();
        if (!s_bpcb) return;
        if (udp_bind(s_bpcb, IP_ANY_TYPE, WM_BEACON_PORT) != ERR_OK) {
            udp_remove(s_bpcb);
            s_bpcb = NULL;
            return;
        }
        udp_recv(s_bpcb, beacon_rx, NULL);
        bm_log("#BROKER,listening,port=%u", (unsigned)WM_BEACON_PORT);
    }
    if (!s_bnew) return;
    wm_beacon_t b;
    wm_bc_result_t r = wm_beacon_parse(s_bmsg, s_blen, s_bkey, sizeof s_bkey, &b);
    s_bnew = false;
    if (r != WM_BC_OK) {
        s_bsel.rejected++;
        if ((uint32_t)(now - s_brej_log_ms) >= 10000u) {    /* at most one line per 10 s */
            bm_log("#BROKER,rejected,reason=%d,rejected=%lu", (int)r, (unsigned long)s_bsel.rejected);
            s_brej_log_ms = now;
        }
        return;
    }
    if (wm_broker_offer(&s_bsel, &b) != WM_SEL_CHANGED) return;
    char ip[16];
    wm_beacon_ip_text(b.ip, ip);
    if (!ml_set_broker(ip, b.port, now)) return;
    memcpy(g_broker_ip, ip, sizeof ip);
    g_broker_src = BROKER_BEACON;
    bm_log("#BROKER,source=beacon,ip=%s,port=%u,t=%lu,accepted=%lu,stale=%lu,rejected=%lu", ip, (unsigned)b.port,
           (unsigned long)b.t, (unsigned long)s_bsel.accepted, (unsigned long)s_bsel.stale,
           (unsigned long)s_bsel.rejected);
}
#endif
static void on_log(const char *what, int code) { bm_log("#MQTT,%s,code=%d,session=%s", what, code, ml_session()); }

static wm_ident_t ident(void)
{
    return (wm_ident_t){.device_id = WM_DEVICE_ID, .src = "device", .boot_id = g_boot_id, .session = ml_session()};
}

static void fill_sys(wm_sys_t *y, const wm_indicator_t *ind)
{
    *y = (wm_sys_t){
        .heap_free = (uint32_t)xPortGetFreeHeapSize(), .heap_min = (uint32_t)xPortGetMinimumEverFreeHeapSize(),
        .stack_min_words = g_stack_min_words, .sensor_late_max_us = g_t_sensor.late_max_us,
        .queue_drops = g_ctl_drops + g_out_drops, .log_drops = bm_console_dropped(),
        .i2c_errors = g_i2c2_errors + g_swi2c_errors,
        .mqtt_reconnects = g_ml_stats.connects_ok ? g_ml_stats.connects_ok - 1u : 0u,
        .wifi_disconnects = g_net_stats.disconnects, .telemetry_unsent = g_tel_unsent,
        .rejected_msgs = ind->rejected + s_rejected_busy,
    };
}

static void send_status(uint32_t now)
{
    const wm_fwinfo_t fw = {.fw = FW_VERSION, .build = __DATE__ " " __TIME__, .reset_cause = g_reset_cause,
                            .modules = g_modules};
    wm_sample_t live = {0};
    wm_indicator_t ind = {0};
    wm_ident_t id = ident();
    (void)xQueuePeek(g_live_mb, &live, 0);
    (void)xQueuePeek(g_ind_mb, &ind, 0);
    int n = wm_json_status(s_json, sizeof s_json, &id, &fw, &ind, live.faults | (ind.fault ? WM_F_INDICATOR : 0u),
                           live.moving, live.motion_events, now);
    if (n > 0 && ml_publish(ML_STATUS, s_json, (size_t)n, true)) {
        s_status_due = false;
        s_status_ms = now;
    }
}

static void send_telemetry(void)
{
    wm_sample_t s;
    if (xQueueReceive(g_tel_mb, &s, 0) != pdTRUE) return;
    g_tel_unsent += s.seq - s_last_seq - 1u;               /* overwritten while this task was blocked */
    s_last_seq = s.seq;
    wm_indicator_t ind = {0};
    wm_sys_t sys;
    wm_ident_t id = ident();
    (void)xQueuePeek(g_ind_mb, &ind, 0);
    if (ind.fault) s.faults |= WM_F_INDICATOR;
    fill_sys(&sys, &ind);
    int n = wm_json_telemetry(s_json, sizeof s_json, &id, &s, &ind, &sys);
    bool sent = n > 0 && ml_publish(ML_TELEMETRY, s_json, (size_t)n, false);
    if (!sent) g_tel_unsent++;
    bm_log("#TEL,seq=%lu,len=%d,sent=%d,t=%.2f,rh=%.2f,lux=%.1f,prox=%u,peak_g=%.3f,snd=%.1f,valid=%d%d%d%d%d,"
           "faults=%02lx",
           (unsigned long)s.seq, n, sent ? 1 : 0, (double)s.temp_c, (double)s.rh_pct, (double)s.lux, s.prox,
           (double)s.peak_g, (double)s.sound_dbfs, s.env_ok, s.light_ok, s.prox_ok, s.imu_ok, s.sound_ok,
           (unsigned long)s.faults);
}

static void pump(uint32_t now)
{
    out_msg_t m;
    while (xQueuePeek(g_out_q, &m, 0) == pdTRUE) {
        if (m.kind == OUT_STATUS) {
            s_status_due = true;                           /* several requests become one message */
        } else {
            if (ml_state() != ML_READY) break;             /* acks wait for the reconnect */
            wm_ident_t id = ident();
            int n = wm_json_ack(s_json, sizeof s_json, &id, &m.ack);
            if (n > 0 && !ml_publish(ML_ACK, s_json, (size_t)n, false)) break;   /* retry on the next pass */
        }
        (void)xQueueReceive(g_out_q, &m, 0);
    }
    if (ml_state() == ML_READY && (s_status_due || (uint32_t)(now - s_status_ms) >= STATUS_PERIOD_MS))
        send_status(now);
    send_telemetry();
}

void task_net(void *arg)
{
    (void)arg;
    const ml_cfg_t cfg = {
        .host = WM_MQTT_HOST, .port = WM_MQTT_PORT, .user = WM_MQTT_USER, .pass = WM_MQTT_PASS,
        .topic_root = WM_TOPIC_ROOT, .id = {.device_id = WM_DEVICE_ID, .src = "device", .boot_id = g_boot_id},
        .on_command = on_command, .on_ready = on_ready, .on_log = on_log,
    };
    if (!ml_init(&cfg)) bm_fatal("mqtt configuration");
#ifdef WM_BEACON_KEY
    if (!wm_beacon_key_from_hex(WM_BEACON_KEY, s_bkey)) bm_fatal("beacon key");
#endif
    if (ml_has_broker()) {
        sig_snprintf(g_broker_ip, sizeof g_broker_ip, "%s", WM_MQTT_HOST);
        g_broker_src = BROKER_FIXED;
    }
#ifndef WM_BEACON_KEY
    else bm_fatal("WM_MQTT_HOST auto needs WM_BEACON_KEY");
#endif
    bm_log("#BROKER,mode=%s", ml_has_broker() ? "fixed" : "discover");
    wm_stall_t stall = {0};
    net_state_t last = NET_DOWN;
    for (;;) {
        if (net_state() != NET_UP) {
            ml_poll(bm_time_ms(), false);
            g_mqtt_ready = false;
            if (!net_bringup(WM_WIFI_SSID, WM_WIFI_PASS, 15000)) net_service(1000);
        } else {
            net_service(20);
#ifdef WM_BEACON_KEY
            beacon_service(bm_time_ms());
#endif
        }
        uint32_t now = bm_time_ms();
        net_state_t st = net_state();
        if (st != last) {
            bm_log("#NET,state=%d,joins=%lu,disconnects=%lu,resets=%lu", (int)st,
                   (unsigned long)g_net_stats.join_attempts, (unsigned long)g_net_stats.disconnects,
                   (unsigned long)g_net_stats.module_resets);
            last = st;
        }
        ml_poll(now, st == NET_UP);
        g_mqtt_ready = ml_state() == ML_READY;
        pump(now);
        /* Below NET_JOINED the rejoin policy in net_port.c is responsible; keep the stall timer reset. */
        if (wm_net_stalled(&stall, g_mqtt_ready || st < NET_JOINED, g_net_stats.rx_frames, now, NET_STALL_MS)) {
            bm_log("#NET,stalled,action=restart_rw007");
            ml_poll(now, false);
            net_restart();
        }
    }
}

#else  /* no include/wm_secrets.h: sensing and control still run; nothing is transmitted */
void task_net(void *arg)
{
    (void)arg;
    uint32_t last_seq = 0;
    bm_log("#NET,not_provisioned (run workbench.ps1 provision, then rebuild)");
    for (;;) {
        out_msg_t m;
        wm_sample_t s;
        while (xQueueReceive(g_out_q, &m, 0) == pdTRUE) { }
        if (xQueueReceive(g_tel_mb, &s, pdMS_TO_TICKS(100)) == pdTRUE) {
            g_tel_unsent += s.seq - last_seq;
            last_seq = s.seq;
            bm_log("#TEL,seq=%lu,sent=0,reason=not_provisioned,t=%.2f,rh=%.2f,lux=%.1f,prox=%u,faults=%02lx",
                   (unsigned long)s.seq, (double)s.temp_c, (double)s.rh_pct, (double)s.lux, s.prox,
                   (unsigned long)s.faults);
        }
    }
}
#endif
