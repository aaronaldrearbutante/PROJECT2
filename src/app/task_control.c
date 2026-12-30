/*
 * task_control.c - the only task that writes the outputs (LEDs, buzzer, RGB matrix).
 *
 * Indicator (yellow LED, PF11): OFF at boot; changed by MQTT ON/OFF commands and the UP key.
 * All requests arrive in one FIFO (g_ctl_q) and the last valid action wins (wm_control.c).
 * Keys:  UP = toggle indicator   DOWN = buzzer mute on/off
 *        LEFT = next LCD page    RIGHT = module self-test
 * Feedback: red LED on while moving, slow blink on a fault; buzzer: two short chirps when
 * movement starts (at most every 10 s); RGB matrix: red moving, magenta fault, amber
 * condition, blue no MQTT connection, green normal (low brightness).
 */
#include "app.h"
#include "board_io.h"
#include "bsp.h"
#include "ir_nec.h"
#include "led_matrix.h"
#include <string.h>

static void ind_write(void *ctx, bool on) { (void)ctx; led_set(LED_YELLOW, on); }
static bool ind_read(void *ctx) { (void)ctx; return led_read(LED_YELLOW); }

static wm_control_t s_ctl;
static uint32_t s_beep_ms;               /* start of the current chirp sequence */
static bool s_beeping, s_beeped;
static uint32_t s_matrix_test_ms;
static bool s_matrix_test;
static uint32_t s_matrix_color = 0xFFFFFFFFu;

static void publish_indicator(void)
{
    xQueueOverwrite(g_ind_mb, &s_ctl.ind);
    out_request_status();
}

static void chirp(uint32_t now)
{
    if (g_buzzer_muted) return;
    s_beeping = true;
    s_beep_ms = now;
}

static void on_key(const ctl_msg_t *m, uint32_t now)
{
    bm_log("#KEY,%s", key_name((key_id_t)m->key));
    switch ((key_id_t)m->key) {
    case KEY_UP:
        wm_control_local_toggle(&s_ctl);
        publish_indicator();
        bm_log("#IND,source=local,actual=%d,fault=%d", s_ctl.ind.actual ? 1 : 0, s_ctl.ind.fault ? 1 : 0);
        break;
    case KEY_DOWN:
        g_buzzer_muted = !g_buzzer_muted;
        bm_log("#BUZZER,muted=%d", g_buzzer_muted ? 1 : 0);
        break;
    case KEY_LEFT:
        g_page = (uint8_t)((g_page + 1u) % 2u);
        break;
    case KEY_RIGHT:
        s_matrix_test = true;
        s_matrix_test_ms = now;
        chirp(now);
        xTaskNotifyGive(g_task_health);
        break;
    default:
        break;
    }
}

static void on_command(const ctl_msg_t *m, uint32_t now)
{
    out_msg_t out = {.kind = OUT_ACK};
    uint32_t wait = bm_time_us() - m->t_us;
    if (wait > g_cmd_wait_max_us) g_cmd_wait_max_us = wait;
    wm_control_command(&s_ctl, m->payload, m->len, m->oversize, m->session, m->t_ms, now, &out.ack);
    if (xQueueSend(g_out_q, &out, 0) != pdTRUE) g_out_drops++;   /* the client reports "no ack" */
    xQueueOverwrite(g_ind_mb, &s_ctl.ind);
    if (out.ack.accepted || out.ack.reason == WM_REJ_OUTPUT_FAULT) out_request_status();
    bm_log("#CMD,id=%s,result=%s,reason=%s,actual=%d,wait_us=%lu", out.ack.cmd_id[0] ? out.ack.cmd_id : "-",
           out.ack.accepted ? "accepted" : "rejected", wm_reject_name(out.ack.reason), out.ack.actual ? 1 : 0,
           (unsigned long)wait);
}

static void on_motion(const ctl_msg_t *m, uint32_t now)
{
    if (m->motion == WM_M_START && (!s_beeped || (uint32_t)(now - s_beep_ms) >= BEEP_HOLDOFF_MS)) {
        s_beeped = true;
        chirp(now);
    }
    out_request_status();
}

static void service_outputs(uint32_t now)
{
    uint32_t t = now - s_beep_ms;
    if (s_beeping && t >= 240u) s_beeping = false;
    bool sound = s_beeping && !g_buzzer_muted && (t < 80u || (t >= 160u && t < 240u));
    if (sound != buzzer_is_on()) buzzer_set(sound);

    wm_sample_t live = {0};
    (void)xQueuePeek(g_live_mb, &live, 0);
    bool fault = live.faults != 0 || s_ctl.ind.fault;
    bool moving = live.moving;           /* state, so a lost start/end message cannot latch the alert */
    led_set(LED_RED, moving || (fault && (now / 500u) % 2u == 0u));

    uint32_t c;
    if (s_matrix_test && (uint32_t)(now - s_matrix_test_ms) < 4000u) {
        static const uint32_t seq[4] = {0xFF0000u, 0x00FF00u, 0x0000FFu, 0xFFFFFFu};
        c = seq[((now - s_matrix_test_ms) / 1000u) % 4u];
    } else {
        s_matrix_test = false;
        c = moving ? 0xFF0000u : fault ? 0xFF00FFu : live.conditions ? 0xFF8000u
          : !g_mqtt_ready ? 0x0000FFu : 0x00FF00u;
    }
    if (c != s_matrix_color) {
        matrix_fill((uint8_t)(c >> 16), (uint8_t)(c >> 8), (uint8_t)c);
        if (matrix_show()) s_matrix_color = c;          /* busy: retried on the next tick */
    }

    ir_frame_t f;                                       /* diagnostic only: IR never actuates */
    if (ir_rx_poll(&f)) bm_log("#IR,addr=0x%04x,cmd=0x%02x,repeat=%d", f.addr, f.cmd, f.repeat ? 1 : 0);

    /* Actual-state check: report if the pin no longer matches the last request. */
    bool was = s_ctl.ind.actual;
    wm_control_refresh(&s_ctl);
    if (was != s_ctl.ind.actual) publish_indicator();
}

void task_control(void *arg)
{
    (void)arg;
    static ctl_msg_t m;
    const wm_output_if_t io = {ind_write, ind_read, NULL};
    wm_control_init(&s_ctl, &io);
    publish_indicator();
    matrix_set_brightness(16);
    ir_init();
    bm_log("#IND,source=boot,actual=%d", s_ctl.ind.actual ? 1 : 0);

    uint32_t next = bm_time_ms() + CONTROL_TICK_MS, prev_us = bm_time_us();
    for (;;) {
        uint32_t now = bm_time_ms();
        TickType_t wait = wm_time_reached(now, next) ? 0 : pdMS_TO_TICKS(next - now);
        if (xQueueReceive(g_ctl_q, &m, wait) == pdTRUE) {
            now = bm_time_ms();
            if (m.kind == CTL_KEY) on_key(&m, now);
            else if (m.kind == CTL_COMMAND) on_command(&m, now);
            else if (m.kind == CTL_MOTION) on_motion(&m, now);
        }
        now = bm_time_ms();
        if (wm_time_reached(now, next)) {
            next = now + CONTROL_TICK_MS;
            uint32_t t = bm_time_us(), period = t - prev_us;
            prev_us = t;
            if (period > g_t_control.period_max_us) g_t_control.period_max_us = period;
            service_outputs(now);
            uint32_t work = bm_time_us() - t;
            if (work > g_t_control.work_max_us) g_t_control.work_max_us = work;
            g_t_control.loops++;
        }
    }
}
