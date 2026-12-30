/* wb_gfx.c - see wb_gfx.h. */
#include "wb_gfx.h"
#include "bm_lcd.h"
#include <math.h>
#include <stdbool.h>

uint16_t gfx_mix(uint16_t fg, uint16_t bg, unsigned l)
{
    if (l >= 15u) return fg;
    if (l == 0u) return bg;
    unsigned r = ((fg >> 11) * l + (bg >> 11) * (15u - l) + 7u) / 15u;
    unsigned g = (((fg >> 5) & 63u) * l + ((bg >> 5) & 63u) * (15u - l) + 7u) / 15u;
    unsigned b = ((fg & 31u) * l + (bg & 31u) * (15u - l) + 7u) / 15u;
    return (uint16_t)(r << 11 | g << 5 | b);
}

void gfx_fill(int x, int y, int w, int h, uint16_t c) { lcd_fill_rect(x, y, w, h, c); }

void gfx_round_rect(int x, int y, int w, int h, int r, uint16_t fill, uint16_t out)
{
    if (r * 2 > w) r = w / 2;
    if (r * 2 > h) r = h / 2;
    if (r <= 0) { gfx_fill(x, y, w, h, fill); return; }
    /* top and bottom bands with the corners, then the middle in one fill */
    for (int band = 0; band < 2; band++) {
        int y0 = band ? y + h - r : y;
        lcd_window(x, y0, x + w - 1, y0 + r - 1);
        for (int j = 0; j < r; j++) {
            float dy = band ? (float)j + 0.5f : (float)(r - j) - 0.5f;   /* distance from the arc centre row */
            for (int i = 0; i < w; i++) {
                int cx = i < r ? r - i : (i >= w - r ? i - (w - r) + 1 : 0);
                uint16_t c = fill;
                if (cx) {
                    float d = sqrtf(((float)cx - 0.5f) * ((float)cx - 0.5f) + dy * dy);
                    float a = (float)r + 0.5f - d;
                    c = a >= 1.0f ? fill : (a <= 0.0f ? out : gfx_mix(fill, out, (unsigned)(a * 15.0f + 0.5f)));
                }
                lcd_put(c);
            }
        }
    }
    gfx_fill(x, y + r, w, h - 2 * r, fill);
}

static int glyph_index(const wb_font_t *f, char ch)
{
    unsigned c = (unsigned char)ch;
    if (c >= 'a' && c <= 'z') c -= 32u;                 /* capitals only */
    int i = (c >= 32u && c < 128u) ? f->map[c - 32u] : -1;
    if (i < 0) i = f->map['?' - 32];
    if (i < 0) i = f->map[0];
    return i;
}

int gfx_text_width(const wb_font_t *f, const char *s)
{
    int w = 0;
    while (*s) w += f->glyph[glyph_index(f, *s++)].adv;
    return w;
}

int gfx_text_height(const wb_font_t *f) { return f->bottom - f->top; }

/* One glyph cell: adv x line height, every pixel written once. Glyph rows are decoded into `row`
 * first, so ink outside the cell (none in WB Round) can never desynchronise the RLE stream. */
#define GLYPH_MAX_W 64
static void cell(const wb_font_t *f, const wb_glyph_t *g, int x, int y, int cw, const uint16_t pal[16])
{
    int h = f->bottom - f->top;
    uint8_t row[GLYPH_MAX_W];
    lcd_window(x, y + f->top, x + cw - 1, y + f->bottom - 1);
    const uint8_t *p = f->data + g->off;
    unsigned run = 0, level = 0;
    for (int r = 0; r < h; r++) {
        int gy = r + f->top - g->dy;                    /* row inside the glyph box */
        bool ink = g->w && gy >= 0 && gy < g->h;
        if (ink)
            for (int gx = 0; gx < g->w; gx++) {
                if (!run) { level = *p >> 4; run = (*p & 15u) + 1u; p++; }
                run--;
                if (gx < GLYPH_MAX_W) row[gx] = (uint8_t)level;
            }
        for (int col = 0; col < cw; col++) {
            int gx = col - g->dx;
            lcd_put(pal[ink && gx >= 0 && gx < g->w && gx < GLYPH_MAX_W ? row[gx] : 0]);
        }
    }
}

