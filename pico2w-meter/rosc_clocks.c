#include "rosc_clocks.h"

#include "pico/runtime_init.h"
#include "pico/time.h"
#include "hardware/clocks.h"
#include "hardware/gpio.h"
#include "hardware/irq.h"
#include "hardware/structs/rosc.h"
#include "hardware/sync.h"
#include "hardware/ticks.h"
#include "hardware/uart.h"
#include "hardware/xosc.h"

#ifndef CYW43_PIN_WL_HOST_WAKE
#define CYW43_PIN_WL_HOST_WAKE 24u
#endif

// Q28 fixed-point scale (1.0 == 268,435,456 => 0.0037 ppm resolution, zero 64-bit overflow).
#define SCALE_SHIFT 28u
#define SCALE_ONE   (1ull << SCALE_SHIFT)

static uint32_t g_boot_rosc_hz        = 48000000u;
static uint32_t g_last_uart_rosc_hz   = 48000000u;
static uint32_t g_div_ref             = 4u;
static uint32_t g_cycles_per_us       = 12u;
static uint64_t g_scale_q28           = SCALE_ONE;

// Piecewise monotonic integration state (anchor_true_us_q16 has 16 fractional bits of 1 us).
static uint64_t g_anchor_raw_us       = 0;
static uint64_t g_anchor_true_us_q16  = 0;

// BLE 37.4 MHz crystal connection-event discipline state.
static uint64_t g_last_ble_pkt_raw_us = 0;
static uint16_t g_conn_interval_units = 0;
static uint32_t g_ble_sync_count      = 0;
static bool     g_have_ble_anchor     = false;

static volatile uint64_t g_last_wl_irq_raw_us = 0;
static bool g_wl_irq_hooked = false;

static inline uint64_t mul_raw_by_q28_to_q16(uint64_t delta_raw, uint64_t scale_q28) {
    uint64_t hi = delta_raw >> 20;
    uint64_t lo = delta_raw & ((1ull << 20) - 1ull);
    return (hi * (scale_q28 << 8)) + ((lo * scale_q28) >> 12);
}

static inline uint64_t mul_u64_q28(uint64_t val, uint64_t scale_q28) {
    uint64_t hi = val >> 28;
    uint64_t lo = val & (SCALE_ONE - 1ull);
    return (hi * scale_q28) + ((lo * scale_q28) >> SCALE_SHIFT);
}

static uint32_t current_disciplined_rosc_hz(uint64_t scale_q28) {
    if (scale_q28 == 0) return g_boot_rosc_hz;
    uint64_t rosc_cycles_per_raw_tick = (uint64_t)g_div_ref * (uint64_t)g_cycles_per_us;
    uint64_t num = (rosc_cycles_per_raw_tick * 1000000ull) << SCALE_SHIFT;
    return (uint32_t)((num + (scale_q28 >> 1)) / scale_q28);
}

// Highest-priority shared IO_IRQ_BANK0 observer (0xff runs BEFORE cyw43_driver's 0x40).
// Captures sub-microsecond hardware arrival time without clearing or masking CYW43's level IRQ.
static void __isr wl_wake_timestamp_isr(void) {
    if (gpio_get_irq_event_mask(CYW43_PIN_WL_HOST_WAKE) & GPIO_IRQ_LEVEL_HIGH) {
        g_last_wl_irq_raw_us = time_us_64();
    }
}

void rosc_clock_attach_wl_irq_timestamp(void) {
    if (!g_wl_irq_hooked) {
        irq_add_shared_handler(IO_IRQ_BANK0,
                               wl_wake_timestamp_isr,
                               PICO_SHARED_IRQ_HANDLER_HIGHEST_ORDER_PRIORITY);
        g_wl_irq_hooked = true;
    }
}

uint64_t rosc_last_wl_irq_raw_us(void) {
    uint32_t save = save_and_disable_interrupts();
    uint64_t ts = g_last_wl_irq_raw_us;
    restore_interrupts(save);
    return ts;
}

