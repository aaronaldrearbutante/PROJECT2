/*
 * wm_json.c - bounded JSON encoders. Invalid measurements are encoded as null, never as an
 * old or placeholder number. All strings inserted here are compile-time constants or
 * validated identifiers, so no escaping is needed.
 */
#include "wm_core.h"
#include "mini_printf.h"
#include <stdarg.h>

typedef struct { char *b; size_t cap, n; bool bad; } w_t;

static void wr(w_t *w, const char *fmt, ...) __attribute__((format(printf, 2, 3)));
static void wr(w_t *w, const char *fmt, ...)
{
    if (w->bad) return;
    va_list ap;
    va_start(ap, fmt);
    int m = sig_vsnprintf(w->b + w->n, w->cap - w->n, fmt, ap);
    va_end(ap);
    if (m < 0 || (size_t)m >= w->cap - w->n) w->bad = true;
    else w->n += (size_t)m;
}

static int done(w_t *w)
{
    if (!w->bad) return (int)w->n;
    if (w->cap) w->b[0] = '\0';
    return -1;
}

static const char *tf(bool b) { return b ? "true" : "false"; }
static const char *onoff(bool b) { return b ? "ON" : "OFF"; }

static void num(w_t *w, const char *key, bool ok, float v, int prec)
{
    /* finite check without isfinite(): NaN fails both comparisons */
    if (ok && v > -1.0e6f && v < 1.0e6f) {
        if (prec == 1) wr(w, ",\"%s\":%.1f", key, (double)v);
        else if (prec == 2) wr(w, ",\"%s\":%.2f", key, (double)v);
        else wr(w, ",\"%s\":%.4f", key, (double)v);
    } else {
        wr(w, ",\"%s\":null", key);
    }
}

static void vec(w_t *w, const char *key, bool ok, const float v[3], int prec)
{
    if (!ok) wr(w, ",\"%s\":null", key);
    else if (prec == 4) wr(w, ",\"%s\":[%.4f,%.4f,%.4f]", key, (double)v[0], (double)v[1], (double)v[2]);
    else wr(w, ",\"%s\":[%.2f,%.2f,%.2f]", key, (double)v[0], (double)v[1], (double)v[2]);
}

static void bits(w_t *w, const char *key, uint32_t v, const char *const *names, unsigned n)
{
    const char *sep = "";
    wr(w, ",\"%s\":[", key);
    for (unsigned i = 0; i < n; i++) {
        if (v & (1u << i)) {
            wr(w, "%s\"%s\"", sep, names[i]);
            sep = ",";
        }
    }
    wr(w, "]");
}

static const char *const COND[] = {"temp_high", "temp_low", "humidity_high", "humidity_low", "light_low", "object_near"};
static const char *const FAULT[] = {"aht", "ap3216c", "icm20608", "microphone", "lcd", "matrix", "indicator"};
#define N(a) ((unsigned)(sizeof(a) / sizeof((a)[0])))

static void head(w_t *w, const char *type, const wm_ident_t *id)
{
    wr(w, "{\"v\":%d,\"type\":\"%s\",\"device_id\":\"%s\",\"src\":\"%s\",\"boot_id\":\"%s\",\"session\":\"%s\"",
       WM_SCHEMA_VERSION, type, id->device_id, id->src, id->boot_id, id->session);
}

static void indicator(w_t *w, const wm_indicator_t *i)
{
    const char *cmd = wm_action_name(i->commanded);
    wr(w, ",\"indicator\":{\"commanded\":%s%s%s,\"requested\":\"%s\",\"actual\":\"%s\",\"source\":\"%s\"}",
       cmd ? "\"" : "", cmd ? cmd : "null", cmd ? "\"" : "", onoff(i->requested), onoff(i->actual),
       wm_source_name(i->source));
}

