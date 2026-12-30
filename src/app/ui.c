/* ui.c - see ui.h. Layout on the 240 x 240 panel, 8 px margins:
 *
 *  overview  y   0- 28  status (dot + ONLINE/OFFLINE/SEARCHING/FAULT) | LED pill | SOUND/MUTED pill
 *            y  30-104  climate card: temperature (large) | humidity
 *            y 110-160  LIGHT | PROXIMITY
 *            y 166-216  SOUND | MOTION
 *            y 222-240  tilt                                   page dots
 *  system    y   0- 24  SYSTEM
 *            y  26-214  12 rows: firmware, broker, MQTT, boot, reset, uptime, heap, unsent, drops,
 *                       late, LED, command
 *            y 222-240  RIGHT: SELF-TEST                          page dots
 */
#include "ui.h"
#include "mini_printf.h"
#include <stdarg.h>
#include <string.h>

enum {
    F_DOT, F_STATUS, F_LED, F_MUTE, F_TEMP_L, F_TEMP, F_RH_L, F_RH, F_LIGHT_L, F_LIGHT_U, F_LIGHT, F_PROX_L, F_PROX,
    F_SOUND_L, F_SOUND_U, F_SOUND, F_MOTION_L, F_MOTION_N, F_MOTION, F_FOOT, F_PAGEDOTS, F_SYS0
};
#define SYS_ROWS 12
_Static_assert(F_SYS0 + SYS_ROWS <= UI_FIELDS, "UI_FIELDS too small");

static const char *const SYS_LABEL[SYS_ROWS] = {"FIRMWARE", "BROKER", "MQTT", "BOOT", "RESET", "UPTIME",
                                                 "HEAP", "UNSENT", "DROPS", "LATE MAX", "LED", "COMMAND"};

void ui_init(ui_state_t *st)
{
    memset(st, 0, sizeof *st);
    st->page = -1;
    st->welcome_text_level = st->welcome_sub_level = -1;
}

/* True (and remembered) when the field's text or colours differ from what is on the panel. */
static bool changed(ui_state_t *st, int id, const char *t, uint16_t fg, uint16_t fill)
{
    if (strcmp(st->txt[id], t) == 0 && st->col[id] == fg && st->fill[id] == fill) return false;
    sig_snprintf(st->txt[id], sizeof st->txt[id], "%s", t);
    st->col[id] = fg;
    st->fill[id] = fill;
    return true;
}

static void field(ui_state_t *st, int id, const wb_font_t *f, int x, int y, int w, int align, uint16_t fg,
                  uint16_t bg, const char *fmt, ...) __attribute__((format(printf, 10, 11)));
static void field(ui_state_t *st, int id, const wb_font_t *f, int x, int y, int w, int align, uint16_t fg,
                  uint16_t bg, const char *fmt, ...)
{
    char b[24];
    va_list ap;
    va_start(ap, fmt);
    (void)sig_vsnprintf(b, sizeof b, fmt, ap);
    va_end(ap);
    if (changed(st, id, b, fg, bg)) gfx_text_box(f, x, y, w, align, b, fg, bg);
}

static void pill(ui_state_t *st, int id, int x, int y, int w, const char *t, uint16_t fg, uint16_t fill)
{
    if (!changed(st, id, t, fg, fill)) return;
    gfx_round_rect(x, y, w, 18, 7, fill, UI_BG);
    gfx_text_box(&WB_TEXT, x + 4, y + 5, w - 8, GFX_CENTER, t, fg, fill);
}

static void disc(ui_state_t *st, int id, int cx, int cy, uint16_t c, uint16_t bg)
{
    if (!changed(st, id, "", c, bg)) return;
    gfx_prim_t p = {.kind = GFX_DISC, .ax = (float)cx, .ay = (float)cy, .r = 4.5f, .color = c, .alpha = 255};
    gfx_scene(cx - 6, cy - 6, 12, 12, &p, 1, bg);
}

