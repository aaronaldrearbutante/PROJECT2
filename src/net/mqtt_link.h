/*
 * mqtt_link.h - MQTT 3.1.1 connection manager on top of lwIP's MQTT client (raw API).
 *
 * Owns: connect with timeout, subscribe, back-off, re-connect + re-subscribe, retained
 * last-will, per-connection session token, size-checked publishing.
 * Single owner: every function is called from the network task only (the firmware) or the
 * main loop (tests/host/host_device.c, which runs this same file against a real broker).
 */
#ifndef WM_MQTT_LINK_H
#define WM_MQTT_LINK_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "wm_core.h"

typedef enum { ML_TELEMETRY = 0, ML_STATUS, ML_ACK, ML__CHANNELS } ml_channel_t;
typedef enum { ML_IDLE = 0, ML_CONNECTING, ML_SUBSCRIBING, ML_READY } ml_state_t;

typedef struct {
    const char *host;                /* IPv4 literal, or "auto": wait for ml_set_broker() */
    uint16_t port;
    const char *user, *pass;
    const char *topic_root;          /* e.g. "bca182/wbmon" -> <root>/<device_id>/telemetry ... */
    wm_ident_t id;                   /* session is managed here */
    /* One received command message. payload is valid only during the call. */
    void (*on_command)(const char *payload, size_t len, bool oversize, const char *session);
    void (*on_ready)(void);          /* subscribed: publish the online status now */
    void (*on_log)(const char *what, int code);
} ml_cfg_t;

typedef struct {
    uint32_t connects_ok, failures, disconnects, consecutive_failures;
    uint32_t published, pub_acked, pub_failed, pub_refused, foreign_topic;
    int last_reason;                 /* mqtt_connection_status_t of the last close */
} ml_stats_t;
extern ml_stats_t g_ml_stats;

bool ml_init(const ml_cfg_t *cfg);   /* false: address or topics invalid */
/* Run the state machine. net_up = an IPv4 address is bound. Never blocks. */
void ml_poll(uint32_t now_ms, bool net_up);
/* Use another broker address (from a verified announcement). A different address ends the current
 * connection and connects again at once; the same address changes nothing. False: invalid. */
bool ml_set_broker(const char *ip, uint16_t port, uint32_t now_ms);
bool ml_has_broker(void);            /* false while "auto" has not received an address */
ml_state_t ml_state(void);
const char *ml_session(void);        /* token of the current connection, "" when not connected */
/* QoS 1. False if not ready, too large, or the output buffer has no room (caller may retry). */
bool ml_publish(ml_channel_t ch, const char *payload, size_t len, bool retain);

#endif
