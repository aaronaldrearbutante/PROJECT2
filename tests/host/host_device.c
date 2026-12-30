/*
 * host_device.c - MOCK DEVICE with SYNTHETIC sensor values. Not hardware verification.
 *
 * Links the firmware's own mqtt_link.c, wm_control.c, wm_json.c and wm_sense.c plus lwIP's
 * mqtt.c; only TCP and the sensors are replaced. Every message carries "src":"synthetic", and
 * the program refuses any topic root outside "bca182-test/".
 *
 * Environment: WM_SIM_HOST, WM_SIM_PORT, WM_SIM_USER, WM_SIM_PASS, WM_SIM_ROOT, WM_SIM_DEVICE,
 *              WM_SIM_PERIOD_MS (default 5000)
 * stdin lines: button | stuck | unstuck | netdown | netup | freeze | unfreeze | quit
 */
#include <windows.h>
#include "lwip_winsock.h"
#include "mqtt_link.h"
#include "wm_core.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static volatile LONG f_button, f_stuck, f_netdown, f_freeze, f_quit;
static bool s_pin;
static wm_control_t s_ctl;
static bool s_status_due;
static char s_boot[9];
static const char *s_device;
static DWORD s_t0;

static uint32_t now_ms(void) { return (uint32_t)(GetTickCount() - s_t0); }
static void out_write(void *c, bool on) { (void)c; if (!f_stuck) s_pin = on; }
static bool out_read(void *c) { (void)c; return s_pin; }

static wm_ident_t ident(void) { return (wm_ident_t){s_device, "synthetic", s_boot, ml_session()}; }

/* Small queue: lwIP callbacks must not publish directly (same rule as on the board). */
#define NACK 8
static wm_ack_t s_ack[NACK];
static int s_nack;

static void on_command(const char *p, size_t len, bool oversize, const char *session)
{
    wm_ack_t a;
    uint32_t t = now_ms();
    wm_control_command(&s_ctl, p, len, oversize, session, t, t, &a);
    if (s_nack < NACK) s_ack[s_nack++] = a;
    if (a.accepted || a.reason == WM_REJ_OUTPUT_FAULT) s_status_due = true;
    printf("CMD id=%s accepted=%d reason=%s actual=%d\n", a.cmd_id, a.accepted, wm_reject_name(a.reason), a.actual);
    fflush(stdout);
}
static void on_ready(void) { s_status_due = true; }
static void on_log(const char *what, int code)
{
    printf("MQTT %s code=%d session=%s t=%lu\n", what, code, ml_session(), (unsigned long)now_ms());
    fflush(stdout);
}

static DWORD WINAPI stdin_thread(LPVOID arg)
{
    char b[64];
    (void)arg;
    while (fgets(b, sizeof b, stdin)) {
        b[strcspn(b, "\r\n")] = '\0';
        if (!strcmp(b, "button")) InterlockedIncrement(&f_button);
        else if (!strcmp(b, "stuck")) f_stuck = 1;
        else if (!strcmp(b, "unstuck")) f_stuck = 0;
        else if (!strcmp(b, "netdown")) f_netdown = 1;
        else if (!strcmp(b, "netup")) f_netdown = 0;
        else if (!strcmp(b, "freeze")) f_freeze = 1;
        else if (!strcmp(b, "unfreeze")) f_freeze = 0;
        else if (!strcmp(b, "quit")) break;
    }
    f_quit = 1;                                    /* also when the parent closes stdin */
    return 0;
}

/* SYNTHETIC values: slow waves plus 1 s of shaking every 20 s, through the real detector. */
static void synth_imu(wm_sample_t *s, wm_motion_t *m, uint32_t t)
{
    bool shake = t % 20000u >= 15000u && t % 20000u < 16000u;
    s->accel_g[0] = shake ? (float)(0.5 * sin(t * 0.05)) : 0.005f;
    s->accel_g[1] = 0.0f;
    s->accel_g[2] = 1.0f;
    s->gyro_dps[0] = shake ? (float)(60.0 * cos(t * 0.05)) : 0.8f;
    s->gyro_dps[1] = -0.5f;
    s->gyro_dps[2] = 0.3f;
    if (wm_motion_update(m, s->accel_g, s->gyro_dps, true, t) != WM_M_NONE) s_status_due = true;
}

static void synth_slow(wm_sample_t *s, const wm_motion_t *m, uint32_t t)
{
    double ph = t / 60000.0 * 6.283185;
    s->uptime_ms = t;
    s->env_ok = s->light_ok = s->prox_ok = s->imu_ok = s->sound_ok = true;
    s->temp_c = (float)(28.0 + 5.0 * sin(ph));
    s->rh_pct = (float)(60.0 + 10.0 * cos(ph));
    s->lux = (float)(250.0 + 220.0 * sin(ph * 2.0));
    s->prox = t % 30000u > 24000u ? 800 : 8;
    s->sound_dbfs = (float)(-50.0 + 8.0 * sin(ph * 3.0));
    s->dyn_g = m->dyn_g;
    s->tilt_deg = m->tilt_deg;
    s->tilt_ok = m->have_ref;
    s->moving = m->active;
    s->motion_events = m->events;
    s->conditions = wm_conditions_update(s->conditions, true, s->temp_c, s->rh_pct, true, s->lux, true, s->prox);
}

