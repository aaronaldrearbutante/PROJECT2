/*
 * wm_sha256.h - SHA-256 (FIPS 180-4) and HMAC-SHA256 (RFC 2104), written for this project.
 * Portable C: the same file runs on the STM32 and in the host tests (RFC 4231 test vectors).
 */
#ifndef WM_SHA256_H
#define WM_SHA256_H

#include <stddef.h>
#include <stdint.h>

typedef struct {
    uint32_t h[8];
    uint64_t bytes;
    uint8_t buf[64];
    size_t used;
} wm_sha256_t;

void wm_sha256_init(wm_sha256_t *c);
void wm_sha256_update(wm_sha256_t *c, const void *data, size_t len);
void wm_sha256_final(wm_sha256_t *c, uint8_t out[32]);
void wm_hmac_sha256(const uint8_t *key, size_t key_len, const void *msg, size_t msg_len, uint8_t out[32]);

#endif
