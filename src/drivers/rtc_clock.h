/* From the author's Lab 4 (pauul14/RT-Spark-Smart-Item-Guardian, commit dd82fd1), reduced. */
/*
 * rtc_clock.h - RTC presence/tick check. An existing RTC clock selection and calendar are
 * kept; LSE (or LSI) is selected only when no source was ever selected.
 */
#ifndef WM_RTC_CLOCK_H
#define WM_RTC_CLOCK_H

#include <stdbool.h>
#include <stdint.h>

typedef enum { RTC_SRC_NONE = 0, RTC_SRC_LSE, RTC_SRC_LSI } rtc_src_t;
typedef struct { uint16_t year; uint8_t mon, day, hour, min, sec; } rtc_time_t;

rtc_src_t rtc_init(bool *was_running);
bool rtc_get(rtc_time_t *t);
const char *rtc_src_name(rtc_src_t s);

#endif
