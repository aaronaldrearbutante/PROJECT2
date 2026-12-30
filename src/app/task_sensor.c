/*
 * task_sensor.c - acquisition on one 20 ms vTaskDelayUntil schedule.
 *   every tick (20 ms)  ICM-20608 accelerometer + gyroscope, movement detector
 *   every 2 s           AP3216C; AHT trigger, then fetch 100 ms later (conversion takes 80 ms)
 *   every 200 ms        live sample for control, display and health
 *   every 5 s           telemetry sample; seq counts scheduled samples, sent or not
 *   every 10 s          re-init of faulted sensors (an IMU re-init delays this task by about
 *                       120 ms; it is placed away from the AHT trigger/fetch ticks)
 * Every read is checked; invalid or old values are flagged and later encoded as null.
 */
#include "app.h"
#include "bsp.h"
#include "sensors.h"
#include <string.h>

#define SLOW_MAX_AGE_MS  (3u * SLOW_EVERY * SENSOR_TICK_MS)
#define IMU_MAX_AGE_MS   (IMU_FAULT_N * SENSOR_TICK_MS)
#define SOUND_MAX_AGE_MS 3000u

typedef struct {
    bool up_imu, up_als, up_aht, ps_valid;
    wm_health_t h_imu, h_als, h_aht;
    wm_motion_t motion;
    wm_sample_t s;
} sens_t;
static sens_t S;

static void timing(uint32_t t_us, uint32_t *prev_us, uint32_t *ideal_us, bool measure)
{
    uint32_t period = t_us - *prev_us;
    *prev_us = t_us;
    *ideal_us += SENSOR_TICK_MS * 1000u;
    int32_t late = (int32_t)(t_us - *ideal_us);
    if (!measure) return;
    if (g_t_sensor.period_min_us == 0 || period < g_t_sensor.period_min_us) g_t_sensor.period_min_us = period;
    if (period > g_t_sensor.period_max_us) g_t_sensor.period_max_us = period;
    if (late > 0 && (uint32_t)late > g_t_sensor.late_max_us) g_t_sensor.late_max_us = (uint32_t)late;
}

static void post_motion(wm_motion_edge_t e, uint32_t now)
{
    static ctl_msg_t m;
    memset(&m, 0, sizeof m);
    m.kind = CTL_MOTION;
    m.motion = (uint8_t)e;
    m.t_ms = now;
    m.t_us = bm_time_us();
    if (xQueueSend(g_ctl_q, &m, 0) != pdTRUE) g_ctl_drops++;
    bm_log("#MOTION,%s,events=%lu,dyn_g=%.3f,gyro_dps=%.1f,tilt=%.1f", e == WM_M_START ? "start" : "end",
           (unsigned long)S.motion.events, (double)S.motion.dyn_g, (double)S.motion.gyro_mag,
           (double)S.motion.tilt_deg);
}

static void read_imu(uint32_t now)
{
    bm_raw_imu_t r;
    bool ok = S.up_imu && icm_read(&r, NULL) == IMU_OK;
    if (ok) {
        const int16_t a[3] = {r.ax, r.ay, r.az}, w[3] = {r.gx, r.gy, r.gz};
        wm_imu_scale(a, w, S.s.accel_g, S.s.gyro_dps);
        ok = wm_imu_plausible(S.s.accel_g, S.s.gyro_dps);
    }
    wm_health_mark(&S.h_imu, ok, now);
    wm_motion_edge_t e = wm_motion_update(&S.motion, S.s.accel_g, S.s.gyro_dps, ok, now);
    if (e != WM_M_NONE) post_motion(e, now);
}

static void read_als(uint32_t now)
{
    als_reading_t a;
    bool ok = S.up_als && ap3216c_read(&a);
    wm_health_mark(&S.h_als, ok, now);
    if (ok) {
        S.s.lux = ap3216c_lux(a.als);
        S.s.prox = a.ps;
        S.ps_valid = a.ps_valid;         /* false under strong infrared (datasheet overflow flag) */
    }
}

static void fetch_aht(uint32_t now)
{
    float t = 0.0f, rh = 0.0f;
    bool ok = S.up_aht && aht21_fetch(&t, &rh) == AHT_OK && wm_env_plausible(t, rh);
    wm_health_mark(&S.h_aht, ok, now);
    if (ok) {
        S.s.temp_c = t;
        S.s.rh_pct = rh;
    }
}

