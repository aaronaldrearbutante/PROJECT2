/*
 * wm_beacon.h - broker discovery: the laptop announces where its MQTT broker listens.
 *
 * The laptop (backend/wm/beacon.py) broadcasts one UDP datagram every 2 s on its LAN:
 *     WMB1 ip=<broker-LAN-address> port=1883 t=1796134269 mac=<32 lowercase hex>
 * mac = the first 16 bytes of HMAC-SHA256(key, everything before " mac="), with the 32-byte key that
 * `workbench.ps1 provision` stores privately on the laptop and in include/wm_secrets.h.
 * t = the laptop's Unix time. Within one boot the board accepts only announcements that are not
 * older than the newest one it has accepted, so a recorded older announcement cannot move it back.
 * Portable C (no lwIP): the firmware's network task and the host tests use the same file.
 */
#ifndef WM_BEACON_H
#define WM_BEACON_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define WM_BEACON_PORT     41883u
#define WM_BEACON_MAX_LEN  96u
#define WM_BEACON_KEY_LEN  32u
#define WM_BEACON_MAC_LEN  16u

typedef struct {
    uint8_t ip[4];
    uint16_t port;
    uint32_t t;
} wm_beacon_t;

typedef enum { WM_BC_OK = 0, WM_BC_FORMAT, WM_BC_ADDRESS, WM_BC_MAC } wm_bc_result_t;

/* Checks the format, the address range (private IPv4, port 1-65535) and the MAC. */
wm_bc_result_t wm_beacon_parse(const char *msg, size_t len, const uint8_t *key, size_t key_len, wm_beacon_t *out);
/* Builds an announcement (the host tests and the Python cross-check use it). Returns its length or -1. */
int wm_beacon_format(char *out, size_t cap, const wm_beacon_t *b, const uint8_t *key, size_t key_len);
/* 64 hex digits -> 32 bytes. False for any other text. */
bool wm_beacon_key_from_hex(const char *hex, uint8_t out[WM_BEACON_KEY_LEN]);

typedef enum { WM_SEL_IGNORED = 0, WM_SEL_SAME, WM_SEL_CHANGED } wm_sel_result_t;
typedef struct {
    bool have;
    wm_beacon_t cur;
    uint32_t accepted, rejected, stale;
} wm_broker_sel_t;

/* Offer a verified announcement: older than the current one -> IGNORED (counted as stale);
 * same time but another address -> IGNORED; newer or equal with the same address -> SAME;
 * newer with another address (or the first one) -> CHANGED. */
wm_sel_result_t wm_broker_offer(wm_broker_sel_t *s, const wm_beacon_t *b);
/* "a.b.c.d" into out (at least 16 bytes). */
void wm_beacon_ip_text(const uint8_t ip[4], char out[16]);

#endif