static void advance_monotonic_locked(uint64_t now_raw) {
    if (now_raw > g_anchor_raw_us) {
        uint64_t delta_raw = now_raw - g_anchor_raw_us;
        g_anchor_true_us_q16 += mul_raw_by_q28_to_q16(delta_raw, g_scale_q28);
        g_anchor_raw_us = now_raw;
    }
}

uint64_t rosc_disciplined_us(void) {
    uint32_t save = save_and_disable_interrupts();
    uint64_t now_raw = time_us_64();
    advance_monotonic_locked(now_raw);
    uint64_t true_us = g_anchor_true_us_q16 >> 16;
    restore_interrupts(save);
    return true_us;
}

uint64_t rosc_true_us_to_raw_delta(uint64_t true_us) {
    uint32_t save = save_and_disable_interrupts();
    uint64_t scale = g_scale_q28;
    restore_interrupts(save);
    if (scale == 0 || true_us > (1ull << 35)) return true_us;
    uint64_t num = (true_us << SCALE_SHIFT) + (scale >> 1);
    return num / scale;
}

void rosc_ble_reset_lock(uint16_t conn_interval_units) {
    uint32_t save = save_and_disable_interrupts();
    g_conn_interval_units = conn_interval_units;
    g_have_ble_anchor = false;
    g_last_ble_pkt_raw_us = 0;
    restore_interrupts(save);
}

void rosc_ble_on_completed_packet(uint64_t edge_raw_us, uint64_t poll_delay_us, uint16_t conn_interval_units) {
    if (conn_interval_units < 6u || conn_interval_units > 3200u) {
        return;
    }
    if (poll_delay_us > 1500ull) {
        return;
    }

    uint32_t conn_us = (uint32_t)conn_interval_units * 1250u;

    uint32_t save = save_and_disable_interrupts();
    if (g_conn_interval_units != conn_interval_units) {
        g_conn_interval_units = conn_interval_units;
        g_have_ble_anchor = false;
    }

    if (!g_have_ble_anchor) {
        g_last_ble_pkt_raw_us = edge_raw_us;
        g_have_ble_anchor = true;
        restore_interrupts(save);
        return;
    }

    if (edge_raw_us <= g_last_ble_pkt_raw_us) {
        restore_interrupts(save);
        return;
    }

    uint64_t delta_raw = edge_raw_us - g_last_ble_pkt_raw_us;
    if (delta_raw < 25000ull) {
        restore_interrupts(save);
        return;
    }
    g_last_ble_pkt_raw_us = edge_raw_us;

    if (delta_raw > 5000000ull) {
        restore_interrupts(save);
        return;
    }

    uint64_t est_true_us = mul_u64_q28(delta_raw, g_scale_q28);
    uint64_t k = (est_true_us + (conn_us / 2u)) / conn_us;
    if (k == 0) {
        restore_interrupts(save);
        return;
    }

    uint64_t exact_true_us = k * (uint64_t)conn_us;
    uint64_t resid_us = (est_true_us > exact_true_us)
                            ? (est_true_us - exact_true_us)
                            : (exact_true_us - est_true_us);

    // Require tight snap to an integer multiple K of T_conn (< 0.30 * T_conn).
    if (resid_us * 10ull > (uint64_t)conn_us * 3ull) {
        restore_interrupts(save);
        return;
    }

    uint64_t inst_scale_q28 = ((exact_true_us << SCALE_SHIFT) + (delta_raw >> 1)) / delta_raw;

    const uint64_t min_scale = (SCALE_ONE * 4ull) / 5ull;
    const uint64_t max_scale = (SCALE_ONE * 6ull) / 5ull;
    if (inst_scale_q28 < min_scale || inst_scale_q28 > max_scale) {
        restore_interrupts(save);
        return;
    }

    uint64_t now_raw = time_us_64();
    advance_monotonic_locked(now_raw);

    if (g_ble_sync_count < 4u) {
        g_scale_q28 = (g_scale_q28 + inst_scale_q28) >> 1;
    } else {
        g_scale_q28 = g_scale_q28 - (g_scale_q28 >> 3) + (inst_scale_q28 >> 3);
    }
    g_ble_sync_count++;
    uint64_t new_scale = g_scale_q28;
    restore_interrupts(save);

    uint32_t live_hz = current_disciplined_rosc_hz(new_scale);
    uint32_t diff_hz = (live_hz > g_last_uart_rosc_hz)
                           ? (live_hz - g_last_uart_rosc_hz)
                           : (g_last_uart_rosc_hz - live_hz);
    if (diff_hz * 64u > g_last_uart_rosc_hz) {
        clock_configure_undivided(clk_peri, 0, CLOCKS_CLK_PERI_CTRL_AUXSRC_VALUE_CLK_SYS, live_hz);
        uart_set_baudrate(uart0, 115200u);
        g_last_uart_rosc_hz = live_hz;
    }
}

