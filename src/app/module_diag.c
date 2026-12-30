/*
 * module_diag.c - operator-started self-test (RIGHT key) of modules that the normal
 * application does not need. Runs in the lowest-priority task. Results: "#DIAG,..." lines.
 *
 *   flash  W25Q JEDEC id and the first bytes (read only)
 *   sd     card-detect level and SDIO identification (never writes or formats)
 *   ir     sends one NEC test frame; a reflecting card over the IR LED returns it to the receiver
 *   codec  ES8388 I2C presence
 *   rtc    LSE/RTC start if needed, then checks that the calendar advances (time is NOT set:
 *          InfluxDB timestamps come from the ingestion service)
 * RGB matrix colours and the chirp are driven by the control task at the same time.
 * Side effect on the board: the RTC test may enable LSE/RTC in the backup domain.
 */
#include "app.h"
#include "audio_in.h"
#include "board_pins.h"
#include "bsp.h"
#include "ir_nec.h"
#include "rtc_clock.h"
#include "spi_flash.h"
#include <string.h>

static void diag_flash(void)
{
    w25q_info_t info = {0};
    uint8_t h[4] = {0};
    if (!spi2_lock(500)) {
        bm_log("#DIAG,flash,SKIP,bus_busy");
        return;
    }
    bool ok = w25q_read_id(&info) && w25q_read(0, h, sizeof h);
    spi2_unlock();
    bm_log("#DIAG,flash,%s,jedec=%02x%02x%02x,bytes=%lu,head=%02x%02x%02x%02x", ok ? "PASS" : "FAIL",
           info.manufacturer, info.mem_type, info.capacity, (unsigned long)info.size_bytes, h[0], h[1], h[2], h[3]);
}

#ifdef WM_FLASH_SCRATCH_TEST
/* Restores the original state: it only runs on a completely blank sector and erases it again. */
static bool sector_blank(uint32_t addr, uint8_t *buf)
{
    for (uint32_t off = 0; off < W25Q_SECTOR; off += W25Q_PAGE) {
        if (!w25q_read(addr + off, buf, W25Q_PAGE)) return false;
        for (uint32_t i = 0; i < W25Q_PAGE; i++)
            if (buf[i] != 0xFFu) return false;
    }
    return true;
}

static void diag_flash_scratch(void)
{
    static uint8_t buf[W25Q_PAGE];
    static const char text[] = "WM-SCRATCH-TEST";
    w25q_info_t info = {0};
    if (!spi2_lock(500)) {
        bm_log("#DIAG,flash_scratch,SKIP,bus_busy");
        return;
    }
    const char *res = "SKIP,not_blank";
    uint32_t addr = 0;
    if (!w25q_read_id(&info)) {
        res = "FAIL,no_flash";
    } else {
        addr = info.size_bytes - W25Q_SECTOR;
        if (sector_blank(addr, buf)) {
            bool ok = w25q_program_page(addr, (const uint8_t *)text, sizeof text) &&
                      w25q_read(addr, buf, sizeof text) && memcmp(buf, text, sizeof text) == 0;
            bool restored = w25q_erase_sector(addr) && sector_blank(addr, buf);
            res = !restored ? "FAIL,not_restored" : ok ? "PASS" : "FAIL,verify";
        }
    }
    spi2_unlock();
    bm_log("#DIAG,flash_scratch,%s,addr=%06lx", res, (unsigned long)addr);
}
#endif

