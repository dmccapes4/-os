#include "pico/stdlib.h"
#include "pico/cyw43_arch.h"
#include <ctype.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include "ble_clock.h"
#include "meter.h"
#include "rosc_clocks.h"

static bool g_stream_enabled = true;
static bool g_led_override   = false;
static bool g_led_state      = false;

static void handle_tool_command(const char *raw_cmd, char *reply, size_t reply_cap) {
    char cmd[48];
    size_t i = 0;
    while (raw_cmd[i] && isspace((unsigned char)raw_cmd[i])) ++i;
    size_t out = 0;
    for (; raw_cmd[i] && out + 1 < sizeof(cmd); ++i) {
        cmd[out++] = (char)toupper((unsigned char)raw_cmd[i]);
    }
    while (out > 0 && isspace((unsigned char)cmd[out - 1])) --out;
    cmd[out] = '\0';

    if (cmd[0] == '\0') {
        reply[0] = '\0';
        return;
    }

    if (!strcmp(cmd, "READ")) {
        meter_sample(reply, reply_cap);
    } else if (!strcmp(cmd, "CLOCK")) {
        rosc_clock_status_t st;
        rosc_get_status(&st);
        snprintf(reply, reply_cap,
                 "{\"boot_hz\":%lu,\"rosc_hz\":%lu,\"scale_ppm\":%ld,"
                 "\"ble_conn\":%s,\"conn_us\":%lu,\"syncs\":%lu,\"locked\":%s}\n",
                 (unsigned long)st.boot_rosc_hz,
                 (unsigned long)st.disciplined_rosc_hz,
                 (long)st.scale_ppm,
                 ble_clock_is_connected() ? "true" : "false",
                 (unsigned long)st.conn_interval_us,
                 (unsigned long)st.ble_sync_count,
                 st.ble_locked ? "true" : "false");
    } else if (!strcmp(cmd, "PING")) {
        snprintf(reply, reply_cap,
                 "{\"pong\":true,\"uptime_ms\":%llu}\n",
                 (unsigned long long)(rosc_disciplined_us() / 1000ull));
    } else if (!strcmp(cmd, "STREAM ON")) {
        g_stream_enabled = true;
        snprintf(reply, reply_cap, "{\"stream\":true}\n");
    } else if (!strcmp(cmd, "STREAM OFF")) {
        g_stream_enabled = false;
        snprintf(reply, reply_cap, "{\"stream\":false}\n");
    } else if (!strcmp(cmd, "LED ON")) {
        g_led_override = true;
        g_led_state = true;
        cyw43_arch_gpio_put(CYW43_WL_GPIO_LED_PIN, 1);
        snprintf(reply, reply_cap, "{\"led\":true}\n");
    } else if (!strcmp(cmd, "LED OFF")) {
        g_led_override = true;
        g_led_state = false;
        cyw43_arch_gpio_put(CYW43_WL_GPIO_LED_PIN, 0);
        snprintf(reply, reply_cap, "{\"led\":false}\n");
    } else if (!strcmp(cmd, "HELP")) {
        snprintf(reply, reply_cap,
                 "{\"commands\":[\"READ\",\"CLOCK\",\"PING\",\"STREAM ON\",\"STREAM OFF\",\"LED ON\",\"LED OFF\"]}\n");
    } else {
        snprintf(reply, reply_cap, "{\"error\":\"unknown_command\"}\n");
    }
}

int main(void) {
    stdio_init_all();
    meter_init();

    if (cyw43_arch_init() != 0) {
        for (;;) {
            printf("{\"error\":\"cyw43_init_failed\"}\n");
            sleep_ms(1000);
        }
    }

    ble_clock_init(handle_tool_command);

    // Visual boot confirmation on the Pico 2 W onboard LED.
    for (int i = 0; i < 3; ++i) {
        cyw43_arch_gpio_put(CYW43_WL_GPIO_LED_PIN, 1);
        sleep_ms(80);
        cyw43_arch_gpio_put(CYW43_WL_GPIO_LED_PIN, 0);
        sleep_ms(80);
    }

    rosc_clock_status_t boot_clk;
    rosc_get_status(&boot_clk);
    printf("{\"event\":\"boot\",\"rosc_boot_hz\":%lu,\"ble_name\":\"Pico2W-Meter\"}\n",
           (unsigned long)boot_clk.boot_rosc_hz);
    fflush(stdout);

    uint64_t next_sample_raw_us = time_us_64();
    char uart_line[64];
    size_t uart_used = 0;
    bool uart_overflow = false;
    bool heartbeat = false;

    for (;;) {
        ble_clock_poll();

        // Non-blocking UART command handling for kyrios tool calls.
        for (;;) {
            int ch = getchar_timeout_us(0);
            if (ch == PICO_ERROR_TIMEOUT) break;
            if (ch == '\r' || ch == '\n') {
                if (uart_used > 0 || uart_overflow) {
                    if (uart_overflow) {
                        fputs("{\"error\":\"command_too_long\"}\n", stdout);
                    } else {
                        uart_line[uart_used] = '\0';
                        char reply[192] = {0};
                        handle_tool_command(uart_line, reply, sizeof(reply));
                        if (reply[0]) {
                            fputs(reply, stdout);
                        }
                    }
                    fflush(stdout);
                    uart_used = 0;
                    uart_overflow = false;
                }
            } else if (ch >= 32 && ch <= 126) {
                if (uart_used + 1 < sizeof(uart_line)) {
                    uart_line[uart_used++] = (char)ch;
                } else {
                    uart_overflow = true;
                }
            }
        }

        uint64_t now_raw = time_us_64();
        if (now_raw >= next_sample_raw_us) {
            char reading[192];
            meter_sample(reading, sizeof(reading));
            if (g_stream_enabled) {
                fputs(reading, stdout);
                fflush(stdout);
            }
            ble_clock_publish_meter(reading);

            if (!g_led_override) {
                heartbeat = !heartbeat;
                cyw43_arch_gpio_put(CYW43_WL_GPIO_LED_PIN, heartbeat ? 1 : 0);
            }

            next_sample_raw_us += rosc_true_us_to_raw_delta(1000000ull);
            if (next_sample_raw_us <= now_raw) {
                next_sample_raw_us = now_raw + rosc_true_us_to_raw_delta(1000000ull);
            }
        }

        sleep_ms(2);
    }
}
