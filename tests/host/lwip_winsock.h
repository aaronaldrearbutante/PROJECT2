/* lwip_winsock.h - host transport for the lwIP MQTT client (test code only). */
#ifndef LWIP_WINSOCK_H
#define LWIP_WINSOCK_H
int host_net_init(void);
void host_net_run(unsigned wait_ms);   /* timers, socket, callbacks */
void host_net_block(int blocked);      /* 1 = stop moving data without closing (a dead link) */
#endif
