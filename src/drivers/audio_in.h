/* From BCA182 Project 1 (src/drivers/audio_in.h), reduced to a level meter for Project 2. */
/*
 * audio_in.h - ES8388 microphone capture over I2S3 (full duplex: SPI3 master TX
 * provides MCLK/BCLK/LRCK, I2S3ext receives ADCDAT), 16 kHz, 16-bit, stereo frames.
 *
 * Evidence: schematic HW1.1 sheet 9; vendor BSP bsp/stm32/stm32f407-rt-spark
 * board/ports/audio (Apache-2.0): ES8388 slave mode, I2S Philips 16-bit,
 * I2S3ext RX on DMA1 Stream2 Channel 2, and ADCCONTROL2 = 0x10 commented
 * "use onboard microphone" (left ADC = LINPUT1, right ADC = RINPUT2).
 * Schematic sheet 9 wiring (traced from the PDF drawing, 2026-11-19): capsule M1 MIC_P -> LINPUT1 (24),
 * MIC_N -> RINPUT1 (23); headset VMIC_P -> LINPUT2 (22) AND RINPUT2 (21). So with 0x10 the onboard mic is
 * the LEFT slot and the right slot is the (normally unplugged) headset input. HW-01..HW-03 read the right
 * slot only -> flat input (finding F4). Register values are re-derived from the ES8388 datasheet; code is new.
 *
 * Project 2 uses only a level meter: samples are reduced to RMS/peak and then overwritten.
 * Nothing is recorded, stored or transmitted. LEFT slot = onboard microphone (LINPUT1).
 *
 * Buffers: one circular DMA buffer of 2 x 256 stereo frames (2 KB) in SRAM
 * (never CCM: DMA cannot reach CCM). Each half (16 ms) is announced to the
 * consumer task by a direct-to-task notification from the DMA ISR.
 */
#ifndef BM_AUDIO_IN_H
#define BM_AUDIO_IN_H

#include <stdbool.h>
#include <stdint.h>
#include "FreeRTOS.h"
#include "task.h"
#include "bm_ported.h"

#define AUDIO_FS_HZ        16000u
#define AUDIO_HALF_FRAMES  256u                 /* 16 ms at 16 kHz */

typedef struct {
    bool codec_ok;          /* every register write was read back correctly */
    bool i2s_ok;
    uint8_t first_bad_reg;  /* 0xFF if none */
} audio_info_t;

typedef struct {
    volatile uint32_t halves;      /* DMA half-buffer events */
    /* F4 diagnostics, consumer task only: raw left / right slot samples of the halves taken since the last latch */
    bm_pcm_acc_t acc_l, acc_r;
    /* latched by audio_in_latch_slot_levels(): raw I2S slots */
    bm_pcm_stats_t win_l, win_r;
    volatile uint32_t overruns;    /* a half completed while the previous one was not yet consumed */
    volatile uint32_t dma_errors;
} audio_stats_t;

extern audio_stats_t g_audio_stats;

/* Configure codec + I2S + DMA and start capture; `consumer` is notified per half. */
bool audio_in_start(TaskHandle_t consumer, audio_info_t *info);
void audio_in_stop(void);
/* Called by the consumer after a notification: copies the newest half's LEFT slot (onboard mic) into mono[256] unchanged and adds both raw slots to the diagnostics; false if no fresh half. */
bool audio_in_take(int16_t mono[AUDIO_HALF_FRAMES]);
/* Latch the slot statistics since the previous call into g_audio_stats.win_l / win_r and reset them
 * (consumer task only). */
void audio_in_latch_slot_levels(void);
/* Read-only codec presence check (I2C ACK + register 0x00 read). */
bool audio_codec_probe(uint8_t *reg00);

#endif
