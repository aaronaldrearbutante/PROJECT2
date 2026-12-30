/*
 * wm_sense.c - sensor validity, unit conversion, condition thresholds and the deterministic
 * movement detector. Portable C11.
 */
#include "wm_core.h"
#include <math.h>
#include <string.h>

/* ---- health ------------------------------------------------------------------- */
void wm_health_mark(wm_health_t *h, bool ok, uint32_t now_ms)
{
    if (ok) {
        h->fails = 0;
        h->last_ok_ms = now_ms;
        h->ever_ok = true;
    } else {
        if (h->fails < UINT32_MAX) h->fails++;
        h->errors_total++;
    }
}

wm_quality_t wm_health_quality(const wm_health_t *h, uint32_t now_ms, uint32_t max_age_ms, uint32_t fault_after)
{
    if (h->fails >= fault_after) return WM_Q_FAULT;
    if (!h->ever_ok) return WM_Q_UNKNOWN;
    return (uint32_t)(now_ms - h->last_ok_ms) <= max_age_ms ? WM_Q_OK : WM_Q_STALE;
}

/* ---- conversions -------------------------------------------------------------- */
void wm_imu_scale(const int16_t a[3], const int16_t w[3], float accel_g[3], float gyro_dps[3])
{
    for (int i = 0; i < 3; i++) {
        accel_g[i] = (float)a[i] / 4096.0f;      /* ACCEL_CONFIG 0x10: +/-8 g */
        gyro_dps[i] = (float)w[i] / 32.8f;       /* GYRO_CONFIG 0x10: +/-1000 dps */
    }
}

bool wm_env_plausible(float t, float rh)
{
    /* AHT2x operating range; also false for NaN and infinity */
    return t >= -40.0f && t <= 85.0f && rh >= 0.0f && rh <= 100.0f;
}

bool wm_imu_plausible(const float a[3], const float w[3])
{
    float n2 = 0.0f;
    for (int i = 0; i < 3; i++) {
        if (!(fabsf(a[i]) <= 8.01f) || !(fabsf(w[i]) <= 1000.1f)) return false;   /* also rejects NaN */
        n2 += a[i] * a[i];
    }
    return n2 > 0.0f;
}

float wm_rms_to_dbfs(float rms)
{
    if (!(rms > 0.0f)) return -96.0f;            /* digital silence */
    float db = 20.0f * log10f(rms / 23170.5f);   /* RMS of a full-scale 16-bit sine */
    return db < -96.0f ? -96.0f : db;
}

/* ---- conditions --------------------------------------------------------------- */
static uint32_t above(uint32_t cur, uint32_t bit, bool ok, float v, float on, float off)
{
    if (!ok) return cur & ~bit;
    if (v >= on) return cur | bit;
    return v <= off ? cur & ~bit : cur;
}

uint32_t wm_conditions_update(uint32_t c, bool env_ok, float t, float rh, bool light_ok, float lux, bool prox_ok,
                              float prox)
{
    c = above(c, WM_C_TEMP_HIGH, env_ok, t, WM_TEMP_HIGH_ON, WM_TEMP_HIGH_OFF);
    c = above(c, WM_C_TEMP_LOW, env_ok, -t, -WM_TEMP_LOW_ON, -WM_TEMP_LOW_OFF);
    c = above(c, WM_C_RH_HIGH, env_ok, rh, WM_RH_HIGH_ON, WM_RH_HIGH_OFF);
    c = above(c, WM_C_RH_LOW, env_ok, -rh, -WM_RH_LOW_ON, -WM_RH_LOW_OFF);
    c = above(c, WM_C_LIGHT_LOW, light_ok, -lux, -WM_LIGHT_LOW_ON, -WM_LIGHT_LOW_OFF);
    return above(c, WM_C_OBJECT_NEAR, prox_ok, prox, WM_NEAR_ON, WM_NEAR_OFF);
}

/* ---- movement ------------------------------------------------------------------
 * dyn_g    = |a - g_est|, where g_est is a first-order low-pass (tau 0.5 s) of the accelerometer.
 *            A still board gives ~0 g in any orientation; accelerometer offset cancels out.
 * gyro_mag = |w|. The start threshold (20 dps) is well above the ICM-20608 zero-rate
 *            offset (a few dps), so no calibration step is needed.
 * Start: dyn_g or gyro_mag above its start threshold for `confirm` consecutive samples.
 * End:   both below their (lower) stop thresholds for quiet_ms.
 * tilt_deg: angle between g_est and the reference taken after the first quiet_ms of stillness. */