static void page_dots(ui_state_t *st, int page)
{
    char key[2] = {(char)('0' + page), 0};
    if (!changed(st, F_PAGEDOTS, key, 0, 0)) return;
    gfx_prim_t p[2] = {
        {.kind = GFX_DISC, .ax = 213.5f, .ay = 231.5f, .r = 3.0f, .color = page == 0 ? UI_TEXT : UI_TEXT3, .alpha = 255},
        {.kind = GFX_DISC, .ax = 225.5f, .ay = 231.5f, .r = 3.0f, .color = page == 1 ? UI_TEXT : UI_TEXT3, .alpha = 255},
    };
    gfx_scene(206, 224, 28, 16, p, 2, UI_BG);
}

/* ---- overview ------------------------------------------------------------------------------ */
static void status(const ui_model_t *m, char *t, size_t n, uint16_t *c)
{
    uint32_t f = m->s.faults | (m->ind.fault ? WM_F_INDICATOR : 0u);
    if (f) { sig_snprintf(t, n, "FAULT %02lx", (unsigned long)f); *c = UI_CRITICAL; }
    else if (m->mqtt_ready) { sig_snprintf(t, n, "ONLINE"); *c = UI_GOOD; }
    else if (!m->broker_ip[0]) { sig_snprintf(t, n, "SEARCHING"); *c = UI_WARNING; }
    else { sig_snprintf(t, n, "OFFLINE"); *c = UI_CRITICAL; }
}

static void card_static(int x, int y, int w, int h) { gfx_round_rect(x, y, w, h, 10, UI_CARD, UI_BG); }

static void overview_static(void)
{
    gfx_fill(0, 0, 240, 240, UI_BG);
    card_static(8, 30, 224, 74);
    card_static(8, 110, 109, 50);
    card_static(123, 110, 109, 50);
    card_static(8, 166, 109, 50);
    card_static(123, 166, 109, 50);
}

static void small_card(ui_state_t *st, int x, int y, int idl, int idu, int idv, const char *label, bool warn,
                       const char *unit, bool ok, const char *value)
{
    /* A warning label ("LIGHT LOW") needs the whole row: the unit is hidden while it is shown. The
     * unit box is drawn first, so the label (drawn second) is never overwritten. */
    bool show_unit = unit && !warn;
    if (unit) field(st, idu, &WB_TEXT, x + 59, y + 8, 40, GFX_RIGHT, UI_TEXT3, UI_CARD, "%s", show_unit ? unit : "");
    field(st, idl, &WB_TEXT, x + 10, y + 8, show_unit ? 49 : 89, GFX_LEFT, warn ? UI_WARNING : UI_TEXT2, UI_CARD,
          "%s", label);
    field(st, idv, &WB_MEDIUM, x + 10, y + 26, 89, GFX_LEFT, !ok ? UI_TEXT3 : (warn ? UI_WARNING : UI_TEXT), UI_CARD,
          "%s", ok ? value : "--");
}

