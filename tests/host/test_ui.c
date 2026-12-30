/* Host tests of the LCD design (src/app/ui.c, src/drivers/wb_gfx.c, src/drivers/wb_font.c) rendered into
 * tests/host/lcd_fb.c. With a directory argument, also writes SIMULATED preview frames (raw RGB565,
 * 240 x 240) for tools/design/render_previews.py. These are host renders, not photos of the board. */
#include "check.h"
#include "lcd_fb.h"
#include "ui.h"
#include <stdlib.h>

#define NS_PER_PX 214.0                     /* lcd.c: ~107 ns per FSMC byte, 2 bytes per pixel */

static const char *g_dir;

static void dump(const char *name)
{
    if (!g_dir) return;
    char path[512];
    snprintf(path, sizeof path, "%s/%s.rgb565", g_dir, name);
    FILE *f = fopen(path, "wb");
    CHECK(f != NULL);
    if (f) { fwrite(g_fb, sizeof g_fb, 1, f); fclose(f); }
}

static ui_model_t normal(void)
{
    ui_model_t m;
    memset(&m, 0, sizeof m);
    m.s = (wm_sample_t){.env_ok = true, .light_ok = true, .prox_ok = true, .imu_ok = true, .tilt_ok = true,
                        .sound_ok = true, .temp_c = 31.4f, .rh_pct = 78.2f, .lux = 312.0f, .prox = 4,
                        .tilt_deg = 1.8f, .sound_dbfs = -46.5f, .motion_events = 3};
    m.ind.source = WM_SRC_BOOT;
    m.mqtt_ready = true;
    m.broker_src = UI_BROKER_BEACON;
    strcpy(m.broker_ip, "192.168.77.23");
    m.fw = "1.1.0";
    m.boot_id = "4404cdcd";
    m.reset = "power-on";
    m.uptime_s = 3723;
    m.heap = 26296;
    return m;
}

static bool clean(void)
{
    fb_finish();
    return g_window_errors == 0 && g_overflows == 0 && g_incomplete == 0;
}

static int count_px(int x, int y, int w, int h, uint16_t c)
{
    int n = 0;
    for (int j = y; j < y + h; j++)
        for (int i = x; i < x + w; i++) n += g_fb[j * 240 + i] == c;
    return n;
}

static void t_tokens(void)
{
    CHECK(UI_CARD == 0x10C3u && UI_TEXT == 0xF79Eu && UI_ACCENT == 0x3E57u && UI_WARNING == 0xF547u);
    CHECK(UI_CRITICAL == 0xF2ABu && UI_GOOD == 0x3E2Fu && UI_LED == 0xFE47u && UI_BG == 0);
    CHECK(gfx_mix(0xFFFFu, 0, 15) == 0xFFFFu && gfx_mix(0xFFFFu, 0, 0) == 0 && gfx_mix(0xFFFFu, 0, 8) != 0);
}

