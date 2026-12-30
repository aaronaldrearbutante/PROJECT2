/*
 * task_display.c - the only user of the LCD (FSMC). Low priority: a redraw never delays
 * sensing, control or the network. Draws the 3 s welcome screen once, then page 0 (overview) or
 * page 1 (system) every DISPLAY_PERIOD_MS. The drawing itself is in ui.c (host-tested).
 */
#include "app.h"
#include "bm_lcd.h"
#include "bsp.h"
#include "ui.h"
#include <string.h>

_Static_assert((int)UI_BROKER_NONE == (int)BROKER_NONE && (int)UI_BROKER_FIXED == (int)BROKER_FIXED &&
               (int)UI_BROKER_BEACON == (int)BROKER_BEACON, "broker source values differ");

#define WELCOME_FRAME_MS 40u

static ui_state_t s_ui;
static ui_model_t s_m;

static void welcome(void)
{
    uint32_t t0 = bm_time_ms(), frames = 0, work_max = 0;
    TickType_t wake = xTaskGetTickCount();
    for (;;) {
        uint32_t u = bm_time_us();
        bool more = ui_welcome(&s_ui, bm_time_ms() - t0);
        uint32_t work = bm_time_us() - u;
        if (work > work_max) work_max = work;
        if (!more) break;
        frames++;
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(WELCOME_FRAME_MS));
    }
    bm_log("#UI,welcome_ms=%lu,frames=%lu,frame_work_max_us=%lu", (unsigned long)(bm_time_ms() - t0),
           (unsigned long)frames, (unsigned long)work_max);
}

static void model(ui_model_t *m)
{
    (void)xQueuePeek(g_live_mb, &m->s, 0);
    (void)xQueuePeek(g_ind_mb, &m->ind, 0);
    m->mqtt_ready = g_mqtt_ready;
    m->muted = g_buzzer_muted;
    m->page = g_page;
    m->broker_src = g_broker_src;
    memcpy(m->broker_ip, g_broker_ip, sizeof m->broker_ip);
    m->broker_ip[sizeof m->broker_ip - 1] = '\0';
    m->fw = FW_VERSION;
    m->boot_id = g_boot_id;
    m->reset = g_reset_cause;
    m->uptime_s = bm_time_ms() / 1000u;
    m->heap = (uint32_t)xPortGetFreeHeapSize();
    m->unsent = g_tel_unsent;
    m->ctl_drops = g_ctl_drops;
    m->out_drops = g_out_drops;
    m->late_us = g_t_sensor.late_max_us;
}

void task_display(void *arg)
{
    (void)arg;
    lcd_info_t info;
    bool ok = lcd_init(&info);
    if (!ok) g_module_faults |= WM_F_LCD;    /* the only writer once the scheduler runs */
    bm_log("#LCD,present=%d,id=%04x", ok ? 1 : 0, info.id);
    ui_init(&s_ui);
    if (ok) welcome();
    TickType_t wake = xTaskGetTickCount();
    for (;;) {
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(DISPLAY_PERIOD_MS));
        uint32_t t = bm_time_us();
        if (ok) {
            model(&s_m);
            ui_draw(&s_ui, &s_m);
        }
        uint32_t work = bm_time_us() - t;
        if (work > g_t_display.work_max_us) g_t_display.work_max_us = work;
        g_t_display.loops++;
    }
}