void rosc_get_status(rosc_clock_status_t *out) {
    uint32_t save = save_and_disable_interrupts();
    uint64_t scale = g_scale_q28;
    uint16_t conn_units = g_conn_interval_units;
    uint32_t syncs = g_ble_sync_count;
    restore_interrupts(save);

    out->boot_rosc_hz        = g_boot_rosc_hz;
    out->disciplined_rosc_hz = current_disciplined_rosc_hz(scale);
    out->cycles_per_us       = g_cycles_per_us;
    out->scale_q28           = scale;
    int64_t delta_q28        = (int64_t)scale - (int64_t)SCALE_ONE;
    out->scale_ppm           = (int32_t)((delta_q28 * 1000000ll) >> SCALE_SHIFT);
    out->conn_interval_us    = (uint32_t)conn_units * 1250u;
    out->ble_sync_count      = syncs;
    out->ble_locked          = (syncs >= 2u && conn_units > 0u);
}

// Override Pico SDK weak runtime_init_clocks():
// Skips dead 12 MHz XOSC & PLLs outright, runs on clean ROSC (DIV=1, LFSR off),
// calibrates at boot against RP2350's 32.768 kHz LPOSC via FC0, and clocks all
// peripheral domains (including clk_usb & clk_hstx) so peripheral resets release.
void runtime_init_clocks(void) {
    clocks_hw->resus.ctrl = 0;

    xosc_hw->ctrl = (xosc_hw->ctrl & ~XOSC_CTRL_ENABLE_BITS) |
                    (XOSC_CTRL_ENABLE_VALUE_DISABLE << XOSC_CTRL_ENABLE_LSB);

    rosc_hw->freqa = (ROSC_FREQA_PASSWD_VALUE_PASS << ROSC_FREQA_PASSWD_LSB);
    rosc_hw->freqb = (ROSC_FREQB_PASSWD_VALUE_PASS << ROSC_FREQB_PASSWD_LSB);
    rosc_hw->div   = ROSC_DIV_VALUE_PASS | 1u;
    rosc_hw->ctrl  = (ROSC_CTRL_ENABLE_VALUE_ENABLE << ROSC_CTRL_ENABLE_LSB) |
                     (ROSC_CTRL_FREQ_RANGE_VALUE_MEDIUM << ROSC_CTRL_FREQ_RANGE_LSB);

    clock_configure_undivided(clk_sys,
                              CLOCKS_CLK_SYS_CTRL_SRC_VALUE_CLKSRC_CLK_SYS_AUX,
                              CLOCKS_CLK_SYS_CTRL_AUXSRC_VALUE_ROSC_CLKSRC,
                              48000000u);

    clock_configure_undivided(clk_ref,
                              CLOCKS_CLK_REF_CTRL_SRC_VALUE_LPOSC_CLKSRC,
                              0,
                              32768u);

    fc_hw_t *fc = &clocks_hw->fc0;
    while (fc->status & CLOCKS_FC0_STATUS_RUNNING_BITS) {
        tight_loop_contents();
    }
    fc->ref_khz  = 32u;
    fc->interval = 15u;
    fc->min_khz  = 0u;
    fc->max_khz  = 0x1ffffffu;
    fc->src      = CLOCKS_FC0_SRC_VALUE_ROSC_CLKSRC_PH;
    while (!(fc->status & CLOCKS_FC0_STATUS_DONE_BITS)) {
        tight_loop_contents();
    }
    uint32_t rosc_hz = fc->result * 32u;
    fc->src = CLOCKS_FC0_SRC_VALUE_NULL;

    if (rosc_hz < 12000000u || rosc_hz > 160000000u) {
        rosc_hz = 48000000u;
    }

    uint32_t div_ref = (rosc_hz + 11999999u) / 12000000u;
    if (div_ref < 1u) div_ref = 1u;

    uint32_t div_48m = (rosc_hz + 47999999u) / 48000000u;
    if (div_48m < 1u) div_48m = 1u;

    // Pre-apply integer dividers before switching clock muxes so clk_ref (<= 12 MHz for
    // OTP guarded reads & tick generators), clk_usb, and clk_adc never spike above spec.
    clocks_hw->clk[clk_ref].div = div_ref << CLOCKS_CLK_REF_DIV_INT_LSB;
    clocks_hw->clk[clk_usb].div = div_48m << CLOCKS_CLK_USB_DIV_INT_LSB;
    clocks_hw->clk[clk_adc].div = div_48m << CLOCKS_CLK_ADC_DIV_INT_LSB;

    clock_configure_int_divider(clk_ref,
                                CLOCKS_CLK_REF_CTRL_SRC_VALUE_ROSC_CLKSRC_PH,
                                0,
                                rosc_hz,
                                div_ref);

    clock_configure_undivided(clk_sys,
                              CLOCKS_CLK_SYS_CTRL_SRC_VALUE_CLKSRC_CLK_SYS_AUX,
                              CLOCKS_CLK_SYS_CTRL_AUXSRC_VALUE_ROSC_CLKSRC,
                              rosc_hz);

    clock_configure_undivided(clk_peri,
                              0,
                              CLOCKS_CLK_PERI_CTRL_AUXSRC_VALUE_CLK_SYS,
                              rosc_hz);

    clock_configure_int_divider(clk_usb,
                                0,
                                CLOCKS_CLK_USB_CTRL_AUXSRC_VALUE_ROSC_CLKSRC_PH,
                                rosc_hz,
                                div_48m);

    clock_configure_undivided(clk_hstx,
                              0,
                              CLOCKS_CLK_HSTX_CTRL_AUXSRC_VALUE_CLK_SYS,
                              rosc_hz);

    clock_configure_int_divider(clk_adc,
                                0,
                                CLOCKS_CLK_ADC_CTRL_AUXSRC_VALUE_ROSC_CLKSRC_PH,
                                rosc_hz,
                                div_48m);

    uint32_t ref_hz_denom = div_ref * 1000000u;
    uint32_t cycles_per_us = (rosc_hz + (ref_hz_denom / 2u)) / ref_hz_denom;
    if (cycles_per_us < 1u) cycles_per_us = 1u;
    for (int i = 0; i < (int)TICK_COUNT; ++i) {
        tick_start((tick_gen_num_t)i, cycles_per_us);
    }

    uint64_t rosc_cycles_per_raw_tick = (uint64_t)div_ref * (uint64_t)cycles_per_us;
    g_boot_rosc_hz      = rosc_hz;
    g_last_uart_rosc_hz = rosc_hz;
    g_div_ref           = div_ref;
    g_cycles_per_us     = cycles_per_us;
    g_scale_q28         = ((rosc_cycles_per_raw_tick * 1000000ull) << SCALE_SHIFT) / rosc_hz;
}