static void overview(ui_state_t *st, const ui_model_t *m)
{
    const wm_sample_t *s = &m->s;
    uint32_t c = s->conditions;
    char t[24], v[24];
    uint16_t sc;
    status(m, t, sizeof t, &sc);
    disc(st, F_DOT, 14, 14, sc, UI_BG);
    field(st, F_STATUS, &WB_TEXT, 24, 10, 78, GFX_LEFT, sc, UI_BG, "%s", t);
    if (m->ind.actual) pill(st, F_LED, 106, 5, 66, "LED ON", UI_BG, UI_LED);
    else pill(st, F_LED, 106, 5, 66, "LED OFF", UI_TEXT2, UI_RAISED);
    if (m->muted) pill(st, F_MUTE, 176, 5, 56, "MUTED", UI_BG, UI_WARNING);
    else pill(st, F_MUTE, 176, 5, 56, "SOUND", UI_TEXT2, UI_RAISED);

    bool th = c & WM_C_TEMP_HIGH, tl = c & WM_C_TEMP_LOW, hh = c & WM_C_RH_HIGH, hl = c & WM_C_RH_LOW;
    field(st, F_TEMP_L, &WB_TEXT, 18, 39, 128, GFX_LEFT, th || tl ? UI_WARNING : UI_TEXT2, UI_CARD, "%s",
          th ? "TEMP HIGH" : (tl ? "TEMP LOW" : "TEMPERATURE"));
    if (s->env_ok) field(st, F_TEMP, &WB_DISPLAY, 16, 54, 132, GFX_LEFT, th || tl ? UI_WARNING : UI_TEXT, UI_CARD,
                         "%.1f" WB_DEG "C", (double)s->temp_c);
    else field(st, F_TEMP, &WB_DISPLAY, 16, 54, 132, GFX_LEFT, UI_TEXT3, UI_CARD, "--");
    field(st, F_RH_L, &WB_TEXT, 150, 39, 72, GFX_RIGHT, hh || hl ? UI_WARNING : UI_TEXT2, UI_CARD, "%s",
          hh ? "RH HIGH" : (hl ? "RH LOW" : "HUMIDITY"));
    if (s->env_ok) field(st, F_RH, &WB_MEDIUM, 150, 73, 72, GFX_RIGHT, hh || hl ? UI_WARNING : UI_TEXT, UI_CARD,
                         "%.0f%%", (double)s->rh_pct);
    else field(st, F_RH, &WB_MEDIUM, 150, 73, 72, GFX_RIGHT, UI_TEXT3, UI_CARD, "--");

    sig_snprintf(v, sizeof v, "%.0f", (double)s->lux);
    small_card(st, 8, 110, F_LIGHT_L, F_LIGHT_U, F_LIGHT, (c & WM_C_LIGHT_LOW) ? "LIGHT LOW" : "LIGHT",
               (c & WM_C_LIGHT_LOW) != 0, "LX", s->light_ok, v);
    sig_snprintf(v, sizeof v, "%u", (unsigned)s->prox);
    small_card(st, 123, 110, F_PROX_L, -1, F_PROX, (c & WM_C_OBJECT_NEAR) ? "OBJECT NEAR" : "PROXIMITY",
               (c & WM_C_OBJECT_NEAR) != 0, NULL, s->prox_ok, v);
    sig_snprintf(v, sizeof v, "%.1f", (double)s->sound_dbfs);
    small_card(st, 8, 166, F_SOUND_L, F_SOUND_U, F_SOUND, "SOUND", false, "DBFS", s->sound_ok, v);

    /* motion: the state is a word in its own colour; the event count sits in the label row */
    field(st, F_MOTION_L, &WB_TEXT, 133, 174, 50, GFX_LEFT, UI_TEXT2, UI_CARD, "MOTION");
    field(st, F_MOTION_N, &WB_TEXT, 183, 174, 39, GFX_RIGHT, UI_TEXT3, UI_CARD, "#%lu", (unsigned long)s->motion_events);
    if (!s->imu_ok) field(st, F_MOTION, &WB_MEDIUM, 133, 192, 89, GFX_LEFT, UI_TEXT3, UI_CARD, "--");
    else field(st, F_MOTION, &WB_MEDIUM, 133, 192, 89, GFX_LEFT, s->moving ? UI_CRITICAL : UI_GOOD, UI_CARD, "%s",
               s->moving ? "MOVING" : "STILL");

    if (s->imu_ok && s->tilt_ok) field(st, F_FOOT, &WB_TEXT, 10, 226, 190, GFX_LEFT, UI_TEXT2, UI_BG,
                                       "TILT %.1f" WB_DEG, (double)s->tilt_deg);
    else field(st, F_FOOT, &WB_TEXT, 10, 226, 190, GFX_LEFT, UI_TEXT3, UI_BG, "TILT --");
}

