/* Unit tests of the portable firmware logic. With an argument, sample messages are written to
 * that directory; the Python tests validate them against the ingestion schema. */
#include "check.h"
#include "bm_ported.h"
#include "ir_nec_codec.h"
#include "wm_core.h"
#include <stdlib.h>

/* ---- simulated output ---------------------------------------------------------- */
static bool pin, stuck;
static int writes;
static void wr(void *c, bool on) { (void)c; writes++; if (!stuck) pin = on; }
static bool rd(void *c) { (void)c; return pin; }
static const wm_output_if_t IO = {wr, rd, NULL};
#define SES "0a1b2c3d-1"

static const char *cmd(const char *id, const char *act, const char *ses, unsigned long exp)
{
    static char b[400];
    snprintf(b, sizeof b, "{\"v\":1,\"cmd_id\":\"%s\",\"action\":\"%s\",\"session\":\"%s\",\"expires_uptime_ms\":%lu}",
             id, act, ses, exp);
    return b;
}
static wm_ack_t send_at(wm_control_t *c, const char *p, uint32_t rx, uint32_t now)
{
    wm_ack_t a;
    wm_control_command(c, p, strlen(p), false, SES, rx, now, &a);
    return a;
}
static wm_ack_t send(wm_control_t *c, const char *p) { return send_at(c, p, 1000, 1000); }
static void fresh(wm_control_t *c) { pin = true; stuck = false; writes = 0; wm_control_init(c, &IO); }

/* ---- sensing ---------------------------------------------------------------------- */
static void t_health(void)
{
    wm_health_t h = {0};
    CHECK(wm_health_quality(&h, 0, 100, 3) == WM_Q_UNKNOWN);
    wm_health_mark(&h, true, 1000);
    CHECK(wm_health_quality(&h, 1100, 100, 3) == WM_Q_OK);
    CHECK(wm_health_quality(&h, 1101, 100, 3) == WM_Q_STALE);
    wm_health_mark(&h, false, 1010);
    wm_health_mark(&h, false, 1020);
    CHECK(wm_health_quality(&h, 1020, 100, 3) == WM_Q_OK);
    wm_health_mark(&h, false, 1030);
    CHECK(wm_health_quality(&h, 1030, 100, 3) == WM_Q_FAULT);
    wm_health_mark(&h, true, 1040);
    CHECK(wm_health_quality(&h, 1040, 100, 3) == WM_Q_OK && h.errors_total == 3);
    h.last_ok_ms = 0xFFFFFFF0u;                              /* uptime wrap-around */
    CHECK(wm_health_quality(&h, 0x10u, 100, 3) == WM_Q_OK);
}

static void t_conversion_and_plausibility(void)
{
    const int16_t a[3] = {4096, -4096, 0}, w[3] = {328, -328, 0};
    float g[3], d[3];
    wm_imu_scale(a, w, g, d);
    NEAR(g[0], 1.0, 1e-6); NEAR(g[1], -1.0, 1e-6); NEAR(d[0], 10.0, 1e-4); NEAR(d[1], -10.0, 1e-4);
    CHECK(wm_imu_plausible(g, d));
    const float zero[3] = {0, 0, 0}, big[3] = {9, 0, 0}, bad[3] = {NAN, 0, 1};
    CHECK(!wm_imu_plausible(zero, d) && !wm_imu_plausible(big, d) && !wm_imu_plausible(bad, d));
    CHECK(!wm_imu_plausible(g, bad));
    CHECK(wm_env_plausible(25, 50) && wm_env_plausible(-40, 0) && wm_env_plausible(85, 100));
    CHECK(!wm_env_plausible(85.1f, 50) && !wm_env_plausible(25, 100.1f) && !wm_env_plausible(25, -0.1f));
    CHECK(!wm_env_plausible(NAN, 50) && !wm_env_plausible(25, NAN) && !wm_env_plausible(INFINITY, 50));
    NEAR(wm_rms_to_dbfs(23170.5f), 0.0, 0.01);
    NEAR(wm_rms_to_dbfs(2317.05f), -20.0, 0.01);
    CHECK(wm_rms_to_dbfs(0) == -96.0f && wm_rms_to_dbfs(NAN) == -96.0f);
}