static void evaluate(uint32_t now)
{
    wm_sample_t *s = &S.s;
    wm_quality_t qe = wm_health_quality(&S.h_aht, now, SLOW_MAX_AGE_MS, SENSOR_FAULT_N);
    wm_quality_t ql = wm_health_quality(&S.h_als, now, SLOW_MAX_AGE_MS, SENSOR_FAULT_N);
    wm_quality_t qi = wm_health_quality(&S.h_imu, now, IMU_MAX_AGE_MS, IMU_FAULT_N);
    sound_level_t snd = {0};
    bool have = xQueuePeek(g_sound_mb, &snd, 0) == pdTRUE;

    s->uptime_ms = now;
    s->env_ok = qe == WM_Q_OK;
    s->light_ok = ql == WM_Q_OK;
    s->prox_ok = s->light_ok && S.ps_valid;
    s->imu_ok = qi == WM_Q_OK;
    s->tilt_ok = S.motion.have_ref;
    s->sound_ok = have && snd.ok && (uint32_t)(now - snd.t_ms) <= SOUND_MAX_AGE_MS;
    s->sound_dbfs = snd.dbfs;
    s->dyn_g = S.motion.dyn_g;
    s->tilt_deg = S.motion.tilt_deg;
    s->moving = S.motion.active;
    s->motion_events = S.motion.events;
    s->conditions = wm_conditions_update(s->conditions, s->env_ok, s->temp_c, s->rh_pct, s->light_ok, s->lux,
                                         s->prox_ok, (float)s->prox);
    uint32_t f = g_module_faults;
    if (qe == WM_Q_FAULT) f |= WM_F_AHT;
    if (ql == WM_Q_FAULT) f |= WM_F_AP3216C;
    if (qi == WM_Q_FAULT) f |= WM_F_ICM20608;
    if (have && !s->sound_ok) f |= WM_F_MICROPHONE;
    if (f != s->faults) {
        bm_log("#FAULTS,old=%02lx,new=%02lx", (unsigned long)s->faults, (unsigned long)f);
        s->faults = f;
        out_request_status();
    }
}

static void reinit_faulted(void)
{
    imu_info_t imu;
    if (S.h_imu.fails >= IMU_FAULT_N) S.up_imu = icm_init(&imu);
    if (S.h_als.fails >= SENSOR_FAULT_N) S.up_als = ap3216c_init();
    if (S.h_aht.fails >= SENSOR_FAULT_N) S.up_aht = aht21_init(NULL) == AHT_OK;
}

void task_sensor(void *arg)
{
    (void)arg;
    imu_info_t imu;
    uint8_t aht_status = 0;
    S.up_imu = icm_init(&imu);
    S.up_als = ap3216c_init();
    S.up_aht = aht21_init(&aht_status) == AHT_OK;
    bm_log("#SENS,icm=%d,whoami=0x%02x,cfg_ok=%d,ap3216c=%d,aht=%d,aht_status=0x%02x", S.up_imu ? 1 : 0, imu.whoami,
           imu.config_verified ? 1 : 0, S.up_als ? 1 : 0, S.up_aht ? 1 : 0, aht_status);
    wm_motion_init(&S.motion, &WM_MOTION_DEFAULT, bm_time_ms());

    TickType_t wake = xTaskGetTickCount();
    uint32_t tick = 0, prev_us = bm_time_us(), ideal_us = prev_us;
    for (;;) {
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(SENSOR_TICK_MS));
        uint32_t t0 = bm_time_us(), now = bm_time_ms();
        timing(t0, &prev_us, &ideal_us, tick > 5u);
        tick++;

        read_imu(now);
        uint32_t phase = tick % SLOW_EVERY;
        if (phase == 1u) {
            if (S.up_aht) (void)aht21_trigger();       /* a failed trigger makes the fetch fail */
        } else if (phase == 6u) {
            fetch_aht(now);
        } else if (phase == 50u) {
            read_als(now);
        }
        if (tick % LIVE_EVERY == 0u) {
            evaluate(now);
            xQueueOverwrite(g_live_mb, &S.s);
        }
        if (tick % TELEMETRY_EVERY == 0u) {            /* also a LIVE tick: S.s is current */
            S.s.seq++;
            wm_motion_take_window(&S.motion, &S.s.peak_g, &S.s.peak_dps, &S.s.moved_in_window);
            xQueueOverwrite(g_tel_mb, &S.s);
        }
        if (tick % REINIT_EVERY == 270u) reinit_faulted();

        uint32_t work = bm_time_us() - t0;
        if (work > g_t_sensor.work_max_us) g_t_sensor.work_max_us = work;
        g_t_sensor.loops++;
    }
}
