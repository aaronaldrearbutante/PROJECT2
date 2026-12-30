/*
 * app.h - task map, messages and shared objects (docs/architecture.md).
 *
 *  task     prio stack(words) trigger                     role
 *  sound    6    512          DMA notification, 16 ms     microphone level (never stored)
 *  control  5    640          g_ctl_q / 20 ms             only writer of the outputs; keys, commands
 *  sensor   4    640          vTaskDelayUntil 20 ms       all I2C sensors, movement, telemetry sample
 *  net      3    1024         RW007 notification / 20 ms  Wi-Fi, lwIP, MQTT (only caller of lwIP)
 *  display  2    640          vTaskDelayUntil 500 ms      LCD
 *  health   1    640          notification / 10 s         diagnostics, module self-test
 */
#ifndef WM_APP_H
#define WM_APP_H

#include <stdbool.h>
#include <stdint.h>
#include "FreeRTOS.h"
#include "queue.h"
#include "task.h"
#include "wm_config.h"
#include "wm_core.h"

typedef enum { CTL_KEY = 1, CTL_COMMAND, CTL_MOTION } ctl_kind_t;
typedef struct {
    uint8_t kind, key, motion;           /* ctl_kind_t, key_id_t, wm_motion_edge_t */
    bool oversize;
    uint16_t len;
    uint32_t t_ms, t_us;
    char session[WM_SESSION_MAX + 1];
    char payload[WM_CMD_MAX_LEN];
} ctl_msg_t;

typedef enum { OUT_STATUS = 1, OUT_ACK } out_kind_t;
typedef struct {
    uint8_t kind;
    wm_ack_t ack;
} out_msg_t;

/* FIFO queues */
extern QueueHandle_t g_ctl_q;            /* keys (ISR), commands (net), movement (sensor) -> control */
extern QueueHandle_t g_out_q;            /* acks and "publish status" requests -> net */
/* Length-1 mailboxes: writer uses xQueueOverwrite; readers get a consistent copy. */
extern QueueHandle_t g_tel_mb;           /* sensor -> net, consumed: the 5 s telemetry sample */
extern QueueHandle_t g_live_mb;          /* sensor -> control, display, health (xQueuePeek) */
extern QueueHandle_t g_ind_mb;           /* control -> net, display, health (xQueuePeek) */
extern QueueHandle_t g_sound_mb;         /* sound -> sensor (xQueuePeek) */

typedef struct { float dbfs; uint32_t t_ms; bool ok; } sound_level_t;

typedef struct { uint32_t loops, period_min_us, period_max_us, late_max_us, work_max_us; } timing_t;
extern timing_t g_t_sensor, g_t_control, g_t_display;
extern volatile uint32_t g_cmd_wait_max_us;      /* longest time a command waited in g_ctl_q */

/* Single-word flags/counters: one writer task each, atomic on Cortex-M4. */
extern volatile uint32_t g_ctl_drops, g_out_drops, g_tel_unsent, g_stack_min_words;
extern volatile bool g_mqtt_ready, g_buzzer_muted;
extern volatile uint8_t g_page;
extern volatile uint32_t g_module_faults;        /* WM_F_LCD | WM_F_MATRIX, set during start-up */

extern char g_boot_id[9];
enum { BROKER_NONE = 0, BROKER_FIXED, BROKER_BEACON };
extern char g_broker_ip[16];                     /* net task; "" until an address is known */
extern volatile uint8_t g_broker_src;
extern char g_modules[96];                       /* written before the scheduler starts */
extern const char *g_reset_cause;
extern TaskHandle_t g_task_health;

void out_request_status(void);                   /* any task */

void task_sound(void *arg);
void task_control(void *arg);
void task_sensor(void *arg);
void task_net(void *arg);
void task_display(void *arg);
void task_health(void *arg);

void module_diag_run(void);                      /* module_diag.c, health task only */

#endif
