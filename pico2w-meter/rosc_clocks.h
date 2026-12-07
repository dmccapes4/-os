#pragma once

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    uint32_t boot_rosc_hz;
    uint32_t disciplined_rosc_hz;
    uint32_t cycles_per_us;
    uint64_t scale_q28;
    int32_t  scale_ppm;
    uint32_t conn_interval_us;
    uint32_t ble_sync_count;
    bool     ble_locked;
} rosc_clock_status_t;

void rosc_clock_attach_wl_irq_timestamp(void);
uint64_t rosc_last_wl_irq_raw_us(void);

uint64_t rosc_disciplined_us(void);
uint64_t rosc_true_us_to_raw_delta(uint64_t true_us);

void rosc_ble_reset_lock(uint16_t conn_interval_units);
void rosc_ble_on_completed_packet(uint64_t edge_raw_us, uint64_t poll_delay_us, uint16_t conn_interval_units);

void rosc_get_status(rosc_clock_status_t *out);
