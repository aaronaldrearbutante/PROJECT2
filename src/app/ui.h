/*
 * ui.h - the LCD design (docs/design/visual_identity.md): welcome screen, overview page and system page.
 * No FreeRTOS: task_display.c fills a ui_model_t; the host tests (tests/host/test_ui.c) render the
 * same code into a framebuffer to check the layout and to make the design previews.
 */
#ifndef WM_UI_H
#define WM_UI_H

#include <stdbool.h>
#include <stdint.h>
#include "wb_gfx.h"
#include "wm_core.h"

#define UI_WELCOME_MS 3000u

/* colour tokens (docs/design/visual_identity.md) */
#define UI_BG        RGB565(0x000000u)
#define UI_CARD      RGB565(0x17191Du)
#define UI_RAISED    RGB565(0x22252Bu)
#define UI_HAIRLINE  RGB565(0x2E3238u)
#define UI_TEXT      RGB565(0xF2F3F5u)
#define UI_TEXT2     RGB565(0x9AA1ABu)
#define UI_TEXT3     RGB565(0x5F6670u)
#define UI_ACCENT    RGB565(0x3FC8B8u)
#define UI_GOOD      RGB565(0x3CC47Cu)
#define UI_WARNING   RGB565(0xF2A93Bu)
#define UI_CRITICAL  RGB565(0xF2555Au)
#define UI_LED       RGB565(0xFFC93Cu)

enum { UI_BROKER_NONE = 0, UI_BROKER_FIXED, UI_BROKER_BEACON };

typedef struct {
    wm_sample_t s;
    wm_indicator_t ind;
    bool mqtt_ready, muted;
    uint8_t page;                       /* 0 overview, 1 system */
    uint8_t broker_src;                 /* UI_BROKER_* */
    char broker_ip[16];
    const char *fw, *boot_id, *reset;
    uint32_t uptime_s, heap, unsent, ctl_drops, out_drops, late_us;
} ui_model_t;

#define UI_FIELDS 34
typedef struct {
    int page;                           /* page whose static parts are drawn; -1 = none */
    char txt[UI_FIELDS][24];
    uint16_t col[UI_FIELDS], fill[UI_FIELDS];
    int welcome_text_level, welcome_sub_level;
} ui_state_t;

void ui_init(ui_state_t *st);
/* Draws what changed since the last call (everything after a page change). */
void ui_draw(ui_state_t *st, const ui_model_t *m);
/* Draws the welcome screen at t ms after start. Returns false once t >= UI_WELCOME_MS
 * (the screen is then black and the next ui_draw() draws the whole page). */
bool ui_welcome(ui_state_t *st, uint32_t t_ms);

#endif