static void t_conditions_hysteresis(void)
{
    uint32_t c = 0;
#define UP(t, rh, lux, px) (c = wm_conditions_update(c, true, t, rh, true, lux, true, px))
    CHECK(UP(25, 50, 300, 5) == 0);
    CHECK(UP(32, 50, 300, 5) == WM_C_TEMP_HIGH);
    CHECK(UP(31.5f, 50, 300, 5) == WM_C_TEMP_HIGH);          /* inside the band: no change */
    CHECK(UP(31, 50, 300, 5) == 0);
    CHECK(UP(18, 50, 300, 5) == WM_C_TEMP_LOW);
    CHECK(UP(18.5f, 50, 300, 5) == WM_C_TEMP_LOW);
    CHECK(UP(19, 50, 300, 5) == 0);
    CHECK(UP(25, 75, 300, 5) == WM_C_RH_HIGH);
    CHECK(UP(25, 72, 300, 5) == 0);
    CHECK(UP(25, 30, 300, 5) == WM_C_RH_LOW);
    CHECK(UP(25, 33, 300, 5) == 0);
    CHECK(UP(25, 50, 50, 5) == WM_C_LIGHT_LOW);
    CHECK(UP(25, 50, 60, 5) == WM_C_LIGHT_LOW);
    CHECK(UP(25, 50, 70, 5) == 0);
    CHECK(UP(25, 50, 300, 516) == WM_C_OBJECT_NEAR);
    CHECK(UP(25, 50, 300, 400) == WM_C_OBJECT_NEAR);
    c = wm_conditions_update(c, false, 99, 99, false, 0, false, 1023);
    CHECK(c == 0);                                            /* missing data never raises or keeps an alert */
}

static const float STILL[3] = {0.01f, 0.0f, 1.0f}, QUIET[3] = {1.5f, -1.0f, 0.5f};
static uint32_t run_still(wm_motion_t *m, uint32_t t, uint32_t ms, int *edges)
{
    for (uint32_t end = t + ms; t < end; t += 20)
        if (wm_motion_update(m, STILL, QUIET, true, t) != WM_M_NONE) (*edges)++;
    return t;
}

static void t_motion_thresholds(void)
{
    wm_motion_t m;
    int e = 0;
    wm_motion_init(&m, &WM_MOTION_DEFAULT, 0);
    uint32_t t = run_still(&m, 0, 5000, &e);
    CHECK(e == 0 && !m.active && m.events == 0 && m.have_ref);

    const float below[3] = {0.12f, 0.0f, 1.0f};               /* 0.11 g from rest: below 0.12 g */
    for (int i = 0; i < 10; i++, t += 20) CHECK(wm_motion_update(&m, below, QUIET, true, t) == WM_M_NONE);
    t = run_still(&m, t, 3000, &e);

    const float shake[3] = {0.5f, 0.0f, 1.0f};
    CHECK(wm_motion_update(&m, shake, QUIET, true, t) == WM_M_NONE); t += 20;
    CHECK(wm_motion_update(&m, shake, QUIET, true, t) == WM_M_NONE); t += 20;
    t = run_still(&m, t, 3000, &e);
    CHECK(e == 0 && m.events == 0);                           /* a two-sample spike is not an event */

    CHECK(wm_motion_update(&m, shake, QUIET, true, t) == WM_M_NONE); t += 20;
    CHECK(wm_motion_update(&m, shake, QUIET, true, t) == WM_M_NONE); t += 20;
    CHECK(wm_motion_update(&m, shake, QUIET, true, t) == WM_M_START); t += 20;
    CHECK(m.active && m.events == 1);
    e = 0;
    t = run_still(&m, t, 1500, &e);
    CHECK(m.active && e == 0);                                /* still inside the quiet time */
    t = run_still(&m, t, 3000, &e);
    CHECK(!m.active && e == 1 && m.events == 1);              /* exactly one end */
}

