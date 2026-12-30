/*
 * wb_gfx.h - anti-aliased drawing on the ST7789 for the Workbench Monitor design (docs/design).
 *
 * Built only on lcd_window(), lcd_put() and lcd_fill_rect() (bm_lcd.h). The host tests link the same
 * file against a framebuffer (tests/host/lcd_fb.c). Every function writes each pixel of its area once
 * with its final colour, so redrawing a value never flickers. Owned by the display task.
 */
#ifndef WB_GFX_H
#define WB_GFX_H

#include <stdint.h>
#include "wb_font.h"

/* 0xRRGGBB -> RGB565 at compile time */
#define RGB565(h) ((uint16_t)(((((h) >> 19) & 0x1Fu) << 11) | ((((h) >> 10) & 0x3Fu) << 5) | (((h) >> 3) & 0x1Fu)))

enum { GFX_LEFT = 0, GFX_CENTER, GFX_RIGHT };

uint16_t gfx_mix(uint16_t fg, uint16_t bg, unsigned level15);          /* level 0 = bg, 15 = fg */
void gfx_fill(int x, int y, int w, int h, uint16_t c);
/* Filled rectangle with anti-aliased corners of radius r drawn over `outside`. */
void gfx_round_rect(int x, int y, int w, int h, int r, uint16_t fill, uint16_t outside);

int gfx_text_width(const wb_font_t *f, const char *s);
/* Text in a box of width w; the box spans the font's rows [top, bottom) below y (y = capital top).
 * Text wider than the box is cut at a whole glyph. Returns the drawn text width. */
int gfx_text_box(const wb_font_t *f, int x, int y, int w, int align, const char *s, uint16_t fg, uint16_t bg);
int gfx_text_height(const wb_font_t *f);

/* Shapes for the welcome animation and status dots: rendered together in one box, in order, over bg. */
typedef enum { GFX_CAPSULE = 0, GFX_DISC, GFX_ARC } gfx_kind_t;
typedef struct {
    uint8_t kind;
    float ax, ay, bx, by;      /* capsule: a-b; disc: centre a; arc: centre a, bx = radius */
    float r;                   /* half stroke width (capsule, arc) or radius (disc) */
    float c0, s0, c1, s1;      /* arc: unit vectors (cos, sin) of the start and end angle, y down,
                                  clockwise from start to end, at most 180 degrees (no trig at run time) */
    uint16_t color;
    uint8_t alpha;             /* 0..255 */
} gfx_prim_t;
void gfx_scene(int x, int y, int w, int h, const gfx_prim_t *p, int n, uint16_t bg);

#endif
