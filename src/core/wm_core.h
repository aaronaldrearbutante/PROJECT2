/*
 * wm_core.h - portable application logic (C11, no HAL, no RTOS, no heap).
 *
 * Everything here is compiled unchanged into the firmware, the host unit tests
 * (tests/host/test_core.c) and the mock device (tests/host/host_device.c).
 */
#ifndef WM_CORE_H
#define WM_CORE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define WM_SCHEMA_VERSION       1
#define WM_CMD_MAX_LEN          256u     /* bytes of one command payload */
#define WM_CMD_ID_MAX           36u      /* characters, fits a UUID */
#define WM_SESSION_MAX          20u      /* "xxxxxxxx-nnnnnnnnnn" */
#define WM_CMD_MAX_WINDOW_MS    30000u   /* a command may not be valid for longer than this */
#define WM_CMD_QUEUE_MAX_AGE_MS 2000u    /* older commands in the control queue are rejected */
#define WM_DEDUPE_N             16u
#define WM_JSON_MAX             1400u    /* upper bound of any published message */
#define WM_WILL_MAX             255u     /* lwIP stores the will length in 8 bits */

/* ---- wrap-safe time comparison: true when a is at or after b ------------------ */
static inline bool wm_time_reached(uint32_t a, uint32_t b) { return (int32_t)(a - b) >= 0; }

/* ---- sensor health ------------------------------------------------------------- */
typedef enum { WM_Q_UNKNOWN = 0, WM_Q_OK, WM_Q_STALE, WM_Q_FAULT } wm_quality_t;
typedef struct {
    uint32_t last_ok_ms, fails, errors_total;
    bool ever_ok;
} wm_health_t;
void wm_health_mark(wm_health_t *h, bool ok, uint32_t now_ms);
/* FAULT after fault_after consecutive failures; OK only with a success within max_age_ms. */
wm_quality_t wm_health_quality(const wm_health_t *h, uint32_t now_ms, uint32_t max_age_ms, uint32_t fault_after);

/* ---- raw conversions (registers configured in drivers/sensors.c) ----------------- */
void wm_imu_scale(const int16_t accel_raw[3], const int16_t gyro_raw[3], float accel_g[3], float gyro_dps[3]);
bool wm_env_plausible(float temp_c, float rh_pct);
bool wm_imu_plausible(const float accel_g[3], const float gyro_dps[3]);
/* RMS of 16-bit samples -> dB relative to a full-scale sine (uncalibrated level, not dB SPL). */
float wm_rms_to_dbfs(float rms);

/* ---- environmental conditions with hysteresis ------------------------------------ */
typedef enum {
    WM_C_TEMP_HIGH = 1u << 0, WM_C_TEMP_LOW = 1u << 1, WM_C_RH_HIGH = 1u << 2,
    WM_C_RH_LOW = 1u << 3, WM_C_LIGHT_LOW = 1u << 4, WM_C_OBJECT_NEAR = 1u << 5
} wm_condition_t;
#define WM_TEMP_HIGH_ON    32.0f
#define WM_TEMP_HIGH_OFF   31.0f
#define WM_TEMP_LOW_ON     18.0f
#define WM_TEMP_LOW_OFF    19.0f
#define WM_RH_HIGH_ON      75.0f
#define WM_RH_HIGH_OFF     72.0f
#define WM_RH_LOW_ON       30.0f
#define WM_RH_LOW_OFF      33.0f
#define WM_LIGHT_LOW_ON    50.0f
#define WM_LIGHT_LOW_OFF   70.0f
#define WM_NEAR_ON         516.0f        /* counts; Lab 4 measured 0-10 (clear) and ~1023 (hand) */
#define WM_NEAR_OFF        263.0f
/* A condition whose input is not valid is cleared: no alert is raised from missing data. */
uint32_t wm_conditions_update(uint32_t cur, bool env_ok, float temp_c, float rh_pct, bool light_ok, float lux,
                              bool prox_ok, float prox);

