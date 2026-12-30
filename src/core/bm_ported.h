/*
 * bm_ported.h - small host-tested helpers taken from BCA182 Project 1 (src/core/bm_core.h and
 * logic_ext.c) with unchanged behaviour: key debouncer, Wi-Fi rejoin policy, PCM level statistics.
 */
#ifndef BM_PORTED_H
#define BM_PORTED_H

#include <stdbool.h>
#include <stdint.h>

/* Both-edge debouncer: a press counts only after the key was released for min_release_us. */
typedef struct {
    bool pressed, released_seen;
    uint32_t t_release_us;
} bm_key_db_t;
bool bm_key_edge(bm_key_db_t *d, bool low, uint32_t t_us, uint32_t min_release_us);

/* What to do when the Wi-Fi link is down (Project 1 finding F6). */
typedef enum { BM_RJ_JOIN = 0, BM_RJ_LINK_UP, BM_RJ_RESET_MODULE } bm_rejoin_action_t;
bm_rejoin_action_t bm_rejoin_action(bool connect_seen, uint8_t failed_joins, uint8_t reset_after);

/* PCM level statistics. */
typedef struct {
    int64_t sum;
    uint64_t sum2;
    uint32_t n, clip;
    int16_t min, max;
} bm_pcm_acc_t;
typedef struct {
    uint32_t n, clip;
    float dc, ac_rms;
    int16_t min, max;
    bool stuck;
} bm_pcm_stats_t;
void bm_pcm_acc_reset(bm_pcm_acc_t *a);
void bm_pcm_acc_add(bm_pcm_acc_t *a, const int16_t *x, uint32_t n, uint32_t stride);
void bm_pcm_acc_finish(const bm_pcm_acc_t *a, bm_pcm_stats_t *out);
void bm_pcm_take_left(const int16_t *stereo, uint32_t frames, int16_t *mono);

#endif