const wm_motion_cfg_t WM_MOTION_DEFAULT = {
    .accel_start_g = 0.12f, .accel_stop_g = 0.06f, .gyro_start_dps = 20.0f, .gyro_stop_dps = 10.0f,
    .confirm = 3, .quiet_ms = 2000, .sample_ms = 20, .gravity_tau_s = 0.5f,
};

static float norm3(const float v[3]) { return sqrtf(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]); }

static float angle_deg(const float a[3], const float b[3])
{
    float n = norm3(a) * norm3(b);
    if (!(n > 1e-6f)) return 0.0f;
    float d = (a[0] * b[0] + a[1] * b[1] + a[2] * b[2]) / n;
    d = d > 1.0f ? 1.0f : (d < -1.0f ? -1.0f : d);
    return acosf(d) * 57.29578f;
}

void wm_motion_init(wm_motion_t *m, const wm_motion_cfg_t *cfg, uint32_t now_ms)
{
    memset(m, 0, sizeof *m);
    m->cfg = *cfg;
    m->quiet_since_ms = m->last_above_ms = now_ms;
}

static wm_motion_edge_t check_end(wm_motion_t *m, uint32_t now_ms)
{
    if (m->active && (uint32_t)(now_ms - m->last_above_ms) >= m->cfg.quiet_ms) {
        m->active = false;
        return WM_M_END;
    }
    return WM_M_NONE;
}

wm_motion_edge_t wm_motion_update(wm_motion_t *m, const float a[3], const float w[3], bool valid, uint32_t now_ms)
{
    if (!valid || !wm_imu_plausible(a, w)) {     /* missing data never starts an event */
        m->above = 0;
        m->quiet_since_ms = now_ms;
        return check_end(m, now_ms);
    }
    if (!m->have_grav) {
        memcpy(m->grav, a, sizeof m->grav);
        m->have_grav = true;
        m->quiet_since_ms = now_ms;
    }
    float d[3] = {a[0] - m->grav[0], a[1] - m->grav[1], a[2] - m->grav[2]};
    m->dyn_g = norm3(d);
    m->gyro_mag = norm3(w);
    float dt = (float)m->cfg.sample_ms / 1000.0f, k = dt / (m->cfg.gravity_tau_s + dt);
    for (int i = 0; i < 3; i++) m->grav[i] += k * d[i];
    if (m->dyn_g > m->peak_g) m->peak_g = m->dyn_g;
    if (m->gyro_mag > m->peak_dps) m->peak_dps = m->gyro_mag;

    if (m->dyn_g >= m->cfg.accel_stop_g || m->gyro_mag >= m->cfg.gyro_stop_dps) {
        m->last_above_ms = now_ms;
        m->quiet_since_ms = now_ms;
    } else if (!m->have_ref && (uint32_t)(now_ms - m->quiet_since_ms) >= m->cfg.quiet_ms) {
        memcpy(m->ref, m->grav, sizeof m->ref);
        m->have_ref = true;
    }
    m->tilt_deg = m->have_ref ? angle_deg(m->grav, m->ref) : 0.0f;

    if (m->dyn_g >= m->cfg.accel_start_g || m->gyro_mag >= m->cfg.gyro_start_dps) {
        if (m->above < 255u) m->above++;
    } else {
        m->above = 0;
    }
    if (m->active) {
        m->event_in_window = true;
        return check_end(m, now_ms);
    }
    if (m->above >= m->cfg.confirm) {
        m->active = true;
        m->event_in_window = true;
        m->events++;
        return WM_M_START;
    }
    return WM_M_NONE;
}

void wm_motion_take_window(wm_motion_t *m, float *peak_g, float *peak_dps, bool *event)
{
    *peak_g = m->peak_g;
    *peak_dps = m->peak_dps;
    *event = m->event_in_window || m->active;
    m->peak_g = m->peak_dps = 0.0f;
    m->event_in_window = false;
}
