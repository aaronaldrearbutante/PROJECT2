/*
 * lwip_winsock.c - replaces lwIP's TCP and timer layers with one Winsock connection so that the
 * unmodified lwIP MQTT client (lib/lwip/src/apps/mqtt/mqtt.c) runs on the PC. Test code only.
 * Supports exactly one TCP connection, which is all the MQTT client uses.
 */
#include <winsock2.h>
#include <windows.h>
#include "lwip_winsock.h"
#include "lwip/pbuf.h"
#include "lwip/priv/tcp_priv.h"
#include "lwip/tcp.h"
#include "lwip/timeouts.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---- lwIP hooks ------------------------------------------------------------------ */
u32_t sys_now(void) { return GetTickCount(); }
uint32_t bm_net_rand(void) { return (uint32_t)rand(); }
void bm_lwip_assert(const char *msg, int line, const char *file)
{
    printf("LWIP ASSERT %s:%d %s\n", file, line, msg);
    fflush(stdout);
    exit(90);
}
struct tcp_pcb *tcp_active_pcbs;                  /* referenced by pbuf.c, not used here */
void tcp_free_ooseq(struct tcp_pcb *pcb) { (void)pcb; }

/* ---- timers ------------------------------------------------------------------------ */
#define NT 8
static struct { sys_timeout_handler h; void *arg; u32_t due; } s_t[NT];

void sys_timeout(u32_t ms, sys_timeout_handler h, void *arg)
{
    for (int i = 0; i < NT; i++) {
        if (!s_t[i].h) {
            s_t[i].h = h;
            s_t[i].arg = arg;
            s_t[i].due = sys_now() + ms;
            return;
        }
    }
    bm_lwip_assert("no timer slot", __LINE__, __FILE__);
}

void sys_untimeout(sys_timeout_handler h, void *arg)
{
    for (int i = 0; i < NT; i++)
        if (s_t[i].h == h && s_t[i].arg == arg) s_t[i].h = NULL;
}

static void run_timers(void)
{
    for (int i = 0; i < NT; i++) {
        if (s_t[i].h && (int32_t)(sys_now() - s_t[i].due) >= 0) {
            sys_timeout_handler h = s_t[i].h;
            s_t[i].h = NULL;
            h(s_t[i].arg);
        }
    }
}

/* ---- TCP ------------------------------------------------------------------------------ */
static struct tcp_pcb s_pcb;
static SOCKET s_sock = INVALID_SOCKET;
static int s_used, s_connecting;
static unsigned s_gen;                            /* changes whenever the connection is released */
static char s_out[TCP_SND_BUF];
static size_t s_out_len;
static u32_t s_poll_ms;
static int s_blocked;

void host_net_block(int blocked) { s_blocked = blocked; }

static void release(int reset)
{
    if (s_sock != INVALID_SOCKET) {
        if (reset) {
            struct linger l = {1, 0};
            setsockopt(s_sock, SOL_SOCKET, SO_LINGER, (const char *)&l, sizeof l);
        }
        closesocket(s_sock);
    }
    s_sock = INVALID_SOCKET;
    s_used = s_connecting = 0;
    s_out_len = 0;
    s_gen++;
}

static void fail(err_t e)                         /* like lwIP: the PCB is gone before errf is called */
{
    tcp_err_fn f = s_pcb.errf;
    void *arg = s_pcb.callback_arg;
    release(1);
    if (f) f(arg, e);
}

struct tcp_pcb *tcp_new_ip_type(u8_t type)
{
    (void)type;
    if (s_used) return NULL;
    memset(&s_pcb, 0, sizeof s_pcb);
    s_pcb.snd_buf = TCP_SND_BUF;
    s_used = 1;
    return &s_pcb;
}
void tcp_arg(struct tcp_pcb *p, void *arg) { p->callback_arg = arg; }
void tcp_recv(struct tcp_pcb *p, tcp_recv_fn f) { p->recv = f; }
void tcp_sent(struct tcp_pcb *p, tcp_sent_fn f) { p->sent = f; }
void tcp_err(struct tcp_pcb *p, tcp_err_fn f) { p->errf = f; }
void tcp_poll(struct tcp_pcb *p, tcp_poll_fn f, u8_t interval) { p->poll = f; p->pollinterval = interval; }
void tcp_recved(struct tcp_pcb *p, u16_t len) { (void)p; (void)len; }
err_t tcp_bind(struct tcp_pcb *p, const ip_addr_t *ip, u16_t port) { (void)p; (void)ip; (void)port; return ERR_OK; }