/* ---- system ---------------------------------------------------------------------------------- */
static void system_static(void)
{
    gfx_fill(0, 0, 240, 240, UI_BG);
    gfx_text_box(&WB_TEXT, 12, 9, 120, GFX_LEFT, "SYSTEM", UI_TEXT2, UI_BG);
    card_static(8, 26, 224, 188);
    for (int i = 0; i < SYS_ROWS; i++) {
        int y = 32 + i * 15;
        if (i) gfx_fill(18, y, 204, 1, UI_HAIRLINE);
        gfx_text_box(&WB_TEXT, 18, y + 3, 84, GFX_LEFT, SYS_LABEL[i], UI_TEXT2, UI_CARD);
    }
}

static void sys_row(ui_state_t *st, int i, uint16_t fg, const char *fmt, ...) __attribute__((format(printf, 4, 5)));
static void sys_row(ui_state_t *st, int i, uint16_t fg, const char *fmt, ...)
{
    char b[24];
    va_list ap;
    va_start(ap, fmt);
    (void)sig_vsnprintf(b, sizeof b, fmt, ap);
    va_end(ap);
    if (changed(st, F_SYS0 + i, b, fg, UI_CARD)) gfx_text_box(&WB_TEXT, 102, 32 + i * 15 + 3, 120, GFX_RIGHT, b, fg, UI_CARD);
}

static void system_page(ui_state_t *st, const ui_model_t *m)
{
    const char *src = m->broker_src == UI_BROKER_BEACON ? "BEACON" : (m->broker_src == UI_BROKER_FIXED ? "FIXED" : "");
    const char *cmd = wm_action_name(m->ind.commanded);
    uint32_t up = m->uptime_s;
    sys_row(st, 0, UI_TEXT, "%s", m->fw);
    if (m->broker_ip[0]) sys_row(st, 1, UI_TEXT, "%s", m->broker_ip);
    else sys_row(st, 1, UI_WARNING, "SEARCHING");
    sys_row(st, 2, m->mqtt_ready ? UI_GOOD : UI_CRITICAL, "%s %s", m->mqtt_ready ? "ONLINE" : "OFFLINE", src);
    sys_row(st, 3, UI_TEXT, "%s", m->boot_id);
    sys_row(st, 4, UI_TEXT, "%s", m->reset);
    sys_row(st, 5, UI_TEXT, "%lu:%02lu:%02lu", (unsigned long)(up / 3600u), (unsigned long)(up / 60u % 60u),
            (unsigned long)(up % 60u));
    sys_row(st, 6, UI_TEXT, "%lu B", (unsigned long)m->heap);
    sys_row(st, 7, m->unsent ? UI_WARNING : UI_TEXT, "%lu", (unsigned long)m->unsent);
    sys_row(st, 8, m->ctl_drops || m->out_drops ? UI_WARNING : UI_TEXT, "%lu / %lu", (unsigned long)m->ctl_drops,
            (unsigned long)m->out_drops);
    sys_row(st, 9, UI_TEXT, "%lu US", (unsigned long)m->late_us);
    sys_row(st, 10, m->ind.fault ? UI_CRITICAL : UI_TEXT, "%s %s", m->ind.actual ? "ON" : "OFF",
            wm_source_name(m->ind.source));
    sys_row(st, 11, UI_TEXT, "%s", cmd ? cmd : "NONE");
    field(st, F_FOOT, &WB_TEXT, 10, 226, 190, GFX_LEFT, UI_TEXT3, UI_BG, "RIGHT: SELF-TEST");
}

void ui_draw(ui_state_t *st, const ui_model_t *m)
{
    int page = m->page ? 1 : 0;
    if (page != st->page) {
        ui_init(st);                                   /* forget everything on the panel */
        st->page = page;
        if (page) system_static();
        else overview_static();
    }
    if (page) system_page(st, m);
    else overview(st, m);
    page_dots(st, page);
}