static const char *env(const char *k, const char *d) { const char *v = getenv(k); return v && *v ? v : d; }

int main(void)
{
    static char js[WM_JSON_MAX];
    const char *root = env("WM_SIM_ROOT", "bca182-test/wbmon");
    uint32_t period = (uint32_t)atoi(env("WM_SIM_PERIOD_MS", "5000"));
    s_device = env("WM_SIM_DEVICE", "sim-wb01");
    s_t0 = GetTickCount();
    if (strncmp(root, "bca182-test/", 12) != 0 || period < 100u || !host_net_init()) {
        printf("REFUSED: the mock publishes only below bca182-test/\n");
        return 2;
    }
    srand((unsigned)(GetTickCount() ^ GetCurrentProcessId()));
    snprintf(s_boot, sizeof s_boot, "%04x%04x", rand() & 0xFFFF, (unsigned)(GetCurrentProcessId() & 0xFFFF));
    const wm_output_if_t io = {out_write, out_read, NULL};
    wm_control_init(&s_ctl, &io);
    ml_cfg_t cfg = {.host = env("WM_SIM_HOST", "127.0.0.1"), .port = (uint16_t)atoi(env("WM_SIM_PORT", "1883")),
                    .user = env("WM_SIM_USER", "x"), .pass = env("WM_SIM_PASS", "x"), .topic_root = root,
                    .id = {s_device, "synthetic", s_boot, ""},
                    .on_command = on_command, .on_ready = on_ready, .on_log = on_log};
    if (!ml_init(&cfg)) { printf("bad configuration\n"); return 2; }
    CreateThread(NULL, 0, stdin_thread, NULL, 0, NULL);
    printf("MOCK DEVICE (SYNTHETIC DATA) device=%s root=%s boot=%s\n", s_device, root, s_boot);
    fflush(stdout);

    wm_motion_t mot;
    wm_sample_t s = {0};
    wm_sys_t sys = {.heap_free = 0};
    const wm_fwinfo_t fw = {"host-mock", __DATE__ " " __TIME__, "host", "synthetic"};
    wm_motion_init(&mot, &WM_MOTION_DEFAULT, now_ms());
    uint32_t next_imu = now_ms(), next_tel = now_ms() + period, status_ms = now_ms();
    while (!f_quit) {
        uint32_t t = now_ms();
        host_net_block(f_freeze != 0);
        host_net_run(5);
        ml_poll(t, !f_netdown);
        while (f_button > 0) {
            InterlockedDecrement(&f_button);
            wm_control_local_toggle(&s_ctl);
            s_status_due = true;
            printf("BUTTON actual=%d\n", s_ctl.ind.actual);
            fflush(stdout);
        }
        while (wm_time_reached(t, next_imu)) {
            synth_imu(&s, &mot, next_imu);
            next_imu += 20u;
        }
        wm_ident_t id = ident();
        while (s_nack > 0 && ml_state() == ML_READY) {
            int n = wm_json_ack(js, sizeof js, &id, &s_ack[0]);
            if (n <= 0 || !ml_publish(ML_ACK, js, (size_t)n, false)) break;
            memmove(s_ack, s_ack + 1, sizeof s_ack[0] * (size_t)--s_nack);
        }
        if (ml_state() == ML_READY && (s_status_due || t - status_ms >= 30000u)) {
            int n = wm_json_status(js, sizeof js, &id, &fw, &s_ctl.ind, s_ctl.ind.fault ? WM_F_INDICATOR : 0u,
                                   mot.active, mot.events, t);
            if (n > 0 && ml_publish(ML_STATUS, js, (size_t)n, true)) {
                s_status_due = false;
                status_ms = t;
            }
        }
        if (wm_time_reached(t, next_tel)) {
            next_tel += period;
            s.seq++;
            synth_slow(&s, &mot, t);
            wm_motion_take_window(&mot, &s.peak_g, &s.peak_dps, &s.moved_in_window);
            sys.mqtt_reconnects = g_ml_stats.connects_ok ? g_ml_stats.connects_ok - 1u : 0u;
            sys.rejected_msgs = s_ctl.ind.rejected;
            s.faults = s_ctl.ind.fault ? WM_F_INDICATOR : 0u;
            int n = wm_json_telemetry(js, sizeof js, &id, &s, &s_ctl.ind, &sys);
            if (n <= 0 || !ml_publish(ML_TELEMETRY, js, (size_t)n, false)) sys.telemetry_unsent++;
        }
    }
    printf("STATS connects=%lu failures=%lu disconnects=%lu published=%lu acked=%lu pub_failed=%lu foreign=%lu "
           "seq=%lu unsent=%lu\n",
           (unsigned long)g_ml_stats.connects_ok, (unsigned long)g_ml_stats.failures,
           (unsigned long)g_ml_stats.disconnects, (unsigned long)g_ml_stats.published,
           (unsigned long)g_ml_stats.pub_acked, (unsigned long)g_ml_stats.pub_failed,
           (unsigned long)g_ml_stats.foreign_topic, (unsigned long)s.seq, (unsigned long)sys.telemetry_unsent);
    return 0;
}