static void t_motion_gyro_bias_and_tilt(void)
{
    wm_motion_t m;
    int e = 0;
    wm_motion_init(&m, &WM_MOTION_DEFAULT, 0);
    uint32_t t = run_still(&m, 0, 4000, &e);
    const float bias[3] = {5, 5, 5}, rot[3] = {0, 25, 0};     /* |bias| = 8.7 dps: below the stop threshold */
    for (int i = 0; i < 200; i++, t += 20) CHECK(wm_motion_update(&m, STILL, bias, true, t) == WM_M_NONE);
    CHECK(wm_motion_update(&m, STILL, rot, true, t) == WM_M_NONE); t += 20;
    CHECK(wm_motion_update(&m, STILL, rot, true, t) == WM_M_NONE); t += 20;
    CHECK(wm_motion_update(&m, STILL, rot, true, t) == WM_M_START); t += 20;
    const float side[3] = {1.0f, 0.0f, 0.01f};
    for (int i = 0; i < 400; i++, t += 20) (void)wm_motion_update(&m, side, QUIET, true, t);
    NEAR(m.tilt_deg, 90.0, 2.0);
    CHECK(!m.active);                                          /* new resting position, no longer moving */
}

static void t_motion_invalid_and_window(void)
{
    wm_motion_t m;
    int e = 0;
    float pg, pd;
    bool ev;
    const float shake[3] = {0.6f, 0, 1}, nan3[3] = {NAN, 0, 1};
    wm_motion_init(&m, &WM_MOTION_DEFAULT, 0);
    uint32_t t = run_still(&m, 0, 3000, &e);
    wm_motion_take_window(&m, &pg, &pd, &ev);
    CHECK(!ev);
    for (int i = 0; i < 6; i++, t += 20)                       /* every third sample is invalid: no confirmation */
        CHECK(wm_motion_update(&m, shake, QUIET, i % 3 != 2, t) == WM_M_NONE);
    for (int i = 0; i < 20; i++, t += 20) CHECK(wm_motion_update(&m, nan3, QUIET, true, t) == WM_M_NONE);
    t = run_still(&m, t, 3000, &e);
    for (int i = 0; i < 3; i++, t += 20) (void)wm_motion_update(&m, shake, QUIET, true, t);
    CHECK(m.active);
    wm_motion_take_window(&m, &pg, &pd, &ev);
    CHECK(ev && pg > 0.5f && pd > 1.0f);
    e = 0;
    for (int i = 0; i < 150; i++, t += 20)                     /* sensor lost while moving: the event still ends */
        if (wm_motion_update(&m, shake, QUIET, false, t) == WM_M_END) e++;
    CHECK(e == 1 && !m.active);
    wm_motion_take_window(&m, &pg, &pd, &ev);
    wm_motion_take_window(&m, &pg, &pd, &ev);
    CHECK(!ev && pg == 0.0f && pd == 0.0f);
}

/* ---- commands ---------------------------------------------------------------------- */
static wm_reject_t parse(const char *s)
{
    wm_command_t c;
    return wm_command_parse(s, strlen(s), &c);
}

