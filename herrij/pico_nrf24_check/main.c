// Pico RP2040 RAM-only nRF24L01+ SPI wiring check. No RF payload or CE pulse.
#include <stdio.h>
#include <stdint.h>
#include "pico/stdlib.h"
#include "pico/stdio_usb.h"
#include "pico/bootrom.h"
#include "hardware/spi.h"

enum { MISO_PIN=16, CSN_PIN=17, SCK_PIN=18, MOSI_PIN=19, CE_PIN=20 };
static const uint8_t nop = 0xff;

static uint8_t transaction(uint8_t command, uint8_t value, uint8_t *reply) {
    uint8_t tx[2] = {command, value}, rx[2];
    gpio_put(CSN_PIN, 0);
    sleep_us(2);
    spi_write_read_blocking(spi0, tx, rx, 2);
    gpio_put(CSN_PIN, 1);
    sleep_us(2);
    *reply = rx[1];
    return rx[0];
}

static uint8_t read_register(uint8_t reg) {
    uint8_t reply;
    transaction(reg & 0x1f, nop, &reply);
    return reply;
}

static void write_register(uint8_t reg, uint8_t value) {
    uint8_t unused;
    transaction(0x20 | (reg & 0x1f), value, &unused);
}

static void probe_miso(const char *name, bool pull_up, bool pull_down) {
    // Weak internal pulls on the input only. With CSN high the radio should
    // release MISO; during register reads a connected radio drives the line.
    gpio_set_pulls(MISO_PIN, pull_up, pull_down);
    sleep_us(100);
    uint16_t idle_samples = 0;
    for (int i = 0; i < 16; ++i) {
        idle_samples = (uint16_t)((idle_samples << 1) | gpio_get(MISO_PIN));
        sleep_us(5);
    }
    uint8_t aw = read_register(0x03);
    uint8_t status = read_register(0x07);
    printf("MISO_PROBE pull=%s CSN_HIGH_SAMPLES=%04x SETUP_AW=%02x STATUS=%02x\n",
           name, idle_samples, aw, status);
}

int main(void) {
    gpio_init(CE_PIN);
    gpio_put(CE_PIN, 0);
    gpio_set_dir(CE_PIN, GPIO_OUT);
    gpio_init(CSN_PIN);
    gpio_put(CSN_PIN, 1);
    gpio_set_dir(CSN_PIN, GPIO_OUT);
    spi_init(spi0, 500000);
    spi_set_format(spi0, 8, SPI_CPOL_0, SPI_CPHA_0, SPI_MSB_FIRST);
    gpio_set_function(SCK_PIN, GPIO_FUNC_SPI);
    gpio_set_function(MOSI_PIN, GPIO_FUNC_SPI);
    gpio_set_function(MISO_PIN, GPIO_FUNC_SPI);
    gpio_disable_pulls(MISO_PIN);
    stdio_init_all();
    sleep_ms(100);

    // Wait for an actual USB terminal so the initial measurements are captured.
    while (!stdio_usb_connected()) sleep_ms(50);
    puts("NRF24_CHECK RAM_ONLY RP2040 SPI0_500KHZ CE_HELD_LOW");
    puts("REVISION 2 MISO_WEAK_PULL_PROBE");
    puts("PINS MISO=GP16 CSN=GP17 SCK=GP18 MOSI=GP19 CE=GP20");
    probe_miso("NONE", false, false);
    probe_miso("UP", true, false);
    probe_miso("DOWN", false, true);
    gpio_disable_pulls(MISO_PIN);
    uint8_t config = read_register(0x00);
    uint8_t aw = read_register(0x03);
    uint8_t original_channel = read_register(0x05);
    uint8_t rf_setup = read_register(0x06);
    uint8_t status = read_register(0x07);
    printf("READ CONFIG=%02x SETUP_AW=%02x RF_CH=%02x RF_SETUP=%02x STATUS=%02x\n",
           config, aw, original_channel, rf_setup, status);
    bool plausible = aw >= 1 && aw <= 3 && !(status & 0x80) && original_channel <= 127;
    bool passed = false;
    if (plausible) {
        // Change only the frequency-channel register, never enqueue a payload.
        write_register(0x05, 0x2a);
        uint8_t first = read_register(0x05);
        write_register(0x05, 0x55);
        uint8_t second = read_register(0x05);
        write_register(0x05, original_channel);
        uint8_t restored = read_register(0x05);
        passed = first == 0x2a && second == 0x55 && restored == original_channel;
        printf("ROUNDTRIP first=%02x second=%02x restored=%02x expected_original=%02x\n",
               first, second, restored, original_channel);
        if (restored != original_channel) puts("WARNING CHANNEL_RESTORE_NOT_CONFIRMED");
    } else {
        puts("INVALID_REGISTER_RESPONSE no register writes attempted");
    }
    puts(passed ? "RESULT PASS_SPI_REGISTER_ACCESS" : "RESULT FAIL_SPI_RESPONSE");
    puts("LIMITS CE continuity, supply voltage, and over-air operation are not measured");
    puts("COMMAND send b to return to the ROM BOOTSEL interface");
    while (true) {
        if (getchar_timeout_us(0) == 'b') {
            puts("RETURNING_TO_BOOTSEL");
            stdio_flush();
            sleep_ms(100);
            reset_usb_boot(0, 0);
        }
        sleep_ms(2000);
        printf("ALIVE STATUS=%02x RF_CH=%02x CE_COMMAND=LOW\n",
               read_register(0x07), read_register(0x05));
    }
}
