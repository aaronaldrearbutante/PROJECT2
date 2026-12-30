/*
 * app_main.c - boot sequence, shared objects, key interrupt, task creation.
 */
#include "app.h"
#include "bm_ported.h"
#include "board_io.h"
#include "bsp.h"
#include "i2c_buses.h"
#include "led_matrix.h"
#include "mini_printf.h"
#include "spi_flash.h"

QueueHandle_t g_ctl_q, g_out_q, g_tel_mb, g_live_mb, g_ind_mb, g_sound_mb;
timing_t g_t_sensor, g_t_control, g_t_display;
volatile uint32_t g_ctl_drops, g_out_drops, g_tel_unsent, g_stack_min_words, g_cmd_wait_max_us, g_module_faults;
volatile bool g_mqtt_ready, g_buzzer_muted;
volatile uint8_t g_page;
char g_boot_id[9], g_modules[96];
const char *g_reset_cause;
TaskHandle_t g_task_health;

void out_request_status(void)
{
    out_msg_t m = {.kind = OUT_STATUS};
    if (xQueueSend(g_out_q, &m, 0) != pdTRUE) g_out_drops++;   /* status is also sent every 30 s */
}

/* Both edges of every key (board_io.c). bm_key_edge() reports one press per physical press. */
void app_key_isr(key_id_t k, uint32_t t_us)
{
    static bm_key_db_t db[KEY_COUNT];
    static ctl_msg_t m;                  /* static: too large for the ISR stack; keys share one priority */
    if (!bm_key_edge(&db[k], key_is_down(k), t_us, 50000u)) return;
    if (g_ctl_q == NULL || xTaskGetSchedulerState() != taskSCHEDULER_RUNNING) return;
    BaseType_t woken = pdFALSE;
    m.kind = CTL_KEY;
    m.key = (uint8_t)k;
    m.t_ms = xTaskGetTickCountFromISR();
    m.t_us = t_us;
    if (xQueueSendFromISR(g_ctl_q, &m, &woken) != pdTRUE) g_ctl_drops++;
    portYIELD_FROM_ISR(woken);
}

static uint32_t random_word(void)
{
    __HAL_RCC_RNG_CLK_ENABLE();
    RNG->CR |= RNG_CR_RNGEN;
    for (int i = 0; i < 100000; i++)
        if (RNG->SR & RNG_SR_DRDY) return RNG->DR;
    return DWT->CYCCNT ^ TIM2->CNT ^ 0x5A17C0DEu;              /* RNG failure: still differs between boots */
}

int main(void)
{
    HAL_Init();
    bm_clock_init();
    bm_time_init();
    board_io_init();                     /* safe state first: LEDs off, buzzer off, RS485 receive */
    bm_console_init();
    uint32_t csr = 0;
    g_reset_cause = bm_reset_cause(&csr);
    sig_snprintf(g_boot_id, sizeof g_boot_id, "%08lx", (unsigned long)random_word());
    bm_log("#BOOT,fw=%s,ver=%s,build=%s %s,reset=%s,csr=%08lx,boot_id=%s", FW_NAME, FW_VERSION, __DATE__, __TIME__,
           g_reset_cause, (unsigned long)csr, g_boot_id);
    bm_log("#CLOCK,hse_ok=%d,sysclk=%lu,pclk1=%lu,pclk2=%lu", g_clock.hse_ok ? 1 : 0,
           (unsigned long)g_clock.sysclk_hz, (unsigned long)g_clock.pclk1_hz, (unsigned long)g_clock.pclk2_hz);

    bool i2c_ok = i2c2_init();
    sw_i2c_init();
    bool spi_ok = spi2_init();
    bool mtx_ok = matrix_init();
    if (!mtx_ok) g_module_faults |= WM_F_MATRIX;
    sig_snprintf(g_modules, sizeof g_modules, "i2c2=%d,spi2=%d,matrix=%d,rtos=%s", i2c_ok ? 1 : 0, spi_ok ? 1 : 0,
                 mtx_ok ? 1 : 0, tskKERNEL_VERSION_NUMBER);
    bm_log("#INIT,%s", g_modules);

    i2c2_rtos_init();
    spi2_rtos_init();
    g_ctl_q = xQueueCreate(8, sizeof(ctl_msg_t));
    g_out_q = xQueueCreate(8, sizeof(out_msg_t));
    g_tel_mb = xQueueCreate(1, sizeof(wm_sample_t));
    g_live_mb = xQueueCreate(1, sizeof(wm_sample_t));
    g_ind_mb = xQueueCreate(1, sizeof(wm_indicator_t));
    g_sound_mb = xQueueCreate(1, sizeof(sound_level_t));
    if (!g_ctl_q || !g_out_q || !g_tel_mb || !g_live_mb || !g_ind_mb || !g_sound_mb) bm_fatal("queue create");
    vQueueAddToRegistry(g_ctl_q, "ctl");
    vQueueAddToRegistry(g_out_q, "out");

    bool ok = xTaskCreate(task_sound, "sound", 512, NULL, 6, NULL) == pdPASS;
    ok = ok && xTaskCreate(task_control, "control", 640, NULL, 5, NULL) == pdPASS;
    ok = ok && xTaskCreate(task_sensor, "sensor", 640, NULL, 4, NULL) == pdPASS;
    ok = ok && xTaskCreate(task_net, "net", 1024, NULL, 3, NULL) == pdPASS;
    ok = ok && xTaskCreate(task_display, "display", 640, NULL, 2, NULL) == pdPASS;
    ok = ok && xTaskCreate(task_health, "health", 640, NULL, 1, &g_task_health) == pdPASS;
    if (!ok) bm_fatal("task create");
    vTaskStartScheduler();
    bm_fatal("scheduler returned");
}