static void t_parser(void)
{
    wm_command_t c;
    const char *ok = cmd("id-1_A", "ON", SES, 5000);
    CHECK(wm_command_parse(ok, strlen(ok), &c) == WM_REJ_NONE);
    CHECK(strcmp(c.cmd_id, "id-1_A") == 0 && c.action == WM_ACT_ON && c.expires_uptime_ms == 5000);
    CHECK(strcmp(c.session, SES) == 0);
    CHECK(parse(" { \"action\" : \"OFF\" , \"v\":1,\"session\":\"s\",\"cmd_id\":\"x\",\n\"expires_uptime_ms\":0 } ") ==
          WM_REJ_NONE);

    static const char *const bad[] = {"", " ", "ON", "{", "[]", "null", "{\"v\":1", "{\"v\":1,}", "{\"v\":01}",
        "{\"v\":1}x", "{\"v\":\"1\"}", "{\"v\":-1}", "{\"v\":1.0}", "{\"v\":99999999999}", "{\"v\":1 \"v\":1}",
        "{\"v\":1,\"v\":1}", "{\"cmd_id\":5}", "{\"cmd_id\":\"a\\\"b\"}", "{\"cmd_id\":\"a\nb\"}",
        "{\"action\":true}", "{\"cmd_id\":\"unterminated", "{v:1}", "{\"v\":}"};
    for (unsigned i = 0; i < sizeof bad / sizeof bad[0]; i++) {
        if (parse(bad[i]) != WM_REJ_BAD_JSON) printf("case %u: %s\n", i, bad[i]);
        CHECK(parse(bad[i]) == WM_REJ_BAD_JSON);
    }
    CHECK(parse("{}") == WM_REJ_MISSING_FIELD);
    CHECK(parse("{\"v\":1,\"cmd_id\":\"a\",\"action\":\"ON\"}") == WM_REJ_MISSING_FIELD);
    CHECK(parse("{\"v\":1,\"gpio\":12}") == WM_REJ_UNKNOWN_FIELD);
    CHECK(parse("{\"a_key_that_is_far_too_long_for_the_buffer\":1}") == WM_REJ_UNKNOWN_FIELD);
    CHECK(parse("{\"v\":2,\"cmd_id\":\"a\",\"action\":\"ON\",\"session\":\"s\",\"expires_uptime_ms\":1}") ==
          WM_REJ_BAD_VERSION);
    CHECK(parse(cmd("a", "on", SES, 1)) == WM_REJ_UNSUPPORTED_ACTION);
    CHECK(parse(cmd("a", "TOGGLE", SES, 1)) == WM_REJ_UNSUPPORTED_ACTION);
    CHECK(parse(cmd("a", "ONONONONONONONON", SES, 1)) == WM_REJ_UNSUPPORTED_ACTION);
    CHECK(parse(cmd("", "ON", SES, 1)) == WM_REJ_BAD_CMD_ID);
    CHECK(parse(cmd("a b", "ON", SES, 1)) == WM_REJ_BAD_CMD_ID);
    CHECK(parse(cmd("0123456789012345678901234567890123456", "ON", SES, 1)) == WM_REJ_BAD_CMD_ID);   /* 37 */
    CHECK(parse(cmd("012345678901234567890123456789012345", "ON", SES, 1)) == WM_REJ_NONE);          /* 36 */
    CHECK(parse(cmd("a", "ON", "a-session-token-that-is-too-long", 1)) == WM_REJ_STALE_SESSION);
    char big[WM_CMD_MAX_LEN + 2];
    memset(big, ' ', sizeof big);
    CHECK(wm_command_parse(big, WM_CMD_MAX_LEN + 1, &c) == WM_REJ_TOO_LARGE);
    CHECK(wm_command_parse(big, WM_CMD_MAX_LEN, &c) == WM_REJ_BAD_JSON);
    const char nul[] = "{\"v\":1,\"cmd_id\":\"a\0b\"}";
    CHECK(wm_command_parse(nul, sizeof nul - 1, &c) == WM_REJ_BAD_JSON && c.cmd_id[0] == '\0');
}

static void t_parser_fuzz(void)
{
    /* Deterministic mutation and truncation: no crash, and every accepted text is well formed. */
    char base[300], b[300];
    wm_command_t c;
    uint32_t x = 12345;
    strcpy(base, cmd("abc", "ON", SES, 2000));
    size_t n = strlen(base);
    int accepted = 0;
    for (int i = 0; i < 200000; i++) {
        memcpy(b, base, n + 1);
        for (int k = 0; k < 1 + i % 3; k++) {
            x = x * 1664525u + 1013904223u;
            b[(x >> 8) % n] = (char)(x >> 24);
        }
        x = x * 1664525u + 1013904223u;
        size_t len = i % 2 ? n : (x >> 8) % (n + 1);
        if (wm_command_parse(b, len, &c) == WM_REJ_NONE) {
            accepted++;
            CHECK((c.action == WM_ACT_ON || c.action == WM_ACT_OFF) && c.cmd_id[0] &&
                  strlen(c.cmd_id) <= WM_CMD_ID_MAX && strlen(c.session) <= WM_SESSION_MAX);
        }
    }
    CHECK(accepted < 100000);
}