/* ---- welcome ----------------------------------------------------------------------------------- */
static float clamp01(float x) { return x < 0.0f ? 0.0f : (x > 1.0f ? 1.0f : x); }
static float ease_out(float x) { x = 1.0f - clamp01(x); return 1.0f - x * x * x; }
static float bounce(float x)
{
    x = clamp01(x);
    const float n = 7.5625f, d = 2.75f;
    if (x < 1.0f / d) return n * x * x;
    if (x < 2.0f / d) { x -= 1.5f / d; return n * x * x + 0.75f; }
    if (x < 2.5f / d) { x -= 2.25f / d; return n * x * x + 0.9375f; }
    x -= 2.625f / d;
    return n * x * x + 0.984375f;
}
static float phase(uint32_t t, uint32_t a, uint32_t b) { return clamp01(((float)t - (float)a) / (float)(b - a)); }
static uint8_t alpha(float a) { return (uint8_t)(clamp01(a) * 255.0f + 0.5f); }

#define BENCH_Y 124.0f
#define DOT_Y   (BENCH_Y - 3.5f - 7.0f)
/* signal arcs from -135 to -45 degrees (upper quarter; y grows downwards) */
#define ARC_UP  .c0 = -0.70710678f, .s0 = -0.70710678f, .c1 = 0.70710678f, .s1 = -0.70710678f

bool ui_welcome(ui_state_t *st, uint32_t t)
{
    if (t >= UI_WELCOME_MS) {
        gfx_fill(0, 0, 240, 240, UI_BG);
        ui_init(st);
        return false;
    }
    float fade = t > 2700u ? 1.0f - phase(t, 2700u, UI_WELCOME_MS) : 1.0f;
    float half = 48.0f * ease_out(phase(t, 0u, 500u));
    float legs = 16.0f * ease_out(phase(t, 400u, 800u));
    float dy = 58.0f + (DOT_Y - 58.0f) * bounce(phase(t, 700u, 1300u));
    gfx_prim_t p[6] = {
        {.kind = GFX_CAPSULE, .ax = 120.0f - half, .ay = BENCH_Y, .bx = 120.0f + half, .by = BENCH_Y, .r = 3.5f,
         .color = UI_TEXT, .alpha = alpha(fade * (half > 0.5f))},
        {.kind = GFX_CAPSULE, .ax = 86.0f, .ay = BENCH_Y, .bx = 86.0f, .by = BENCH_Y + legs, .r = 3.5f,
         .color = UI_TEXT, .alpha = alpha(fade * (legs > 0.5f))},
        {.kind = GFX_CAPSULE, .ax = 154.0f, .ay = BENCH_Y, .bx = 154.0f, .by = BENCH_Y + legs, .r = 3.5f,
         .color = UI_TEXT, .alpha = alpha(fade * (legs > 0.5f))},
        {.kind = GFX_DISC, .ax = 120.0f, .ay = dy, .r = 7.0f, .color = UI_ACCENT,
         .alpha = alpha(fade * phase(t, 700u, 820u))},
        {.kind = GFX_ARC, .ax = 120.0f, .ay = DOT_Y, .bx = 17.0f, .r = 2.2f, ARC_UP,
         .color = UI_ACCENT, .alpha = alpha(fade * phase(t, 1300u, 1550u))},
        {.kind = GFX_ARC, .ax = 120.0f, .ay = DOT_Y, .bx = 27.0f, .r = 2.2f, ARC_UP,
         .color = UI_ACCENT, .alpha = alpha(fade * phase(t, 1450u, 1750u))},
    };
    gfx_scene(60, 50, 120, 96, p, 6, UI_BG);
    int lw = (int)(15.0f * fade * phase(t, 1700u, 2200u) + 0.5f);
    int ls = (int)(15.0f * fade * phase(t, 2000u, 2400u) + 0.5f);
    if (lw != st->welcome_text_level) {
        gfx_text_box(&WB_MEDIUM, 10, 156, 220, GFX_CENTER, "WORKBENCH", gfx_mix(UI_TEXT, UI_BG, (unsigned)lw), UI_BG);
        st->welcome_text_level = lw;
    }
    if (ls != st->welcome_sub_level) {
        gfx_text_box(&WB_TEXT, 10, 184, 220, GFX_CENTER, "CONDITION + MOVEMENT",
                     gfx_mix(UI_TEXT2, UI_BG, (unsigned)ls), UI_BG);
        st->welcome_sub_level = ls;
    }
    return true;
}
