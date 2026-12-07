#include "meter.h"

#include <stdint.h>
#include <stdio.h>
#include "hardware/adc.h"
#include "rosc_clocks.h"

enum { CHANNELS = 3, SAMPLES = 16, REFERENCE_MV = 3300, DIVIDER_GAIN = 2 };

void meter_init(void) {
    adc_init();
    for (unsigned ch = 0; ch < CHANNELS; ++ch) {
        adc_gpio_init(26u + ch);
    }
}

void meter_sample(char *line, size_t capacity) {
    unsigned raw[CHANNELS], rail_mv[CHANNELS];
    for (unsigned ch = 0; ch < CHANNELS; ++ch) {
        adc_select_input(ch);
        (void)adc_read();  // Discard first conversion after switching ADC mux.
        unsigned sum = 0;
        for (unsigned i = 0; i < SAMPLES; ++i) {
            sum += adc_read();
        }
        raw[ch] = (sum + SAMPLES / 2u) / SAMPLES;
        const unsigned scale = 4096u * SAMPLES;
        rail_mv[ch] = (sum * REFERENCE_MV * DIVIDER_GAIN + scale / 2u) / scale;
    }

    rosc_clock_status_t clk;
    rosc_get_status(&clk);
    snprintf(line, capacity,
             "{\"uptime_ms\":%llu,\"raw\":[%u,%u,%u],\"rail_mv\":[%u,%u,%u],"
             "\"rosc_hz\":%lu,\"scale_ppm\":%ld,\"ble_sync\":%lu}\n",
             (unsigned long long)(rosc_disciplined_us() / 1000ull),
             raw[0], raw[1], raw[2],
             rail_mv[0], rail_mv[1], rail_mv[2],
             (unsigned long)clk.disciplined_rosc_hz,
             (long)clk.scale_ppm,
             (unsigned long)clk.ble_sync_count);
}
