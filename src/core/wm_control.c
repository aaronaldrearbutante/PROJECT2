/*
 * wm_control.c - strict command parser, output state machine and reconnect policy. Portable C11.
 *
 * Priority rule: LAST VALID ACTION WINS. Button presses and commands enter one FIFO queue
 * and one task applies them, so the order of arrival alone decides. A rejected or duplicate
 * command never changes the output.
 *
 * Stale-command protection (lwIP's MQTT client does not expose the retain flag and the board
 * has no trusted wall clock), all must hold:
 *   - session: must equal the token of the MQTT connection the message arrived on, so anything
 *     retained or prepared before a reconnect/reboot is rejected;
 *   - expires_uptime_ms: device-uptime deadline, at most 30 s ahead, so a message delayed
 *     inside one connection is rejected;
 *   - queue age at most 2 s;
 *   - cmd_id not among the last 16 applied ids (QoS 1 redelivery, client retry).
 */
#include "wm_core.h"
#include <string.h>

static const char *const REASONS[WM_REJ__COUNT] = {
    "none", "too_large", "bad_json", "unknown_field", "missing_field", "bad_version", "bad_cmd_id",
    "unsupported_action", "stale_session", "expired", "bad_expiry", "stale_queue", "duplicate",
    "output_fault", "busy",
};
const char *wm_reject_name(wm_reject_t r) { return (unsigned)r < WM_REJ__COUNT ? REASONS[r] : "none"; }
const char *wm_action_name(wm_action_t a) { return a == WM_ACT_ON ? "ON" : a == WM_ACT_OFF ? "OFF" : NULL; }
const char *wm_source_name(wm_source_t s)
{
    return s == WM_SRC_LOCAL ? "local" : s == WM_SRC_REMOTE ? "remote" : "boot";
}

/* ---- parser -------------------------------------------------------------------- */
typedef struct { const char *p, *end; } cur_t;

static void ws(cur_t *c)
{
    while (c->p < c->end && (*c->p == ' ' || *c->p == '\t' || *c->p == '\r' || *c->p == '\n')) c->p++;
}

static bool lit(cur_t *c, char ch)
{
    ws(c);
    if (c->p >= c->end || *c->p != ch) return false;
    c->p++;
    return true;
}

/* Printable ASCII string without escapes. Returns false on a syntax error. A string that is
 * longer than cap - 1 is consumed and reported through *too_long. */
static bool str(cur_t *c, char *out, size_t cap, bool *too_long)
{
    if (!lit(c, '"')) return false;
    size_t n = 0;
    *too_long = false;
    while (c->p < c->end && *c->p != '"') {
        unsigned char ch = (unsigned char)*c->p++;
        if (ch < 0x20u || ch > 0x7Eu || ch == '\\') return false;
        if (n + 1u < cap) out[n++] = (char)ch;
        else *too_long = true;
    }
    if (c->p >= c->end) return false;
    c->p++;
    out[n] = '\0';
    return true;
}

static bool uint_val(cur_t *c, uint32_t *out)
{
    ws(c);
    const char *s = c->p;
    uint64_t v = 0;
    while (c->p < c->end && *c->p >= '0' && *c->p <= '9') {
        v = v * 10u + (uint64_t)(*c->p++ - '0');
        if (v > UINT32_MAX) return false;
    }
    if (c->p == s || (*s == '0' && c->p - s > 1)) return false;   /* empty or leading zero */
    *out = (uint32_t)v;
    return true;
}

static bool id_ok(const char *s)
{
    if (!*s) return false;
    for (; *s; s++) {
        bool ok = (*s >= 'A' && *s <= 'Z') || (*s >= 'a' && *s <= 'z') || (*s >= '0' && *s <= '9') || *s == '-' ||
                  *s == '_';
        if (!ok) return false;
    }
    return true;
}

wm_reject_t wm_command_parse(const char *buf, size_t len, wm_command_t *out)
{
    memset(out, 0, sizeof *out);
    if (len > WM_CMD_MAX_LEN) return WM_REJ_TOO_LARGE;
    enum { K_V = 1, K_ID = 2, K_ACT = 4, K_SES = 8, K_EXP = 16, K_ALL = 31 };
    cur_t c = {buf, buf + len};
    unsigned seen = 0;
    uint32_t version = 0;
    bool id_bad = false, act_bad = false, ses_bad = false, long_v = false;
    char key[24], act[12];

    if (!lit(&c, '{')) return WM_REJ_BAD_JSON;
    if (!lit(&c, '}')) {
        do {
            if (!str(&c, key, sizeof key, &long_v) || !lit(&c, ':')) return WM_REJ_BAD_JSON;
            unsigned k = strcmp(key, "v") == 0 ? K_V : strcmp(key, "cmd_id") == 0 ? K_ID
                       : strcmp(key, "action") == 0 ? K_ACT : strcmp(key, "session") == 0 ? K_SES
                       : strcmp(key, "expires_uptime_ms") == 0 ? K_EXP : 0u;
            if (k == 0 || long_v) return WM_REJ_UNKNOWN_FIELD;
            if (seen & k) return WM_REJ_BAD_JSON;                 /* repeated key */
            seen |= k;
            bool ok;
            switch (k) {
            case K_V: ok = uint_val(&c, &version); break;
            case K_EXP: ok = uint_val(&c, &out->expires_uptime_ms); break;
            case K_ID:
                ok = str(&c, out->cmd_id, sizeof out->cmd_id, &long_v);
                if (!ok || long_v || !id_ok(out->cmd_id)) {       /* never echo an invalid id */
                    id_bad = true;
                    out->cmd_id[0] = '\0';
                }
                break;
            case K_ACT:
                ok = str(&c, act, sizeof act, &long_v);
                if (ok && !long_v && strcmp(act, "ON") == 0) out->action = WM_ACT_ON;
                else if (ok && !long_v && strcmp(act, "OFF") == 0) out->action = WM_ACT_OFF;
                else act_bad = true;
                break;
            default:
                ok = str(&c, out->session, sizeof out->session, &long_v);
                ses_bad = long_v;
                break;
            }
            if (!ok) return WM_REJ_BAD_JSON;
        } while (lit(&c, ','));
        if (!lit(&c, '}')) return WM_REJ_BAD_JSON;
    }
    ws(&c);
    if (c.p != c.end) return WM_REJ_BAD_JSON;                     /* trailing data */
    if (seen != K_ALL) return WM_REJ_MISSING_FIELD;
    if (version != WM_SCHEMA_VERSION) return WM_REJ_BAD_VERSION;
    if (id_bad) return WM_REJ_BAD_CMD_ID;
    if (act_bad) return WM_REJ_UNSUPPORTED_ACTION;
    if (ses_bad) return WM_REJ_STALE_SESSION;
    return WM_REJ_NONE;
}