static void t_output_default_and_actual(void)
{
    wm_control_t c;
    fresh(&c);                                                 /* the simulated pin starts ON */
    CHECK(!pin && !c.ind.actual && !c.ind.requested && c.ind.source == WM_SRC_BOOT);
    CHECK(c.ind.commanded == WM_ACT_NONE);
    wm_ack_t a = send(&c, cmd("on1", "ON", SES, 5000));
    CHECK(a.accepted && a.actual && pin && c.ind.commanded == WM_ACT_ON && a.source == WM_SRC_REMOTE);
    CHECK(strcmp(a.cmd_id, "on1") == 0 && a.reason == WM_REJ_NONE && a.uptime_ms == 1000);
    a = send(&c, cmd("off1", "OFF", SES, 5000));
    CHECK(a.accepted && !a.actual && !pin && c.ind.accepted == 2);
    stuck = true;                                              /* the ack must show the real state */
    a = send(&c, cmd("on2", "ON", SES, 5000));
    CHECK(!a.accepted && a.reason == WM_REJ_OUTPUT_FAULT && !a.actual && c.ind.fault && c.ind.requested);
    stuck = false;
    a = send(&c, cmd("off2", "OFF", SES, 5000));
    CHECK(a.accepted && !c.ind.fault);
}

static void t_duplicates(void)
{
    wm_control_t c;
    fresh(&c);
    CHECK(send(&c, cmd("d1", "ON", SES, 5000)).accepted);
    int w = writes;
    wm_ack_t a = send(&c, cmd("d1", "ON", SES, 5000));
    CHECK(!a.accepted && a.reason == WM_REJ_DUPLICATE && a.actual && writes == w);
    wm_control_local_toggle(&c);                               /* the user turns it off */
    w = writes;
    a = send(&c, cmd("d1", "ON", SES, 5000));                  /* late redelivery must not turn it on */
    CHECK(a.reason == WM_REJ_DUPLICATE && !a.actual && !pin && writes == w && c.ind.duplicates == 2);
    a = send_at(&c, cmd("d1", "ON", "other-1", 1), 9000, 9000);
    CHECK(a.reason == WM_REJ_DUPLICATE);                       /* also when expired and from an old session */
    /* a rejected id had no effect, so it may be corrected and reused */
    CHECK(send(&c, cmd("r1", "BLINK", SES, 5000)).reason == WM_REJ_UNSUPPORTED_ACTION);
    CHECK(send(&c, cmd("r1", "ON", SES, 5000)).accepted);
    char id[16];
    for (unsigned i = 0; i < WM_DEDUPE_N - 1u; i++) {
        snprintf(id, sizeof id, "n%u", i);
        CHECK(send(&c, cmd(id, "ON", SES, 5000)).accepted);
    }
    CHECK(send(&c, cmd("r1", "ON", SES, 5000)).reason == WM_REJ_DUPLICATE);   /* still in the last 16 */
}

static void t_stale(void)
{
    wm_control_t c;
    wm_ack_t a;
    fresh(&c);
    CHECK(send(&c, cmd("s1", "ON", "0a1b2c3d-0", 5000)).reason == WM_REJ_STALE_SESSION);
    CHECK(send(&c, cmd("s2", "ON", "", 5000)).reason == WM_REJ_STALE_SESSION);
    const char *p = cmd("s3", "ON", "", 5000);
    wm_control_command(&c, p, strlen(p), false, "", 1000, 1000, &a);
    CHECK(a.reason == WM_REJ_STALE_SESSION);                   /* two empty tokens never match */
    CHECK(send_at(&c, cmd("s4", "ON", SES, 999), 1000, 1000).reason == WM_REJ_EXPIRED);
    CHECK(send_at(&c, cmd("s5", "ON", SES, 1000), 1000, 1000).accepted);
    CHECK(send_at(&c, cmd("s6", "OFF", SES, 31000), 1000, 1000).accepted);
    CHECK(send_at(&c, cmd("s7", "ON", SES, 31001), 1000, 1000).reason == WM_REJ_BAD_EXPIRY);
    CHECK(send_at(&c, cmd("s8", "ON", SES, 9000), 1000, 3001).reason == WM_REJ_STALE_QUEUE);
    CHECK(send_at(&c, cmd("s9", "ON", SES, 9000), 1000, 3000).accepted);
    CHECK(send_at(&c, cmd("s10", "OFF", SES, 0x100), 0xFFFFFF00u, 0xFFFFFF00u).accepted);   /* uptime wrap */
    CHECK(send_at(&c, cmd("s11", "ON", SES, 0xFFFFFF00ul), 0x10, 0x10).reason == WM_REJ_EXPIRED);
    wm_control_command(&c, "", 0, true, SES, 1000, 1000, &a);
    CHECK(a.reason == WM_REJ_TOO_LARGE && a.cmd_id[0] == '\0' && !a.actual);
}

