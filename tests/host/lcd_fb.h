#ifndef LCD_FB_H
#define LCD_FB_H
#include <stdbool.h>
#include <stdint.h>
extern uint16_t g_fb[240 * 240];
extern long g_px_writes;
extern int g_window_errors, g_overflows, g_incomplete;
void fb_reset_counters(void);
void fb_finish(void);
#endif