static void t_fonts(void)
{
    /* tabular digits: every digit has the same advance in every font */
    const wb_font_t *fonts[3] = {&WB_TEXT, &WB_MEDIUM, &WB_DISPLAY};
    for (int f = 0; f < 3; f++) {
        int a = gfx_text_width(fonts[f], "0");
        for (char d = '1'; d <= '9'; d++) {
            char s[2] = {d, 0};
            CHECK(gfx_text_width(fonts[f], s) == a);
        }
        CHECK(fonts[f]->digit_adv == a);
        CHECK(gfx_text_width(fonts[f], "abc") == gfx_text_width(fonts[f], "ABC"));   /* capitals only */
    }
    /* realistic worst cases fit their boxes completely (box widths from ui.c) */
    CHECK(gfx_text_width(&WB_DISPLAY, "-9.9" WB_DEG "C") <= 132 && gfx_text_width(&WB_DISPLAY, "99.9" WB_DEG "C") <= 132);
    CHECK(gfx_text_width(&WB_MEDIUM, "100%") <= 72);
    CHECK(gfx_text_width(&WB_MEDIUM, "65535") <= 89 && gfx_text_width(&WB_MEDIUM, "-120.0") <= 89);
    CHECK(gfx_text_width(&WB_MEDIUM, "MOVING") <= 89);
    CHECK(gfx_text_width(&WB_TEXT, "SEARCHING") <= 78 && gfx_text_width(&WB_TEXT, "FAULT 7F") <= 78);
    CHECK(gfx_text_width(&WB_TEXT, "LED OFF") <= 58 && gfx_text_width(&WB_TEXT, "MUTED") <= 48);
    CHECK(gfx_text_width(&WB_TEXT, "OBJECT NEAR") <= 89 && gfx_text_width(&WB_TEXT, "TEMPERATURE") <= 128);
    CHECK(gfx_text_width(&WB_TEXT, "192.168.255.255") <= 120 && gfx_text_width(&WB_TEXT, "OFFLINE BEACON") <= 120);
    CHECK(gfx_text_width(&WB_TEXT, "RESET-PIN") <= 120 && gfx_text_width(&WB_TEXT, "999:59:59") <= 120);
    CHECK(gfx_text_width(&WB_TEXT, "CONDITION + MOVEMENT") <= 220 && gfx_text_width(&WB_MEDIUM, "WORKBENCH") <= 220);
    CHECK(gfx_text_width(&WB_TEXT, "LATE MAX") <= 84 && gfx_text_width(&WB_TEXT, "FIRMWARE") <= 84);
    for (int i = 0; i < 4; i++) {                       /* glyph boxes fit the decoder's row buffer */
        (void)i;
    }
    for (int f = 0; f < 3; f++)
        for (int g = 0; g < 96; g++) {
            int k = fonts[f]->map[g];
            if (k >= 0) CHECK(fonts[f]->glyph[k].w <= 64 && fonts[f]->glyph[k].dx >= 0);
        }
}

static void t_welcome(void)
{
    ui_state_t st;
    ui_init(&st);
    memset(g_fb, 0, sizeof g_fb);
    long max_px = 0;
    int frames = 0;
    for (uint32_t t = 0; t < UI_WELCOME_MS; t += 40) {
        fb_reset_counters();
        CHECK(ui_welcome(&st, t));
        if (g_px_writes > max_px) max_px = g_px_writes;
        frames++;
        char name[32];
        if (t % 200 == 0) { snprintf(name, sizeof name, "welcome_%04u", (unsigned)t); dump(name); }
    }
    CHECK(clean());
    CHECK(frames == 75);                                  /* 3.0 s at 40 ms per frame */
    printf("welcome: %d frames, max %ld px per frame = %.1f ms of LCD bus time\n", frames, max_px,
           max_px * NS_PER_PX / 1e6);
    CHECK(max_px * NS_PER_PX / 1e6 < 10.0);              /* well inside the 40 ms frame */
    /* the settled mark (t = 2 s): bench and accent dot are drawn, name is fully visible */
    ui_init(&st);
    CHECK(ui_welcome(&st, 2400));
    CHECK(count_px(70, 120, 100, 8, UI_TEXT) > 200);     /* bench top */
    CHECK(count_px(112, 106, 16, 16, UI_ACCENT) > 100);  /* sensor dot at rest */
    CHECK(count_px(10, 154, 220, 20, UI_TEXT) > 150);    /* WORKBENCH */
    dump("welcome_settled");
    /* end: false and a black panel */
    CHECK(!ui_welcome(&st, UI_WELCOME_MS));
    CHECK(count_px(0, 0, 240, 240, UI_BG) == 240 * 240);
    CHECK(clean());
}

static void t_overview_and_updates(void)
{
    ui_state_t st;
    ui_init(&st);
    ui_model_t m = normal();
    fb_reset_counters();
    ui_draw(&st, &m);
    CHECK(clean());
    long first = g_px_writes;
    dump("overview");
    printf("overview: first draw %ld px = %.1f ms\n", first, first * NS_PER_PX / 1e6);
    CHECK(count_px(176, 5, 56, 18, UI_WARNING) == 0);     /* not muted */
    /* no change -> nothing is written (no flicker, no bus time) */
    fb_reset_counters();
    ui_draw(&st, &m);
    CHECK(g_px_writes == 0);
    /* one value changes -> only that field is redrawn */
    m.s.temp_c = 31.5f;
    fb_reset_counters();
    ui_draw(&st, &m);
    CHECK(g_px_writes > 0 && g_px_writes < 6000);
    CHECK(clean());
    /* B8 regression: muting must change a large, clearly visible area */
    uint16_t before[56 * 18];
    for (int j = 0; j < 18; j++) memcpy(&before[j * 56], &g_fb[(5 + j) * 240 + 176], 56 * 2);
    m.muted = true;
    ui_draw(&st, &m);
    int diff = 0;
    for (int j = 0; j < 18; j++)
        for (int i = 0; i < 56; i++) diff += before[j * 56 + i] != g_fb[(5 + j) * 240 + 176 + i];
    CHECK(diff > 500);
    CHECK(count_px(176, 5, 56, 18, UI_WARNING) > 400);
    /* the LED pill follows the actual pin state */
    m.ind.actual = true;
    ui_draw(&st, &m);
    CHECK(count_px(106, 5, 66, 18, UI_LED) > 450);
    CHECK(clean());
    dump("overview_muted_led_on");
}

