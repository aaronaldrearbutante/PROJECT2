/* wm_beacon.c - see wm_beacon.h. */
#include "wm_beacon.h"
#include "mini_printf.h"
#include "wm_sha256.h"
#include <string.h>

static const char HEX[] = "0123456789abcdef";

static bool take(const char **p, const char *end, const char *lit)
{
    size_t n = strlen(lit);
    if ((size_t)(end - *p) < n || memcmp(*p, lit, n) != 0) return false;
    *p += n;
    return true;
}

/* 1..max_digits decimal digits, no leading zero unless the number is 0, value <= max. */
static bool number(const char **p, const char *end, unsigned max_digits, uint32_t max, uint32_t *out)
{
    const char *s = *p;
    uint64_t v = 0;
    while (*p < end && **p >= '0' && **p <= '9' && (unsigned)(*p - s) < max_digits + 1u) {
        v = v * 10u + (uint64_t)(**p - '0');
        (*p)++;
    }
    size_t n = (size_t)(*p - s);
    if (n == 0 || n > max_digits || (n > 1 && s[0] == '0') || v > max) return false;
    *out = (uint32_t)v;
    return true;
}

static int hexval(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    return -1;
}

static bool private_ipv4(const uint8_t ip[4])
{
    return ip[0] == 10 || (ip[0] == 172 && (ip[1] & 0xF0u) == 16) || (ip[0] == 192 && ip[1] == 168);
}

static void mac_of(const char *msg, size_t len, const uint8_t *key, size_t key_len, uint8_t mac[32])
{
    wm_hmac_sha256(key, key_len, msg, len, mac);
}

wm_bc_result_t wm_beacon_parse(const char *msg, size_t len, const uint8_t *key, size_t key_len, wm_beacon_t *out)
{
    if (!msg || !key || !key_len || len > WM_BEACON_MAX_LEN) return WM_BC_FORMAT;
    const char *p = msg, *end = msg + len;
    wm_beacon_t b = {0};
    uint32_t v;
    if (!take(&p, end, "WMB1 ip=")) return WM_BC_FORMAT;
    for (int i = 0; i < 4; i++) {
        if (!number(&p, end, 3, 255, &v)) return WM_BC_FORMAT;
        b.ip[i] = (uint8_t)v;
        if (i < 3 && !take(&p, end, ".")) return WM_BC_FORMAT;
    }
    if (!take(&p, end, " port=") || !number(&p, end, 5, 65535, &v)) return WM_BC_FORMAT;
    b.port = (uint16_t)v;
    if (!take(&p, end, " t=") || !number(&p, end, 10, 0xFFFFFFFFu, &b.t)) return WM_BC_FORMAT;
    const char *signed_end = p;
    if (!take(&p, end, " mac=") || (size_t)(end - p) != 2u * WM_BEACON_MAC_LEN) return WM_BC_FORMAT;
    uint8_t got[WM_BEACON_MAC_LEN], want[32];
    for (unsigned i = 0; i < WM_BEACON_MAC_LEN; i++) {
        int h = hexval(p[2 * i]), l = hexval(p[2 * i + 1]);
        if (h < 0 || l < 0) return WM_BC_FORMAT;
        got[i] = (uint8_t)(h << 4 | l);
    }
    if (b.port == 0 || !private_ipv4(b.ip)) return WM_BC_ADDRESS;
    mac_of(msg, (size_t)(signed_end - msg), key, key_len, want);
    uint8_t diff = 0;                                        /* constant time */
    for (unsigned i = 0; i < WM_BEACON_MAC_LEN; i++) diff |= (uint8_t)(got[i] ^ want[i]);
    if (diff) return WM_BC_MAC;
    if (out) *out = b;
    return WM_BC_OK;
}

void wm_beacon_ip_text(const uint8_t ip[4], char out[16])
{
    sig_snprintf(out, 16, "%u.%u.%u.%u", ip[0], ip[1], ip[2], ip[3]);
}

int wm_beacon_format(char *out, size_t cap, const wm_beacon_t *b, const uint8_t *key, size_t key_len)
{
    char ip[16];
    uint8_t mac[32];
    wm_beacon_ip_text(b->ip, ip);
    int n = sig_snprintf(out, cap, "WMB1 ip=%s port=%u t=%lu", ip, (unsigned)b->port, (unsigned long)b->t);
    if (n <= 0 || (size_t)n + 5u + 2u * WM_BEACON_MAC_LEN >= cap) return -1;
    mac_of(out, (size_t)n, key, key_len, mac);
    memcpy(out + n, " mac=", 5);
    n += 5;
    for (unsigned i = 0; i < WM_BEACON_MAC_LEN; i++) {
        out[n++] = HEX[mac[i] >> 4];
        out[n++] = HEX[mac[i] & 15u];
    }
    out[n] = '\0';
    return n;
}

bool wm_beacon_key_from_hex(const char *hex, uint8_t out[WM_BEACON_KEY_LEN])
{
    if (!hex || strlen(hex) != 2u * WM_BEACON_KEY_LEN) return false;
    for (unsigned i = 0; i < WM_BEACON_KEY_LEN; i++) {
        int h = hexval(hex[2 * i]), l = hexval(hex[2 * i + 1]);
        if (h < 0 || l < 0) return false;
        out[i] = (uint8_t)(h << 4 | l);
    }
    return true;
}

wm_sel_result_t wm_broker_offer(wm_broker_sel_t *s, const wm_beacon_t *b)
{
    bool same = s->have && memcmp(s->cur.ip, b->ip, 4) == 0 && s->cur.port == b->port;
    if (s->have && (b->t < s->cur.t || (b->t == s->cur.t && !same))) {
        s->stale++;
        return WM_SEL_IGNORED;
    }
    s->accepted++;
    s->have = true;
    s->cur = *b;
    return same ? WM_SEL_SAME : WM_SEL_CHANGED;
}