static void t_priority_last_valid_action_wins(void)
{
    wm_control_t c;
    fresh(&c);
    CHECK(send(&c, cmd("p1", "ON", SES, 5000)).accepted && pin);
    wm_control_local_toggle(&c);
    CHECK(!pin && c.ind.source == WM_SRC_LOCAL && c.ind.commanded == WM_ACT_ON && !c.ind.actual);
    wm_ack_t a = send(&c, cmd("p2", "BAD", SES, 5000));
    CHECK(!a.accepted && !pin && c.ind.source == WM_SRC_LOCAL && !a.actual);   /* rejected: nothing changes */
    CHECK(send(&c, cmd("p3", "ON", SES, 5000)).accepted && pin && c.ind.source == WM_SRC_REMOTE);
    wm_control_local_toggle(&c);
    wm_control_local_toggle(&c);
    CHECK(pin && c.ind.source == WM_SRC_LOCAL && c.ind.local_toggles == 3);
    pin = false;                                               /* the pin changed without a request */
    wm_control_refresh(&c);
    CHECK(c.ind.fault && !c.ind.actual);
    wm_control_local_toggle(&c);
    CHECK(pin && !c.ind.fault);                                /* toggles relative to the actual state */
}

static void t_reconnect_policy(void)
{
    static const uint32_t want[] = {0, 1000, 2000, 4000, 8000, 16000, 30000, 30000};
    for (unsigned i = 0; i < 8; i++) CHECK(wm_backoff_ms(i) == want[i]);
    CHECK(wm_backoff_ms(1000000) == WM_BACKOFF_MAX_MS && wm_backoff_ms(UINT32_MAX) == WM_BACKOFF_MAX_MS);
    CHECK(wm_time_reached(5, 5) && wm_time_reached(6, 5) && !wm_time_reached(4, 5));
    CHECK(wm_time_reached(3, 0xFFFFFFF0u));
    wm_stall_t s = {0};
    CHECK(!wm_net_stalled(&s, false, 10, 0, 60000));
    CHECK(!wm_net_stalled(&s, false, 10, 59999, 60000));
    CHECK(!wm_net_stalled(&s, false, 11, 60000, 60000));       /* a frame arrived: broker problem, not radio */
    CHECK(!wm_net_stalled(&s, true, 11, 200000, 60000));       /* connected: never */
    CHECK(!wm_net_stalled(&s, false, 11, 259999, 60000));
    CHECK(wm_net_stalled(&s, false, 11, 260000, 60000));
    CHECK(!wm_net_stalled(&s, false, 11, 260001, 60000));      /* reported once */
    CHECK(bm_rejoin_action(true, 9, 2) == BM_RJ_LINK_UP);
    CHECK(bm_rejoin_action(false, 1, 2) == BM_RJ_JOIN);
    CHECK(bm_rejoin_action(false, 2, 2) == BM_RJ_RESET_MODULE);
}

static void t_ported_helpers(void)
{
    bm_key_db_t d = {0};
    CHECK(bm_key_edge(&d, true, 1000000, 50000));
    CHECK(!bm_key_edge(&d, true, 1001000, 50000));
    CHECK(!bm_key_edge(&d, false, 1200000, 50000));
    CHECK(!bm_key_edge(&d, true, 1201000, 50000));             /* release bounce */
    CHECK(!bm_key_edge(&d, false, 1202000, 50000));
    CHECK(bm_key_edge(&d, true, 1300000, 50000));
    int16_t st[8] = {100, 1, -100, 2, 100, 3, -100, 4}, mono[4];
    bm_pcm_acc_t acc;
    bm_pcm_stats_t ps;
    bm_pcm_acc_reset(&acc);
    bm_pcm_acc_add(&acc, st, 4, 2);
    bm_pcm_acc_finish(&acc, &ps);
    NEAR(ps.ac_rms, 100.0, 1e-3);
    CHECK(!ps.stuck && ps.n == 4);
    bm_pcm_take_left(st, 4, mono);
    CHECK(mono[1] == -100 && mono[3] == -100);
    uint16_t dur[70];
    ir_nec_dec_t dec = {0};
    ir_frame_t f;
    int n = ir_nec_encode(0x5A, 0x10, dur, 70), got = 0;
    for (int i = 0; i < n; i++) got |= ir_nec_feed(&dec, dur[i], i & 1, &f);
    CHECK(n == 67 && got == 1 && f.addr == 0x5A && f.cmd == 0x10);
}

