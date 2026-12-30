/* wm_config.h - non-secret project configuration. Credentials: include/wm_secrets.h (ignored). */
#ifndef WM_CONFIG_H
#define WM_CONFIG_H

#define FW_NAME            "wm-monitor"
#define FW_VERSION         "1.1.0"
#define WM_DEVICE_ID       "rtspark-wb01"
#define WM_TOPIC_ROOT      "bca182/wbmon"      /* real board only; tests use bca182-test/wbmon */

#define SENSOR_TICK_MS     20u                 /* IMU, 50 Hz */
#define SLOW_EVERY         100u                /* ticks: AHT and AP3216C every 2 s */
#define LIVE_EVERY         10u                 /* ticks: live value for LCD/control every 200 ms */
#define TELEMETRY_EVERY    250u                /* ticks: one telemetry sample every 5 s */
#define REINIT_EVERY       500u                /* ticks: re-init faulted sensors every 10 s */
#define SENSOR_FAULT_N     3u                  /* consecutive failures (slow sensors) */
#define IMU_FAULT_N        10u                 /* 200 ms without a good IMU read */
#define CONTROL_TICK_MS    20u                 /* buzzer/LED/IR service */
#define STATUS_PERIOD_MS   30000u
#define HEALTH_PERIOD_MS   10000u
#define DISPLAY_PERIOD_MS  500u
#define NET_STALL_MS       60000u              /* no frames while disconnected: restart the RW007 */
#define BEEP_HOLDOFF_MS    10000u              /* at most one movement chirp per 10 s */
#endif