int gfx_text_box(const wb_font_t *f, int x, int y, int w, int align, const char *s, uint16_t fg, uint16_t bg)
{
    uint16_t pal[16];
    for (unsigned i = 0; i < 16u; i++) pal[i] = gfx_mix(fg, bg, i);
    int tw = 0, n = 0;
    for (const char *q = s; *q; q++) {                  /* whole glyphs that fit */
        int a = f->glyph[glyph_index(f, *q)].adv;
        if (tw + a > w) break;
        tw += a;
        n++;
    }
    int pad = align == GFX_RIGHT ? w - tw : (align == GFX_CENTER ? (w - tw) / 2 : 0);
    int h = f->bottom - f->top;
    if (pad > 0) gfx_fill(x, y + f->top, pad, h, bg);
    int px = x + pad;
    for (int i = 0; i < n; i++) {
        const wb_glyph_t *g = &f->glyph[glyph_index(f, s[i])];
        cell(f, g, px, y, g->adv, pal);
        px += g->adv;
    }
    if (x + w > px) gfx_fill(px, y + f->top, x + w - px, h, bg);
    return tw;
}

/* ---- shapes ------------------------------------------------------------------------------- */
static float seg_dist(float px, float py, const gfx_prim_t *p)
{
    float dx = p->bx - p->ax, dy = p->by - p->ay, n = dx * dx + dy * dy;
    float t = n > 0.0f ? ((px - p->ax) * dx + (py - p->ay) * dy) / n : 0.0f;
    t = t < 0.0f ? 0.0f : (t > 1.0f ? 1.0f : t);
    float ex = px - (p->ax + t * dx), ey = py - (p->ay + t * dy);
    return sqrtf(ex * ex + ey * ey);
}

static float coverage(const gfx_prim_t *p, float px, float py)
{
    float d;
    switch (p->kind) {
    case GFX_DISC:
        d = sqrtf((px - p->ax) * (px - p->ax) + (py - p->ay) * (py - p->ay)) - p->r;
        break;
    case GFX_ARC: {
        float radial = fabsf(sqrtf((px - p->ax) * (px - p->ax) + (py - p->ay) * (py - p->ay)) - p->bx);
        if (radial > p->r + 1.0f) return 0.0f;          /* far from the ring: skip the angle */
        float vx = px - p->ax, vy = py - p->ay;
        /* inside the sector: the point is clockwise from the start and anticlockwise from the end */
        if (p->c0 * vy - p->s0 * vx >= 0.0f && vx * p->s1 - vy * p->c1 >= 0.0f) {
            d = radial - p->r;
        } else {                                        /* round ends */
            float e0x = p->ax + p->bx * p->c0, e0y = p->ay + p->bx * p->s0;
            float e1x = p->ax + p->bx * p->c1, e1y = p->ay + p->bx * p->s1;
            float d0 = sqrtf((px - e0x) * (px - e0x) + (py - e0y) * (py - e0y));
            float d1 = sqrtf((px - e1x) * (px - e1x) + (py - e1y) * (py - e1y));
            d = (d0 < d1 ? d0 : d1) - p->r;
        }
        break;
    }
    default:
        d = seg_dist(px, py, p) - p->r;
        break;
    }
    float a = 0.5f - d;
    return a <= 0.0f ? 0.0f : (a >= 1.0f ? 1.0f : a);
}

#define SCENE_MAX 8
void gfx_scene(int x, int y, int w, int h, const gfx_prim_t *p, int n, uint16_t bg)
{
    if (w <= 0 || h <= 0) return;
    if (n > SCENE_MAX) n = SCENE_MAX;
    float bx0[SCENE_MAX], bx1[SCENE_MAX], by0[SCENE_MAX], by1[SCENE_MAX];   /* bounding boxes */
    for (int k = 0; k < n; k++) {
        float e = (p[k].kind == GFX_ARC ? p[k].bx : 0.0f) + p[k].r + 1.0f;
        float x0 = p[k].ax, y0 = p[k].ay;
        float x1 = x0, y1 = y0;
        if (p[k].kind == GFX_CAPSULE) {
            if (p[k].bx < x0) x0 = p[k].bx; else x1 = p[k].bx;
            if (p[k].by < y0) y0 = p[k].by; else y1 = p[k].by;
        }
        bx0[k] = x0 - e; bx1[k] = x1 + e; by0[k] = y0 - e; by1[k] = y1 + e;
    }
    lcd_window(x, y, x + w - 1, y + h - 1);
    for (int j = 0; j < h; j++) {
        float py = (float)(y + j) + 0.5f;
        for (int i = 0; i < w; i++) {
            float px = (float)(x + i) + 0.5f;
            uint16_t c = bg;
            for (int k = 0; k < n; k++) {
                if (!p[k].alpha || px < bx0[k] || px > bx1[k] || py < by0[k] || py > by1[k]) continue;
                float a = coverage(&p[k], px, py) * (float)p[k].alpha / 255.0f;
                if (a > 0.0f) c = gfx_mix(p[k].color, c, (unsigned)(a * 15.0f + 0.5f));
            }
            lcd_put(c);
        }
    }
}