/* ---- messages --------------------------------------------------------------------------- */
static const wm_ident_t ID = {"rtspark-wb01", "device", "0a1b2c3d", "0a1b2c3d-4294967295"};
static const char *g_dir;

static void save(const char *name, const char *text)
{
    char path[600];
    if (!g_dir) return;
    snprintf(path, sizeof path, "%s/%s.json", g_dir, name);
    FILE *f = fopen(path, "wb");
    CHECK(f != NULL);
    if (f) { fputs(text, f); fclose(f); }
}

static void t_json_telemetry(void)
{
    char b[WM_JSON_MAX];
    wm_sample_t s = {.seq = 7, .uptime_ms = 35000, .env_ok = true, .light_ok = true, .prox_ok = true, .imu_ok = true,
                     .tilt_ok = true, .sound_ok = true, .temp_c = 27.316f, .rh_pct = 61.2f, .lux = 123.45f,
                     .prox = 45, .accel_g = {0.01f, -0.02f, 1.0f}, .gyro_dps = {1.5f, -1.0f, 0.5f},
                     .dyn_g = 0.0031f, .peak_g = 0.25f, .peak_dps = 31.5f, .tilt_deg = 0.4f,
                     .moved_in_window = true, .motion_events = 2, .sound_dbfs = -52.3f,
                     .conditions = WM_C_TEMP_HIGH | WM_C_OBJECT_NEAR};
    wm_indicator_t ind = {.commanded = WM_ACT_ON, .source = WM_SRC_LOCAL};
    wm_sys_t sys = {.heap_free = 20000, .heap_min = 19000, .stack_min_words = 100, .sensor_late_max_us = 900};
    int n = wm_json_telemetry(b, sizeof b, &ID, &s, &ind, &sys);
    CHECK(n > 0 && n == (int)strlen(b));
    CHECK(strstr(b, "\"temperature_c\":27.32,"));
    CHECK(strstr(b, "\"accel_g\":[0.0100,-0.0200,1.0000]"));
    CHECK(strstr(b, "\"conditions\":[\"temp_high\",\"object_near\"]") && strstr(b, "\"faults\":[]"));
    CHECK(strstr(b, "{\"commanded\":\"ON\",\"requested\":\"OFF\",\"actual\":\"OFF\",\"source\":\"local\"}"));
    save("telemetry_valid", b);

    /* invalid sensors are null even though old numbers are still in the struct */
    s.env_ok = s.light_ok = s.prox_ok = s.imu_ok = s.sound_ok = false;
    s.faults = WM_F_AHT | WM_F_ICM20608 | WM_F_INDICATOR;
    ind.commanded = WM_ACT_NONE;
    CHECK(wm_json_telemetry(b, sizeof b, &ID, &s, &ind, &sys) > 0);
    CHECK(strstr(b, "\"temperature_c\":null,\"humidity_pct\":null,\"light_lux\":null,\"proximity_raw\":null,"
                    "\"accel_g\":null,\"gyro_dps\":null"));
    CHECK(strstr(b, "\"sound_dbfs\":null") && strstr(b, "\"tilt_deg\":null") && strstr(b, "\"commanded\":null"));
    CHECK(strstr(b, "\"faults\":[\"aht\",\"icm20608\",\"indicator\"]") && !strstr(b, "27.3"));
    save("telemetry_invalid_sensors", b);

    s.env_ok = true;
    s.temp_c = NAN;
    s.rh_pct = INFINITY;
    CHECK(wm_json_telemetry(b, sizeof b, &ID, &s, &ind, &sys) > 0);
    CHECK(strstr(b, "\"temperature_c\":null,\"humidity_pct\":null") && !strstr(b, "nan") && !strstr(b, "inf"));
}