/* ---- output --------------------------------------------------------------------- */
void wm_control_refresh(wm_control_t *c)
{
    c->ind.actual = c->io.read(c->io.ctx);
    c->ind.fault = c->ind.actual != c->ind.requested;
}

static void apply(wm_control_t *c, bool on, wm_source_t src)
{
    c->ind.requested = on;
    c->ind.source = src;
    c->io.write(c->io.ctx, on);
    wm_control_refresh(c);
}

void wm_control_init(wm_control_t *c, const wm_output_if_t *io)
{
    memset(c, 0, sizeof *c);
    c->io = *io;
    apply(c, false, WM_SRC_BOOT);
}

void wm_control_local_toggle(wm_control_t *c)
{
    wm_control_refresh(c);
    apply(c, !c->ind.actual, WM_SRC_LOCAL);
    c->ind.local_toggles++;
}

static bool seen_before(const wm_control_t *c, const char *id)
{
    for (unsigned i = 0; i < WM_DEDUPE_N; i++)
        if (strcmp(c->seen[i], id) == 0) return true;
    return false;
}

static wm_reject_t check(const wm_control_t *c, const wm_command_t *cmd, const char *session, uint32_t rx_ms,
                         uint32_t now)
{
    /* Duplicate first: a retry of an applied command must say so even after it has expired. */
    if (seen_before(c, cmd->cmd_id)) return WM_REJ_DUPLICATE;
    if (!session[0] || strcmp(cmd->session, session) != 0) return WM_REJ_STALE_SESSION;
    if (!wm_time_reached(cmd->expires_uptime_ms, now)) return WM_REJ_EXPIRED;
    if (cmd->expires_uptime_ms - now > WM_CMD_MAX_WINDOW_MS) return WM_REJ_BAD_EXPIRY;
    if (now - rx_ms > WM_CMD_QUEUE_MAX_AGE_MS) return WM_REJ_STALE_QUEUE;
    return WM_REJ_NONE;
}

void wm_control_command(wm_control_t *c, const char *payload, size_t len, bool oversize, const char *session,
                        uint32_t rx_ms, uint32_t now_ms, wm_ack_t *ack)
{
    wm_command_t cmd;
    memset(ack, 0, sizeof *ack);
    memset(&cmd, 0, sizeof cmd);
    wm_reject_t r = oversize ? WM_REJ_TOO_LARGE : wm_command_parse(payload, len, &cmd);
    if (r == WM_REJ_NONE) r = check(c, &cmd, session, rx_ms, now_ms);
    if (r == WM_REJ_NONE) {
        strcpy(c->seen[c->seen_pos], cmd.cmd_id);
        c->seen_pos = (uint8_t)((c->seen_pos + 1u) % WM_DEDUPE_N);
        c->ind.commanded = cmd.action;
        apply(c, cmd.action == WM_ACT_ON, WM_SRC_REMOTE);
        if (c->ind.fault) r = WM_REJ_OUTPUT_FAULT;   /* the pin did not follow: report the real state */
    } else {
        wm_control_refresh(c);
    }
    if (r == WM_REJ_NONE) c->ind.accepted++;
    else c->ind.rejected++;
    if (r == WM_REJ_DUPLICATE) c->ind.duplicates++;
    strcpy(ack->cmd_id, cmd.cmd_id);
    ack->action = cmd.action;
    ack->accepted = r == WM_REJ_NONE;
    ack->reason = r;
    ack->actual = c->ind.actual;
    ack->source = c->ind.source;
    ack->uptime_ms = now_ms;
}

/* ---- reconnect -------------------------------------------------------------------- */
uint32_t wm_backoff_ms(uint32_t failures)
{
    if (failures == 0) return 0;
    uint32_t shift = failures - 1u;
    uint32_t ms = shift >= 5u ? WM_BACKOFF_MAX_MS : 1000u << shift;
    return ms > WM_BACKOFF_MAX_MS ? WM_BACKOFF_MAX_MS : ms;
}

bool wm_net_stalled(wm_stall_t *s, bool mqtt_ready, uint32_t rx, uint32_t now_ms, uint32_t stall_ms)
{
    if (mqtt_ready || !s->armed || rx != s->last_rx) {
        s->armed = true;
        s->last_rx = rx;
        s->since_ms = now_ms;
        return false;
    }
    if ((uint32_t)(now_ms - s->since_ms) < stall_ms) return false;
    s->armed = false;                                  /* report once, then start over */
    return true;
}