/* ---- movement detector ------------------------------------------------------------ */
typedef struct {
    float accel_start_g, accel_stop_g;   /* |acceleration - gravity estimate| */
    float gyro_start_dps, gyro_stop_dps; /* |angular rate| */
    uint8_t confirm;                     /* consecutive samples above a start threshold */
    uint32_t quiet_ms;                   /* below both stop thresholds for this long = end */
    uint32_t sample_ms;
    float gravity_tau_s;
} wm_motion_cfg_t;
extern const wm_motion_cfg_t WM_MOTION_DEFAULT;

typedef enum { WM_M_NONE = 0, WM_M_START, WM_M_END } wm_motion_edge_t;
typedef struct {
    wm_motion_cfg_t cfg;
    float grav[3], ref[3];
    bool have_grav, have_ref, active, event_in_window;
    uint8_t above;
    uint32_t last_above_ms, quiet_since_ms, events;
    float dyn_g, gyro_mag, tilt_deg;     /* latest sample */
    float peak_g, peak_dps;              /* since the last wm_motion_take_window() */
} wm_motion_t;
void wm_motion_init(wm_motion_t *m, const wm_motion_cfg_t *cfg, uint32_t now_ms);
/* Feed one sample every cfg.sample_ms. valid = false: the sample is not evaluated. */
wm_motion_edge_t wm_motion_update(wm_motion_t *m, const float accel_g[3], const float gyro_dps[3], bool valid,
                                  uint32_t now_ms);
/* Returns the window peaks and whether movement occurred in it, then starts a new window. */
void wm_motion_take_window(wm_motion_t *m, float *peak_g, float *peak_dps, bool *event);

/* ---- commands ----------------------------------------------------------------------- */
typedef enum { WM_ACT_NONE = 0, WM_ACT_ON, WM_ACT_OFF } wm_action_t;
typedef enum {
    WM_REJ_NONE = 0, WM_REJ_TOO_LARGE, WM_REJ_BAD_JSON, WM_REJ_UNKNOWN_FIELD, WM_REJ_MISSING_FIELD,
    WM_REJ_BAD_VERSION, WM_REJ_BAD_CMD_ID, WM_REJ_UNSUPPORTED_ACTION, WM_REJ_STALE_SESSION, WM_REJ_EXPIRED,
    WM_REJ_BAD_EXPIRY, WM_REJ_STALE_QUEUE, WM_REJ_DUPLICATE, WM_REJ_OUTPUT_FAULT, WM_REJ_BUSY, WM_REJ__COUNT
} wm_reject_t;
typedef struct {
    char cmd_id[WM_CMD_ID_MAX + 1];      /* "" when missing or invalid */
    char session[WM_SESSION_MAX + 1];
    wm_action_t action;
    uint32_t expires_uptime_ms;
} wm_command_t;
/* Strict parser for one flat JSON object (no escapes, no nesting, no unknown or repeated keys). */
wm_reject_t wm_command_parse(const char *buf, size_t len, wm_command_t *out);
const char *wm_reject_name(wm_reject_t r);
const char *wm_action_name(wm_action_t a);   /* "ON", "OFF" or NULL */

/* ---- output control: one owner, last valid action wins -------------------------------- */
typedef enum { WM_SRC_BOOT = 0, WM_SRC_LOCAL, WM_SRC_REMOTE } wm_source_t;
const char *wm_source_name(wm_source_t s);

typedef struct {
    void (*write)(void *ctx, bool on);
    bool (*read)(void *ctx);             /* actual pin level, not the requested value */
    void *ctx;
} wm_output_if_t;

typedef struct {
    wm_action_t commanded;               /* last accepted REMOTE command, NONE before the first */
    bool requested;                      /* last valid request from any source */
    bool actual;                         /* read back from the pin */
    bool fault;                          /* requested != actual after a write */
    wm_source_t source;                  /* source of the last valid request */
    uint32_t accepted, rejected, duplicates, local_toggles;
} wm_indicator_t;

