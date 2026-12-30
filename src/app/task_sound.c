/*
 * task_sound.c - non-recording sound level from the onboard microphone.
 *
 * Every 16 ms DMA half-buffer is reduced to running statistics and then overwritten by the DMA.
 * Once per second the AC RMS is published as dBFS. This is a relative, uncalibrated level
 * (not dB SPL). No audio is stored or transmitted, and there is no classification.
 * Does not log: it has the highest application priority.
 */
#include "app.h"
#include "audio_in.h"

#define HALVES_PER_WINDOW 62u            /* 62 x 16 ms = 0.992 s */

static void publish(bool ok, float dbfs)
{
    sound_level_t s = {.dbfs = dbfs, .t_ms = xTaskGetTickCount(), .ok = ok};
    xQueueOverwrite(g_sound_mb, &s);
}

void task_sound(void *arg)
{
    (void)arg;
    audio_info_t info;
    static int16_t mono[AUDIO_HALF_FRAMES];
    bool up = audio_in_start(xTaskGetCurrentTaskHandle(), &info);
    uint32_t halves = 0;
    for (;;) {
        if (!up) {
            publish(false, 0.0f);
            vTaskDelay(pdMS_TO_TICKS(10000));
            continue;                    /* codec failure is reported as a fault, not retried */
        }
        if (ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(500)) == 0) {
            publish(false, 0.0f);        /* DMA stopped */
            halves = 0;
            continue;
        }
        if (audio_in_take(mono) && ++halves >= HALVES_PER_WINDOW) {
            halves = 0;
            audio_in_latch_slot_levels();
            /* a constant value means a dead input, not silence */
            publish(!g_audio_stats.win_l.stuck, wm_rms_to_dbfs(g_audio_stats.win_l.ac_rms));
        }
    }
}
