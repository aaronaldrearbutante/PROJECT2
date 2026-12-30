/* check.h - minimal test helpers: every failure is printed; main returns non-zero on failure. */
#ifndef CHECK_H
#define CHECK_H
#include <math.h>
#include <stdio.h>
#include <string.h>
static int g_checks, g_fails;
#define CHECK(c) do { g_checks++; if (!(c)) { g_fails++; printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)
#define NEAR(a, b, e) CHECK(fabs((double)(a) - (double)(b)) <= (e))
#define RUN(f) do { int f0 = g_fails; f(); printf("%s %s\n", g_fails == f0 ? "ok  " : "FAIL", #f); } while (0)
#define SUMMARY() (printf("%d checks, %d failures\n", g_checks, g_fails), g_fails ? 1 : 0)
#endif
