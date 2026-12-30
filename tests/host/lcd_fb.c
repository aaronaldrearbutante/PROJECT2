/* lcd_fb.c - host stand-in for the LCD driver (bm_lcd.h): a 240 x 240 RGB565 framebuffer that checks
 * the streaming contract of lcd_window()/lcd_put(): every window inside the panel and filled exactly. */
#include "lcd_fb.h"
#include "bm_lcd.h"

uint16_t g_fb[LCD_W * LCD_H];
long g_px_writes;
int g_window_errors, g_overflows, g_incomplete;
static int wx0, wy0, wx1, wy1, cx, cy;
static bool open_window;

static void close_window(void)
{
    if (open_window && cy <= wy1) g_incomplete++;     /* the previous window was not filled */
    open_window = false;
}

void lcd_window(int x0, int y0, int x1, int y1)
{
    close_window();
    if (x0 < 0 || y0 < 0 || x1 >= LCD_W || y1 >= LCD_H || x1 < x0 || y1 < y0) g_window_errors++;
    wx0 = x0; wy0 = y0; wx1 = x1; wy1 = y1;
    cx = x0; cy = y0;
    open_window = true;
}

void lcd_put(uint16_t c)
{
    g_px_writes++;
    if (!open_window || cy > wy1) { g_overflows++; return; }
    if (cx >= 0 && cy >= 0 && cx < LCD_W && cy < LCD_H) g_fb[cy * LCD_W + cx] = c;
    if (++cx > wx1) { cx = wx0; cy++; }
}

void lcd_fill_rect(int x, int y, int w, int h, uint16_t c)
{
    close_window();
    if (x < 0) { w += x; x = 0; }
    if (y < 0) { h += y; y = 0; }
    if (x + w > LCD_W) w = LCD_W - x;
    if (y + h > LCD_H) h = LCD_H - y;
    for (int j = 0; j < h; j++)
        for (int i = 0; i < w; i++) { g_fb[(y + j) * LCD_W + x + i] = c; g_px_writes++; }
}

void fb_reset_counters(void) { close_window(); g_px_writes = 0; }
void fb_finish(void) { close_window(); }