typedef struct {
    wm_output_if_t io;
    wm_indicator_t ind;
    char seen[WM_DEDUPE_N][WM_CMD_ID_MAX + 1];
    uint8_t seen_pos;
} wm_control_t;

typedef struct {
    char cmd_id[WM_CMD_ID_MAX + 1];
    wm_action_t action;
    bool accepted;
    wm_reject_t reason;
    bool actual;
    wm_source_t source;
    uint32_t uptime_ms;
} wm_ack_t;

void wm_control_init(wm_control_t *c, const wm_output_if_t *io);   /* drives the safe default: OFF */
void wm_control_local_toggle(wm_control_t *c);                     /* toggles relative to the ACTUAL state */
/* Validates and applies one received message. session = the MQTT session it was received in. */
void wm_control_command(wm_control_t *c, const char *payload, size_t len, bool oversize, const char *session,
                        uint32_t rx_ms, uint32_t now_ms, wm_ack_t *ack);
void wm_control_refresh(wm_control_t *c);                          /* re-reads the actual state */

/* ---- reconnect policy --------------------------------------------------------------------- */
#define WM_BACKOFF_MAX_MS 30000u
uint32_t wm_backoff_ms(uint32_t failures);                          /* 1 s, 2 s, 4 s ... 30 s */
/* True when the Wi-Fi module should be restarted: not connected to the broker and no frame
 * received from the network for stall_ms. */
typedef struct {
    uint32_t last_rx, since_ms;
    bool armed;
} wm_stall_t;
bool wm_net_stalled(wm_stall_t *s, bool mqtt_ready, uint32_t rx_frames, uint32_t now_ms, uint32_t stall_ms);

/* ---- messages --------------------------------------------------------------------------------- */
typedef struct {
    uint32_t seq, uptime_ms;             /* one seq per scheduled telemetry period, sent or not */
    bool env_ok, light_ok, prox_ok, imu_ok, tilt_ok, sound_ok;
    float temp_c, rh_pct, lux;
    uint16_t prox;
    float accel_g[3], gyro_dps[3];
    float dyn_g, peak_g, peak_dps, tilt_deg;
    bool moving, moved_in_window;
    uint32_t motion_events;
    float sound_dbfs;
    uint32_t conditions;                 /* wm_condition_t bits */
    uint32_t faults;                     /* wm_fault_t bits */
} wm_sample_t;

typedef enum {
    WM_F_AHT = 1u << 0, WM_F_AP3216C = 1u << 1, WM_F_ICM20608 = 1u << 2, WM_F_MICROPHONE = 1u << 3,
    WM_F_LCD = 1u << 4, WM_F_MATRIX = 1u << 5, WM_F_INDICATOR = 1u << 6
} wm_fault_t;

typedef struct {
    uint32_t heap_free, heap_min, stack_min_words, sensor_late_max_us, queue_drops, log_drops, i2c_errors;
    uint32_t mqtt_reconnects, wifi_disconnects, telemetry_unsent, rejected_msgs;
} wm_sys_t;

typedef struct {
    const char *device_id, *src;         /* src: "device" on the board, "synthetic" in the mock */
    const char *boot_id, *session;
} wm_ident_t;

typedef struct {
    const char *fw, *build, *reset_cause, *modules;   /* modules: short comma-separated list */
} wm_fwinfo_t;

/* All encoders return the length, or -1 if the message does not fit (nothing partial is sent). */
int wm_json_telemetry(char *buf, size_t cap, const wm_ident_t *id, const wm_sample_t *s, const wm_indicator_t *ind,
                      const wm_sys_t *sys);
int wm_json_status(char *buf, size_t cap, const wm_ident_t *id, const wm_fwinfo_t *fw, const wm_indicator_t *ind,
                   uint32_t faults, bool moving, uint32_t motion_events, uint32_t uptime_ms);
int wm_json_will(char *buf, size_t cap, const wm_ident_t *id);
int wm_json_ack(char *buf, size_t cap, const wm_ident_t *id, const wm_ack_t *a);

#endif