int wm_json_telemetry(char *buf, size_t cap, const wm_ident_t *id, const wm_sample_t *s, const wm_indicator_t *ind,
                      const wm_sys_t *sys)
{
    w_t w = {buf, cap, 0, false};
    head(&w, "telemetry", id);
    wr(&w, ",\"seq\":%lu,\"uptime_ms\":%lu", (unsigned long)s->seq, (unsigned long)s->uptime_ms);
    num(&w, "temperature_c", s->env_ok, s->temp_c, 2);
    num(&w, "humidity_pct", s->env_ok, s->rh_pct, 2);
    num(&w, "light_lux", s->light_ok, s->lux, 1);
    if (s->prox_ok) wr(&w, ",\"proximity_raw\":%u", (unsigned)s->prox);
    else wr(&w, ",\"proximity_raw\":null");
    vec(&w, "accel_g", s->imu_ok, s->accel_g, 4);
    vec(&w, "gyro_dps", s->imu_ok, s->gyro_dps, 2);
    wr(&w, ",\"motion\":{\"active\":%s", tf(s->moving));
    wr(&w, ",\"event\":%s,\"events\":%lu", tf(s->moved_in_window), (unsigned long)s->motion_events);
    num(&w, "dyn_g", s->imu_ok, s->dyn_g, 4);
    num(&w, "peak_g", s->imu_ok, s->peak_g, 4);
    num(&w, "peak_dps", s->imu_ok, s->peak_dps, 2);
    num(&w, "tilt_deg", s->imu_ok && s->tilt_ok, s->tilt_deg, 2);
    wr(&w, "}");
    num(&w, "sound_dbfs", s->sound_ok, s->sound_dbfs, 1);
    wr(&w, ",\"valid\":{\"env\":%s,\"light\":%s,\"prox\":%s,\"imu\":%s,\"sound\":%s}", tf(s->env_ok),
       tf(s->light_ok), tf(s->prox_ok), tf(s->imu_ok), tf(s->sound_ok));
    bits(&w, "conditions", s->conditions, COND, N(COND));
    bits(&w, "faults", s->faults, FAULT, N(FAULT));
    indicator(&w, ind);
    wr(&w, ",\"health\":{\"heap_free\":%lu,\"heap_min\":%lu,\"stack_min_words\":%lu,\"sensor_late_max_us\":%lu",
       (unsigned long)sys->heap_free, (unsigned long)sys->heap_min, (unsigned long)sys->stack_min_words,
       (unsigned long)sys->sensor_late_max_us);
    wr(&w, ",\"queue_drops\":%lu,\"log_drops\":%lu,\"i2c_errors\":%lu,\"mqtt_reconnects\":%lu",
       (unsigned long)sys->queue_drops, (unsigned long)sys->log_drops, (unsigned long)sys->i2c_errors,
       (unsigned long)sys->mqtt_reconnects);
    wr(&w, ",\"wifi_disconnects\":%lu,\"telemetry_unsent\":%lu,\"rejected_msgs\":%lu}}",
       (unsigned long)sys->wifi_disconnects, (unsigned long)sys->telemetry_unsent,
       (unsigned long)sys->rejected_msgs);
    return done(&w);
}

int wm_json_status(char *buf, size_t cap, const wm_ident_t *id, const wm_fwinfo_t *fw, const wm_indicator_t *ind,
                   uint32_t faults, bool moving, uint32_t motion_events, uint32_t uptime_ms)
{
    w_t w = {buf, cap, 0, false};
    head(&w, "status", id);
    wr(&w, ",\"state\":\"online\",\"uptime_ms\":%lu,\"fw\":\"%s\",\"build\":\"%s\",\"reset\":\"%s\",\"modules\":\"%s\"",
       (unsigned long)uptime_ms, fw->fw, fw->build, fw->reset_cause, fw->modules);
    wr(&w, ",\"moving\":%s,\"motion_events\":%lu", tf(moving), (unsigned long)motion_events);
    bits(&w, "faults", faults, FAULT, N(FAULT));
    indicator(&w, ind);
    wr(&w, ",\"commands\":{\"accepted\":%lu,\"rejected\":%lu,\"duplicates\":%lu,\"local_toggles\":%lu}}",
       (unsigned long)ind->accepted, (unsigned long)ind->rejected, (unsigned long)ind->duplicates,
       (unsigned long)ind->local_toggles);
    return done(&w);
}

int wm_json_will(char *buf, size_t cap, const wm_ident_t *id)
{
    w_t w = {buf, cap, 0, false};
    head(&w, "status", id);
    wr(&w, ",\"state\":\"offline\",\"reason\":\"connection_lost\"}");
    return done(&w);
}

int wm_json_ack(char *buf, size_t cap, const wm_ident_t *id, const wm_ack_t *a)
{
    w_t w = {buf, cap, 0, false};
    const char *act = wm_action_name(a->action);
    head(&w, "ack", id);
    if (a->cmd_id[0]) wr(&w, ",\"cmd_id\":\"%s\"", a->cmd_id);
    else wr(&w, ",\"cmd_id\":null");
    wr(&w, ",\"action\":%s%s%s", act ? "\"" : "", act ? act : "null", act ? "\"" : "");
    wr(&w, ",\"result\":\"%s\"", a->accepted ? "accepted" : "rejected");
    if (a->accepted) wr(&w, ",\"reason\":null");
    else wr(&w, ",\"reason\":\"%s\"", wm_reject_name(a->reason));
    wr(&w, ",\"actual\":\"%s\",\"source\":\"%s\",\"uptime_ms\":%lu}", onoff(a->actual), wm_source_name(a->source),
       (unsigned long)a->uptime_ms);
    return done(&w);
}