err_t tcp_connect(struct tcp_pcb *p, const ip_addr_t *ip, u16_t port, tcp_connected_fn cb)
{
    u_long nb = 1;
    BOOL one = TRUE;
    struct sockaddr_in a;
    memset(&a, 0, sizeof a);
    a.sin_family = AF_INET;
    a.sin_port = htons(port);
    a.sin_addr.s_addr = ip4_addr_get_u32(ip_2_ip4(ip));
    s_sock = socket(AF_INET, SOCK_STREAM, 0);
    if (s_sock == INVALID_SOCKET) return ERR_MEM;
    ioctlsocket(s_sock, FIONBIO, &nb);
    setsockopt(s_sock, IPPROTO_TCP, TCP_NODELAY, (const char *)&one, sizeof one);
    if (connect(s_sock, (struct sockaddr *)&a, sizeof a) != 0 && WSAGetLastError() != WSAEWOULDBLOCK) return ERR_RTE;
    p->connected = cb;
    s_connecting = 1;
    return ERR_OK;
}

err_t tcp_write(struct tcp_pcb *p, const void *data, u16_t len, u8_t flags)
{
    (void)flags;
    if (len > p->snd_buf) return ERR_MEM;
    memcpy(s_out + s_out_len, data, len);
    s_out_len += len;
    p->snd_buf = (tcpwnd_size_t)(p->snd_buf - len);
    return ERR_OK;
}
err_t tcp_output(struct tcp_pcb *p) { (void)p; return ERR_OK; }   /* sent by host_net_run() */

err_t tcp_close(struct tcp_pcb *p)
{
    (void)p;
    release(0);
    return ERR_OK;
}
void tcp_abort(struct tcp_pcb *p) { (void)p; fail(ERR_ABRT); }

static void flush_out(void)
{
    if (!s_out_len) return;
    int n = send(s_sock, s_out, (int)s_out_len, 0);
    if (n > 0) {
        unsigned g = s_gen;
        memmove(s_out, s_out + n, s_out_len - (size_t)n);
        s_out_len -= (size_t)n;
        s_pcb.snd_buf = (tcpwnd_size_t)(s_pcb.snd_buf + n);
        if (s_pcb.sent && g == s_gen) (void)s_pcb.sent(s_pcb.callback_arg, &s_pcb, (u16_t)n);
    } else if (n < 0 && WSAGetLastError() != WSAEWOULDBLOCK) {
        fail(ERR_RST);
    }
}

static void read_in(void)
{
    char buf[TCP_MSS];
    int n = recv(s_sock, buf, sizeof buf, 0);
    if (n > 0) {
        struct pbuf *p = pbuf_alloc(PBUF_RAW, (u16_t)n, PBUF_POOL);
        if (!p) bm_lwip_assert("pbuf", __LINE__, __FILE__);
        pbuf_take(p, buf, (u16_t)n);
        if (s_pcb.recv) (void)s_pcb.recv(s_pcb.callback_arg, &s_pcb, p, ERR_OK);
        else pbuf_free(p);
    } else if (n == 0) {
        if (s_pcb.recv) (void)s_pcb.recv(s_pcb.callback_arg, &s_pcb, NULL, ERR_OK);
    } else if (WSAGetLastError() != WSAEWOULDBLOCK) {
        fail(ERR_RST);
    }
}

void host_net_run(unsigned wait_ms)
{
    run_timers();
    if (s_sock == INVALID_SOCKET || s_blocked) {
        Sleep(wait_ms);
        return;
    }
    fd_set rd, wr, ex;
    struct timeval tv = {0, (long)wait_ms * 1000L};
    FD_ZERO(&rd); FD_ZERO(&wr); FD_ZERO(&ex);
    FD_SET(s_sock, &ex);
    if (s_connecting) FD_SET(s_sock, &wr);
    else FD_SET(s_sock, &rd);
    unsigned g = s_gen;
    if (select(0, &rd, &wr, &ex, &tv) > 0) {
        if (FD_ISSET(s_sock, &ex)) {
            fail(ERR_RST);
        } else if (s_connecting && FD_ISSET(s_sock, &wr)) {
            s_connecting = 0;
            (void)s_pcb.connected(s_pcb.callback_arg, &s_pcb, ERR_OK);
        } else if (FD_ISSET(s_sock, &rd)) {
            read_in();
        }
    }
    if (g != s_gen || s_sock == INVALID_SOCKET || s_connecting) return;
    flush_out();
    if (g == s_gen && s_pcb.poll && sys_now() - s_poll_ms >= 1000u) {
        s_poll_ms = sys_now();
        (void)s_pcb.poll(s_pcb.callback_arg, &s_pcb);
    }
}

int host_net_init(void)
{
    WSADATA w;
    if (WSAStartup(MAKEWORD(2, 2), &w) != 0) return 0;
    mem_init();
    memp_init();
    return 1;
}