static void t_json_bounds(void)
{
    char b[WM_JSON_MAX];
    wm_sys_t sys;
    memset(&sys, 0xFF, sizeof sys);
    wm_indicator_t ind = {.commanded = WM_ACT_OFF, .source = WM_SRC_REMOTE};
    wm_sample_t s = {.seq = UINT32_MAX, .uptime_ms = UINT32_MAX, .env_ok = true, .light_ok = true, .prox_ok = true,
                     .imu_ok = true, .tilt_ok = true, .sound_ok = true, .temp_c = -40, .rh_pct = 100, .lux = 22937,
                     .prox = 1023, .accel_g = {-8, -8, -8}, .gyro_dps = {-1000, -1000, -1000}, .dyn_g = 13.8f,
                     .peak_g = 13.8f, .peak_dps = 1732, .tilt_deg = 180, .motion_events = UINT32_MAX,
                     .sound_dbfs = -96, .conditions = 63, .faults = 127};
    int worst = wm_json_telemetry(b, sizeof b, &ID, &s, &ind, &sys);
    printf("     worst-case telemetry %d bytes (limit %u)\n", worst, WM_JSON_MAX - 1u);
    CHECK(worst > 0);
    for (size_t cap = 1; cap <= (size_t)worst; cap += 13) {    /* too small: -1, empty, nothing past the end */
        memset(b, 'x', sizeof b);
        CHECK(wm_json_telemetry(b, cap, &ID, &s, &ind, &sys) == -1);
        CHECK(b[0] == '\0' && b[cap] == 'x');
    }
}

static void t_json_status_ack(void)
{
    char b[WM_JSON_MAX];
    const wm_fwinfo_t fw = {"1.0.0", "Nov 30 2026 21:00:00", "power-on", "i2c2=1,spi2=1,matrix=1,rtos=V10.3.1"};
    wm_indicator_t ind = {.commanded = WM_ACT_OFF, .requested = true, .actual = true, .source = WM_SRC_LOCAL,
                          .accepted = UINT32_MAX, .rejected = UINT32_MAX, .duplicates = UINT32_MAX,
                          .local_toggles = UINT32_MAX};
    CHECK(wm_json_status(b, sizeof b, &ID, &fw, &ind, 127, true, UINT32_MAX, UINT32_MAX) > 0);
    save("status_online", b);
    int n = wm_json_will(b, WM_WILL_MAX + 1, &ID);
    CHECK(n > 0 && n <= (int)WM_WILL_MAX);
    save("status_offline_will", b);
    wm_ack_t a = {.cmd_id = "cmd-1", .action = WM_ACT_ON, .accepted = true, .actual = true, .source = WM_SRC_REMOTE,
                  .uptime_ms = 1234};
    CHECK(wm_json_ack(b, sizeof b, &ID, &a) > 0);
    CHECK(strstr(b, "\"cmd_id\":\"cmd-1\",\"action\":\"ON\",\"result\":\"accepted\",\"reason\":null,\"actual\":\"ON\""));
    save("ack_accepted", b);
    a = (wm_ack_t){.reason = WM_REJ_BAD_JSON};
    CHECK(wm_json_ack(b, sizeof b, &ID, &a) > 0);
    CHECK(strstr(b, "\"cmd_id\":null,\"action\":null,\"result\":\"rejected\",\"reason\":\"bad_json\",\"actual\":\"OFF\""));
    save("ack_rejected", b);
    for (int r = 0; r < WM_REJ__COUNT; r++) CHECK(wm_reject_name((wm_reject_t)r) != NULL);
}

int main(int argc, char **argv)
{
    g_dir = argc > 1 ? argv[1] : NULL;
    RUN(t_health);
    RUN(t_conversion_and_plausibility);
    RUN(t_conditions_hysteresis);
    RUN(t_motion_thresholds);
    RUN(t_motion_gyro_bias_and_tilt);
    RUN(t_motion_invalid_and_window);
    RUN(t_parser);
    RUN(t_parser_fuzz);
    RUN(t_output_default_and_actual);
    RUN(t_duplicates);
    RUN(t_stale);
    RUN(t_priority_last_valid_action_wins);
    RUN(t_reconnect_policy);
    RUN(t_ported_helpers);
    RUN(t_json_telemetry);
    RUN(t_json_bounds);
    RUN(t_json_status_ack);
    return SUMMARY();
}