static void diag_sd(void)
{
    static SD_HandleTypeDef sd;
    GPIO_InitTypeDef g = {0};
    __HAL_RCC_GPIOC_CLK_ENABLE();
    __HAL_RCC_GPIOD_CLK_ENABLE();
    __HAL_RCC_GPIOF_CLK_ENABLE();
    __HAL_RCC_SDIO_CLK_ENABLE();
    g.Pin = SD_CD_PIN;
    g.Mode = GPIO_MODE_INPUT;
    g.Pull = GPIO_NOPULL;
    HAL_GPIO_Init(SD_CD_PORT, &g);
    g.Mode = GPIO_MODE_AF_PP;
    g.Pull = GPIO_PULLUP;
    g.Speed = GPIO_SPEED_FREQ_HIGH;
    g.Alternate = GPIO_AF12_SDIO;
    g.Pin = GPIO_PIN_8 | GPIO_PIN_9 | GPIO_PIN_10 | GPIO_PIN_11 | GPIO_PIN_12;
    HAL_GPIO_Init(GPIOC, &g);
    g.Pin = GPIO_PIN_2;
    HAL_GPIO_Init(GPIOD, &g);
    int cd = HAL_GPIO_ReadPin(SD_CD_PORT, SD_CD_PIN) == GPIO_PIN_SET ? 1 : 0;
    memset(&sd, 0, sizeof sd);
    sd.Instance = SDIO;
    sd.Init.ClockEdge = SDIO_CLOCK_EDGE_RISING;
    sd.Init.ClockBypass = SDIO_CLOCK_BYPASS_DISABLE;
    sd.Init.ClockPowerSave = SDIO_CLOCK_POWER_SAVE_DISABLE;
    sd.Init.BusWide = SDIO_BUS_WIDE_1B;
    sd.Init.HardwareFlowControl = SDIO_HARDWARE_FLOW_CONTROL_DISABLE;   /* errata ES0182 */
    sd.Init.ClockDiv = 4;
    if (HAL_SD_Init(&sd) == HAL_OK) {
        HAL_SD_CardInfoTypeDef ci;
        (void)HAL_SD_GetCardInfo(&sd, &ci);
        bm_log("#DIAG,sd,PASS,cd=%d,type=%lu,blocks512=%lu", cd, (unsigned long)ci.CardType,
               (unsigned long)ci.LogBlockNbr);
    } else {
        bm_log("#DIAG,sd,NO_CARD,cd=%d,hal_error=%08lx", cd, (unsigned long)sd.ErrorCode);
    }
    (void)HAL_SD_DeInit(&sd);
}

static void diag_ir(void)
{
    uint32_t tx = ir_tx_frames(), rx = ir_rx_test_echoes();
    bool queued = ir_tx_send(IR_RELAY_ADDR, IR_CMD_TEST);
    vTaskDelay(pdMS_TO_TICKS(400));
    uint32_t echoes = ir_rx_test_echoes() - rx;
    bm_log("#DIAG,ir,%s,queued=%d,sent=%lu,echoes=%lu,edges=%lu", echoes ? "PASS" : "NO_ECHO", queued ? 1 : 0,
           (unsigned long)(ir_tx_frames() - tx), (unsigned long)echoes, (unsigned long)ir_rx_edges());
}

static void diag_rtc(void)
{
    bool was_running = false;
    rtc_time_t a = {0}, b = {0};
    rtc_src_t src = rtc_init(&was_running);
    bool ok = src != RTC_SRC_NONE && rtc_get(&a);
    vTaskDelay(pdMS_TO_TICKS(2100));
    ok = ok && rtc_get(&b);
    uint32_t sa = a.hour * 3600u + a.min * 60u + a.sec, sb = b.hour * 3600u + b.min * 60u + b.sec;
    uint32_t d = (sb + 86400u - sa) % 86400u;
    bm_log("#DIAG,rtc,%s,src=%s,was_running=%d,advance_s=%lu,calendar_not_set=%02u:%02u:%02u",
           ok && d >= 1u && d <= 3u ? "PASS" : "FAIL", rtc_src_name(src), was_running ? 1 : 0, (unsigned long)d,
           b.hour, b.min, b.sec);
}

void module_diag_run(void)
{
    uint8_t reg0 = 0;
    bm_log("#DIAG,start");
    diag_flash();
#ifdef WM_FLASH_SCRATCH_TEST
    diag_flash_scratch();
#endif
    diag_sd();
    diag_ir();
    bool codec = audio_codec_probe(&reg0);
    bm_log("#DIAG,codec,%s,reg00=%02x", codec ? "PASS" : "FAIL", reg0);
    diag_rtc();
    bm_log("#DIAG,matrix_leds_lcd_buzzer,OBSERVE,confirm_visually");
    bm_log("#DIAG,end");
}
