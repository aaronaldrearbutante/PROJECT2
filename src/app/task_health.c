/*
 * task_health.c - lowest priority. Every 10 s it prints identification, per-task CPU and stack
 * use, timing extremes and counters. The RIGHT key notifies it to run the module self-test.
 */
#include "app.h"
#include "audio_in.h"
#include "bsp.h"
#include "i2c_buses.h"
#include "mqtt_link.h"
#include "net_port.h"

#define MAX_TASKS 12u

static void report_tasks(void)
{
    static TaskStatus_t ts[MAX_TASKS];
    static uint32_t prev[MAX_TASKS + 1u], prev_total;
    uint32_t total = 0, stack_min = UINT32_MAX;
    UBaseType_t n = uxTaskGetSystemState(ts, MAX_TASKS, &total);
    uint32_t dt = total - prev_total;
    prev_total = total;
    for (UBaseType_t i = 0; i < n; i++) {
        uint32_t k = ts[i].xTaskNumber <= MAX_TASKS ? ts[i].xTaskNumber : 0u;
        uint32_t d = ts[i].ulRunTimeCounter - prev[k];
        prev[k] = ts[i].ulRunTimeCounter;
        if (ts[i].usStackHighWaterMark < stack_min) stack_min = ts[i].usStackHighWaterMark;
        bm_log("#TASK,%s,prio=%lu,stack_free_words=%u,cpu_permille=%lu", ts[i].pcTaskName,
               (unsigned long)ts[i].uxCurrentPriority, (unsigned)ts[i].usStackHighWaterMark,
               dt ? (unsigned long)((uint64_t)d * 1000u / dt) : 0ul);
    }
    g_stack_min_words = n ? stack_min : 0u;
}

static void report(void)
{
    bm_log("#ID,fw=%s,ver=%s,build=%s %s,boot_id=%s,device=%s,reset=%s", FW_NAME, FW_VERSION, __DATE__, __TIME__,
           g_boot_id, WM_DEVICE_ID, g_reset_cause);
    report_tasks();
    bm_log("#TIMING,sensor_loops=%lu,period_us=%lu..%lu,late_max_us=%lu,work_max_us=%lu,ctl_period_max_us=%lu,"
           "ctl_work_max_us=%lu,cmd_wait_max_us=%lu,lcd_work_max_us=%lu",
           (unsigned long)g_t_sensor.loops, (unsigned long)g_t_sensor.period_min_us,
           (unsigned long)g_t_sensor.period_max_us, (unsigned long)g_t_sensor.late_max_us,
           (unsigned long)g_t_sensor.work_max_us, (unsigned long)g_t_control.period_max_us,
           (unsigned long)g_t_control.work_max_us, (unsigned long)g_cmd_wait_max_us,
           (unsigned long)g_t_display.work_max_us);
    bm_log("#HEALTH,uptime_ms=%lu,heap_free=%lu,heap_min=%lu,ctl_drops=%lu,out_drops=%lu,log_drops=%lu,"
           "i2c_err=%lu,i2c_recov=%lu,swi2c_err=%lu,audio_halves=%lu,audio_overruns=%lu,audio_err=%lu",
           (unsigned long)bm_time_ms(), (unsigned long)xPortGetFreeHeapSize(),
           (unsigned long)xPortGetMinimumEverFreeHeapSize(), (unsigned long)g_ctl_drops, (unsigned long)g_out_drops,
           (unsigned long)bm_console_dropped(), (unsigned long)g_i2c2_errors, (unsigned long)g_i2c2_recoveries,
           (unsigned long)g_swi2c_errors, (unsigned long)g_audio_stats.halves, (unsigned long)g_audio_stats.overruns,
           (unsigned long)g_audio_stats.dma_errors);
    bm_log("#NETSTAT,wifi=%d,mqtt=%d,connects=%lu,failures=%lu,drops=%lu,published=%lu,acked=%lu,pub_failed=%lu,"
           "refused=%lu,unsent=%lu,wifi_disc=%lu,rw007_resets=%lu",
           (int)net_state(), (int)ml_state(), (unsigned long)g_ml_stats.connects_ok,
           (unsigned long)g_ml_stats.failures, (unsigned long)g_ml_stats.disconnects,
           (unsigned long)g_ml_stats.published, (unsigned long)g_ml_stats.pub_acked,
           (unsigned long)g_ml_stats.pub_failed, (unsigned long)g_ml_stats.pub_refused, (unsigned long)g_tel_unsent,
           (unsigned long)g_net_stats.disconnects, (unsigned long)g_net_stats.module_resets);
}

void task_health(void *arg)
{
    (void)arg;
    const TickType_t period = pdMS_TO_TICKS(HEALTH_PERIOD_MS);
    TickType_t last = xTaskGetTickCount();
    for (;;) {
        TickType_t since = xTaskGetTickCount() - last;
        if (ulTaskNotifyTake(pdTRUE, since >= period ? 0 : period - since) != 0) module_diag_run();
        if ((TickType_t)(xTaskGetTickCount() - last) >= period) {
            last = xTaskGetTickCount();
            report();
        }
    }
}
