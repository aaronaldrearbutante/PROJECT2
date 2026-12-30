/*
 * console.c - USART1 (ST-LINK virtual COM port) log output, 115200 8N1.
 *
 * Based on BCA182 Project 1 (src/bsp/console.c). Project 2 change: once the scheduler runs, a
 * line is copied into a ring buffer and the TXE interrupt sends it. A polled 100-character
 * line takes about 9 ms, which would delay the 20 ms sensor period whenever a higher-priority
 * task logs. A line is stored completely or dropped and counted; callers never wait.
 * Before the scheduler starts and on the fatal path, output is polled.
 */
#include "bsp.h"
#include "board_pins.h"
#include "mini_printf.h"
#include "FreeRTOS.h"
#include "task.h"
#include <stdarg.h>
#include <string.h>

#define RING 4096u                       /* power of two */
static UART_HandleTypeDef s_uart;
static bool s_ready;
static uint8_t s_ring[RING];
static volatile uint32_t s_head, s_tail; /* free-running; head: tasks, tail: ISR */
static volatile uint32_t s_dropped;

void bm_console_init(void)
{
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_USART1_CLK_ENABLE();

    GPIO_InitTypeDef g = {0};
    g.Pin = CONSOLE_TX_PIN | CONSOLE_RX_PIN;
    g.Mode = GPIO_MODE_AF_PP;
    g.Pull = GPIO_PULLUP;
    g.Speed = GPIO_SPEED_FREQ_HIGH;
    g.Alternate = GPIO_AF7_USART1;
    HAL_GPIO_Init(CONSOLE_TX_PORT, &g);

    s_uart.Instance = CONSOLE_UART;
    s_uart.Init.BaudRate = 115200;
    s_uart.Init.WordLength = UART_WORDLENGTH_8B;
    s_uart.Init.StopBits = UART_STOPBITS_1;
    s_uart.Init.Parity = UART_PARITY_NONE;
    s_uart.Init.Mode = UART_MODE_TX_RX;
    s_uart.Init.HwFlowCtl = UART_HWCONTROL_NONE;
    s_uart.Init.OverSampling = UART_OVERSAMPLING_16;
    if (HAL_UART_Init(&s_uart) == HAL_OK) {
        HAL_NVIC_SetPriority(USART1_IRQn, IRQ_PRIO_UART, 0);
        HAL_NVIC_EnableIRQ(USART1_IRQn);
        s_ready = true;
    }
}

void USART1_IRQHandler(void)
{
    uint32_t sr = CONSOLE_UART->SR;
    if (sr & (USART_SR_ORE | USART_SR_RXNE)) (void)CONSOLE_UART->DR;   /* input is not used */
    if ((sr & USART_SR_TXE) && (CONSOLE_UART->CR1 & USART_CR1_TXEIE)) {
        if (s_tail != s_head) CONSOLE_UART->DR = s_ring[s_tail++ % RING];
        else CONSOLE_UART->CR1 &= ~USART_CR1_TXEIE;
    }
}

void bm_console_write_raw(const char *s, uint32_t len)
{
    if (s_ready && len) {
        CONSOLE_UART->CR1 &= ~USART_CR1_TXEIE;
        (void)HAL_UART_Transmit(&s_uart, (uint8_t *)(uintptr_t)s, (uint16_t)len, 100u + len);
    }
}

uint32_t bm_console_dropped(void) { return s_dropped; }

void bm_log(const char *fmt, ...)
{
    char line[384];                      /* callers need stacks of at least 512 words */
    int n = sig_snprintf(line, sizeof line, "[%8lu] ", (unsigned long)bm_time_ms());
    va_list ap;
    va_start(ap, fmt);
    int m = sig_vsnprintf(line + n, sizeof line - (size_t)n - 2u, fmt, ap);
    va_end(ap);
    size_t len = strlen(line);
    if (m < 0 || (size_t)(n + m) >= sizeof line - 2u) line[len - 1] = '~';   /* cut */
    line[len++] = '\r';
    line[len++] = '\n';

    if (xTaskGetSchedulerState() != taskSCHEDULER_RUNNING) {
        bm_console_write_raw(line, (uint32_t)len);
        return;
    }
    if (!s_ready) return;
    taskENTER_CRITICAL();                /* a few microseconds; also masks USART1 (priority 7) */
    if (RING - (s_head - s_tail) < len) {
        s_dropped++;
    } else {
        for (size_t i = 0; i < len; i++) s_ring[(s_head + i) % RING] = (uint8_t)line[i];
        s_head += len;
        CONSOLE_UART->CR1 |= USART_CR1_TXEIE;
    }
    taskEXIT_CRITICAL();
}
