/* Host tests of SHA-256/HMAC (published vectors) and the broker announcement (wm_beacon.c).
 * With a directory argument, writes beacon_vector.txt for the Python cross-check
 * (tests/python/test_beacon.py builds the same announcement with backend/wm/beacon.py). */
#include "check.h"
#include "wm_beacon.h"
#include "wm_sha256.h"
#include <stdlib.h>

static void hex(const uint8_t *b, size_t n, char *out)
{
    for (size_t i = 0; i < n; i++) sprintf(out + 2 * i, "%02x", b[i]);
}

static void sha_is(const char *msg, const char *want)
{
    wm_sha256_t c;
    uint8_t d[32];
    char h[65];
    wm_sha256_init(&c);
    wm_sha256_update(&c, msg, strlen(msg));
    wm_sha256_final(&c, d);
    hex(d, 32, h);
    CHECK(strcmp(h, want) == 0);
}

static void t_sha256_vectors(void)
{
    sha_is("", "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
    sha_is("abc", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    sha_is("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq",
           "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1");
    /* the same data split across update calls of every size */
    const char *m = "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq";
    for (size_t step = 1; step < 60; step++) {
        wm_sha256_t c;
        uint8_t d[32];
        char h[65];
        wm_sha256_init(&c);
        for (size_t i = 0; i < strlen(m); i += step) {
            size_t n = strlen(m) - i < step ? strlen(m) - i : step;
            wm_sha256_update(&c, m + i, n);
        }
        wm_sha256_final(&c, d);
        hex(d, 32, h);
        CHECK(strcmp(h, "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1") == 0);
    }
}

static void hmac_is(const uint8_t *k, size_t kn, const char *msg, const char *want)
{
    uint8_t d[32];
    char h[65];
    wm_hmac_sha256(k, kn, msg, strlen(msg), d);
    hex(d, 32, h);
    CHECK(strcmp(h, want) == 0);
}

static void t_hmac_rfc4231(void)
{
    uint8_t k1[20], k6[131];
    memset(k1, 0x0b, sizeof k1);
    memset(k6, 0xaa, sizeof k6);
    hmac_is(k1, sizeof k1, "Hi There", "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7");
    hmac_is((const uint8_t *)"Jefe", 4, "what do ya want for nothing?",
            "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843");
    hmac_is(k6, sizeof k6, "Test Using Larger Than Block-Size Key - Hash Key First",
            "60e431591ee0b67f0d8a26aacbf5b77f8e0bc6213728c5140546040f0ee37f54");
}

static uint8_t KEY[32];
static const wm_beacon_t B = {{192, 168, 77, 23}, 1883, 1796134269u};

static void t_roundtrip(void)
{
    char m[WM_BEACON_MAX_LEN + 1];
    wm_beacon_t got;
    int n = wm_beacon_format(m, sizeof m, &B, KEY, sizeof KEY);
    CHECK(n > 0 && (size_t)n <= WM_BEACON_MAX_LEN);
    const char *head = "WMB1 ip=192.168.77.23 port=1883 t=1796134269 mac=";
    CHECK(strncmp(m, head, strlen(head)) == 0 && strlen(m) == strlen(head) + 32);
    CHECK(wm_beacon_parse(m, (size_t)n, KEY, sizeof KEY, &got) == WM_BC_OK);
    CHECK(memcmp(got.ip, B.ip, 4) == 0 && got.port == 1883 && got.t == B.t);
    /* the longest possible announcement still fits */
    wm_beacon_t big = {{192, 168, 255, 255}, 65535, 4294967295u};
    CHECK(wm_beacon_format(m, sizeof m, &big, KEY, sizeof KEY) > 0);
    CHECK(wm_beacon_parse(m, strlen(m), KEY, sizeof KEY, &got) == WM_BC_OK && got.t == 4294967295u);
    char small[40];
    CHECK(wm_beacon_format(small, sizeof small, &B, KEY, sizeof KEY) == -1);
}

static void t_tamper_and_key(void)
{
    char m[WM_BEACON_MAX_LEN + 1], x[WM_BEACON_MAX_LEN + 1];
    int n = wm_beacon_format(m, sizeof m, &B, KEY, sizeof KEY);
    uint8_t other[32];
    memcpy(other, KEY, 32);
    other[31] ^= 1u;
    CHECK(wm_beacon_parse(m, (size_t)n, other, sizeof other, NULL) == WM_BC_MAC);
    /* change each digit of the signed part to another digit: the MAC must fail */
    for (int i = 8; i < n - 37; i++) {
        if (m[i] < '0' || m[i] > '9') continue;
        memcpy(x, m, (size_t)n + 1);
        x[i] = m[i] == '1' ? '2' : '1';
        wm_bc_result_t r = wm_beacon_parse(x, (size_t)n, KEY, sizeof KEY, NULL);
        CHECK(r != WM_BC_OK);
    }
    /* change one MAC digit */
    memcpy(x, m, (size_t)n + 1);
    x[n - 1] = m[n - 1] == '0' ? '1' : '0';
    CHECK(wm_beacon_parse(x, (size_t)n, KEY, sizeof KEY, NULL) == WM_BC_MAC);
}

static void t_format_errors(void)
{
    const char *bad[] = {
        "", "WMB1", "WMB2 ip=192.168.77.3 port=1883 t=1 mac=00000000000000000000000000000000",
        "WMB1 ip=192.168.77.03 port=1883 t=1 mac=00000000000000000000000000000000",
        "WMB1 ip=192.168.77.256 port=1883 t=1 mac=00000000000000000000000000000000",
        "WMB1 ip=192.168.0 port=1883 t=1 mac=00000000000000000000000000000000",
        "WMB1 ip=192.168.77.3  port=1883 t=1 mac=00000000000000000000000000000000",
        "WMB1 ip=192.168.77.3 port=65536 t=1 mac=00000000000000000000000000000000",
        "WMB1 ip=192.168.77.3 port=1883 t=4294967296 mac=00000000000000000000000000000000",
        "WMB1 ip=192.168.77.3 port=1883 t=1 mac=0000000000000000000000000000000",
        "WMB1 ip=192.168.77.3 port=1883 t=1 mac=000000000000000000000000000000000",
        "WMB1 ip=192.168.77.3 port=1883 t=1 mac=0000000000000000000000000000000A",
        "WMB1 ip=192.168.77.3 port=1883 t=1 mac=00000000000000000000000000000000\n",
        "wmb1 ip=192.168.77.3 port=1883 t=1 mac=00000000000000000000000000000000",
    };
    for (size_t i = 0; i < sizeof bad / sizeof bad[0]; i++)
        CHECK(wm_beacon_parse(bad[i], strlen(bad[i]), KEY, sizeof KEY, NULL) == WM_BC_FORMAT);
    CHECK(wm_beacon_parse(NULL, 0, KEY, sizeof KEY, NULL) == WM_BC_FORMAT);
    char longer[WM_BEACON_MAX_LEN + 2];
    memset(longer, 'W', sizeof longer);
    CHECK(wm_beacon_parse(longer, sizeof longer, KEY, sizeof KEY, NULL) == WM_BC_FORMAT);
    /* well formed but not a private LAN address, or port 0: refused before the MAC is checked */
    const wm_beacon_t pub = {{8, 8, 8, 8}, 1883, 5}, zero = {{192, 168, 77, 3}, 0, 5},
                      p172 = {{172, 32, 0, 1}, 1883, 5}, ok172 = {{172, 31, 0, 1}, 1883, 5}, ten = {{10, 1, 2, 3}, 1883, 5};
    char m[WM_BEACON_MAX_LEN + 1];
    CHECK(wm_beacon_format(m, sizeof m, &pub, KEY, 32) > 0 && wm_beacon_parse(m, strlen(m), KEY, 32, NULL) == WM_BC_ADDRESS);
    CHECK(wm_beacon_format(m, sizeof m, &zero, KEY, 32) > 0 && wm_beacon_parse(m, strlen(m), KEY, 32, NULL) == WM_BC_ADDRESS);
    CHECK(wm_beacon_format(m, sizeof m, &p172, KEY, 32) > 0 && wm_beacon_parse(m, strlen(m), KEY, 32, NULL) == WM_BC_ADDRESS);
    CHECK(wm_beacon_format(m, sizeof m, &ok172, KEY, 32) > 0 && wm_beacon_parse(m, strlen(m), KEY, 32, NULL) == WM_BC_OK);
    CHECK(wm_beacon_format(m, sizeof m, &ten, KEY, 32) > 0 && wm_beacon_parse(m, strlen(m), KEY, 32, NULL) == WM_BC_OK);
}

static void t_fuzz(void)
{
    char m[WM_BEACON_MAX_LEN + 1], x[WM_BEACON_MAX_LEN + 1];
    int n = wm_beacon_format(m, sizeof m, &B, KEY, sizeof KEY), accepted = 0;
    srand(7);
    for (int i = 0; i < 20000; i++) {
        memcpy(x, m, (size_t)n + 1);
        int pos = rand() % n;
        x[pos] = (char)(rand() % 256);
        size_t len = (size_t)(rand() % 8 == 0 ? rand() % (n + 1) : n);
        if (wm_beacon_parse(x, len, KEY, sizeof KEY, NULL) == WM_BC_OK) {
            accepted++;
            CHECK(len == (size_t)n && x[pos] == m[pos]);       /* only the unchanged message is accepted */
        }
    }
    CHECK(accepted > 0);
}

static void t_selection(void)
{
    wm_broker_sel_t s = {0};
    wm_beacon_t a = B, b = B;
    CHECK(wm_broker_offer(&s, &a) == WM_SEL_CHANGED);
    CHECK(wm_broker_offer(&s, &a) == WM_SEL_SAME);              /* repeated announcement */
    a.t += 2;
    CHECK(wm_broker_offer(&s, &a) == WM_SEL_SAME);
    b.ip[3] = 42;                                               /* a recorded OLDER announcement */
    CHECK(wm_broker_offer(&s, &b) == WM_SEL_IGNORED && s.stale == 1);
    b.t = a.t;                                                  /* same time, other address */
    CHECK(wm_broker_offer(&s, &b) == WM_SEL_IGNORED && s.stale == 2);
    b.t = a.t + 1;                                              /* the laptop's address really changed */
    CHECK(wm_broker_offer(&s, &b) == WM_SEL_CHANGED && s.cur.ip[3] == 42);
    b.port = 1884;
    b.t++;
    CHECK(wm_broker_offer(&s, &b) == WM_SEL_CHANGED);
    CHECK(s.accepted == 5);
    char ip[16];
    wm_beacon_ip_text(s.cur.ip, ip);
    CHECK(strcmp(ip, "192.168.77.42") == 0);
}

static void t_key_hex(void)
{
    uint8_t k[32];
    CHECK(wm_beacon_key_from_hex("000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f", k));
    CHECK(k[0] == 0 && k[31] == 0x1f);
    CHECK(!wm_beacon_key_from_hex("000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1", k));
    CHECK(!wm_beacon_key_from_hex("000102030405060708090A0b0c0d0e0f101112131415161718191a1b1c1d1e1f", k));
    CHECK(!wm_beacon_key_from_hex(NULL, k));
}

int main(int argc, char **argv)
{
    for (int i = 0; i < 32; i++) KEY[i] = (uint8_t)i;
    RUN(t_sha256_vectors);
    RUN(t_hmac_rfc4231);
    RUN(t_roundtrip);
    RUN(t_tamper_and_key);
    RUN(t_format_errors);
    RUN(t_fuzz);
    RUN(t_selection);
    RUN(t_key_hex);
    if (argc > 1) {
        char path[512], m[WM_BEACON_MAX_LEN + 1];
        snprintf(path, sizeof path, "%s/beacon_vector.txt", argv[1]);
        FILE *f = fopen(path, "w");
        CHECK(f != NULL);
        if (f) {
            wm_beacon_format(m, sizeof m, &B, KEY, sizeof KEY);
            fprintf(f, "%s\n", m);
            fclose(f);
        }
    }
    return SUMMARY();
}