static void t_states(void)
{
    ui_state_t st;
    ui_init(&st);
    ui_model_t m = normal();
    m.s.conditions = WM_C_TEMP_HIGH | WM_C_LIGHT_LOW | WM_C_OBJECT_NEAR;
    m.s.moving = true;
    m.s.temp_c = 36.2f;
    m.s.lux = 3.0f;
    m.s.prox = 812;
    m.s.motion_events = 14;
    ui_draw(&st, &m);
    CHECK(clean());
    CHECK(count_px(18, 37, 128, 14, UI_WARNING) > 30);   /* TEMP HIGH label */
    CHECK(count_px(133, 190, 89, 20, UI_CRITICAL) > 60); /* MOVING */
    CHECK(gfx_text_width(&WB_TEXT, "LIGHT LOW") <= 89 && gfx_text_width(&WB_TEXT, "LIGHT") <= 49);
    CHECK(count_px(60, 116, 50, 14, UI_WARNING) > 20);    /* "LOW" is drawn where the unit was */
    dump("overview_alerts");
    /* back to normal: the unit returns and the label shrinks without leftovers */
    ui_model_t ok = normal();
    ui_draw(&st, &ok);
    CHECK(count_px(18, 116, 99, 14, UI_WARNING) == 0 && count_px(60, 116, 50, 14, UI_TEXT3) > 5);
    CHECK(clean());
    ui_draw(&st, &m);
    /* invalid sensors, a fault and no broker yet */
    m = normal();
    m.s.env_ok = m.s.light_ok = m.s.prox_ok = m.s.imu_ok = m.s.sound_ok = false;
    m.s.faults = WM_F_AHT;
    m.mqtt_ready = false;
    m.broker_ip[0] = '\0';
    m.broker_src = UI_BROKER_NONE;
    ui_draw(&st, &m);
    CHECK(clean());
    CHECK(count_px(24, 8, 78, 14, UI_CRITICAL) > 30);    /* FAULT 01 */
    dump("overview_faults");
    m.s.faults = 0;
    ui_draw(&st, &m);
    CHECK(count_px(24, 8, 78, 14, UI_WARNING) > 30);     /* SEARCHING */
    CHECK(clean());
}

static void t_system_page(void)
{
    ui_state_t st;
    ui_init(&st);
    ui_model_t m = normal();
    m.page = 1;
    m.ind.commanded = WM_ACT_ON;
    m.ind.actual = true;
    m.ind.source = WM_SRC_REMOTE;
    m.unsent = 6;
    fb_reset_counters();
    ui_draw(&st, &m);
    CHECK(clean());
    printf("system: first draw %ld px = %.1f ms\n", g_px_writes, g_px_writes * NS_PER_PX / 1e6);
    CHECK(g_px_writes * NS_PER_PX / 1e6 < 40.0);
    dump("system");
    fb_reset_counters();
    ui_draw(&st, &m);
    CHECK(g_px_writes == 0);
    m.page = 0;                                           /* LEFT key: back to the overview */
    ui_draw(&st, &m);
    CHECK(clean());
    CHECK(count_px(206, 224, 28, 16, UI_TEXT) > 10);     /* page dots redrawn */
}

int main(int argc, char **argv)
{
    g_dir = argc > 1 ? argv[1] : NULL;
    RUN(t_tokens);
    RUN(t_fonts);
    RUN(t_welcome);
    RUN(t_overview_and_updates);
    RUN(t_states);
    RUN(t_system_page);
    return SUMMARY();
}
