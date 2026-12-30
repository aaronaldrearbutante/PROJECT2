/*
 * bm_ported.c - helpers copied from BCA182 Project 1 (src/core/logic_ext.c), logic unchanged.
 */
#include "bm_ported.h"
#include <math.h>
#include <string.h>

bool bm_key_edge(bm_key_db_t *d, bool low, uint32_t t_us, uint32_t min_release_us)
{
    if (!low) {                         /* released (or a bounce reading HIGH): restart the release timer */
        d->pressed = false;
        d->released_seen = true;
        d->t_release_us = t_us;
        return false;
    }
    if (d->pressed) return false;       /* still the same press */
    if (d->released_seen && (uint32_t)(t_us - d->t_release_us) < min_release_us) return false;   /* bounce */
    d->pressed = true;
    return true;
}

/* ---- PCM statistics (F4 microphone diagnostics) ------------------------------------- */
void bm_pcm_acc_reset(bm_pcm_acc_t *a)
{
    memset(a, 0, sizeof *a);
    a->min = 32767;
    a->max = -32768;
}

void bm_pcm_acc_add(bm_pcm_acc_t *a, const int16_t *x, uint32_t n, uint32_t stride)
{
    for (uint32_t i = 0; i < n; i++) {
        int32_t v = x[i * stride];
        a->sum += v;
        a->sum2 += (uint64_t)((int64_t)v * v);
        if (v < a->min) a->min = (int16_t)v;
        if (v > a->max) a->max = (int16_t)v;
        if (v == 32767 || v == -32768) a->clip++;
    }
    a->n += n;
}

void bm_pcm_acc_finish(const bm_pcm_acc_t *a, bm_pcm_stats_t *out)
{
    memset(out, 0, sizeof *out);
    out->n = a->n;
    out->clip = a->clip;
    if (!a->n) return;
    /* double: E[x^2] - mean^2 loses all precision in float when a DC offset dominates (once per window) */
    double mean = (double)a->sum / (double)a->n;
    double var = (double)a->sum2 / (double)a->n - mean * mean;
    out->dc = (float)mean;
    out->ac_rms = (float)(var > 0.0 ? sqrt(var) : 0.0);
    out->min = a->min;
    out->max = a->max;
    out->stuck = a->max == a->min;
}

void bm_pcm_take_left(const int16_t *stereo, uint32_t frames, int16_t *mono)
{
    for (uint32_t i = 0; i < frames; i++) mono[i] = stereo[2u * i];
}

/* ---- Wi-Fi rejoin policy (F6) ------------------------------------------------------ */
bm_rejoin_action_t bm_rejoin_action(bool connect_seen, uint8_t failed_joins, uint8_t reset_after)
{
    if (connect_seen) return BM_RJ_LINK_UP;
    if (reset_after && failed_joins >= reset_after) return BM_RJ_RESET_MODULE;
    return BM_RJ_JOIN;
}
