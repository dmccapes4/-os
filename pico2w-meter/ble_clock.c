#include "ble_clock.h"

#include <stdio.h>
#include <string.h>
#include "pico/async_context.h"
#include "pico/cyw43_arch.h"
#include "pico/time.h"
#include "btstack.h"
#include "pico_meter_gatt.h"
#include "rosc_clocks.h"

#define METER_VALUE_HANDLE \
    ATT_CHARACTERISTIC_00007051_0000_1000_8000_00805F9B34FB_01_VALUE_HANDLE
#define METER_CCCD_HANDLE \
    ATT_CHARACTERISTIC_00007051_0000_1000_8000_00805F9B34FB_01_CLIENT_CONFIGURATION_HANDLE
#define CLOCK_VALUE_HANDLE \
    ATT_CHARACTERISTIC_00007052_0000_1000_8000_00805F9B34FB_01_VALUE_HANDLE
#define CMD_WRITE_HANDLE \
    ATT_CHARACTERISTIC_00007053_0000_1000_8000_00805F9B34FB_01_VALUE_HANDLE

static uint8_t adv_data[] = {
    0x02, BLUETOOTH_DATA_TYPE_FLAGS, 0x06,
    0x03, BLUETOOTH_DATA_TYPE_COMPLETE_LIST_OF_16_BIT_SERVICE_CLASS_UUIDS, 0x50, 0x70,
    0x0d, BLUETOOTH_DATA_TYPE_COMPLETE_LOCAL_NAME,
    'P', 'i', 'c', 'o', '2', 'W', '-', 'M', 'e', 't', 'e', 'r'
};

static btstack_packet_callback_registration_t hci_cb_reg;
static volatile hci_con_handle_t g_con_handle = HCI_CON_HANDLE_INVALID;
static uint16_t g_conn_interval_units = 0;
static bool g_notify_enabled = false;
static bool g_notify_pending = false;

static ble_command_cb_t g_cmd_cb = NULL;
static char g_latest_meter[192] = "{\"status\":\"booting\"}\n";
static uint64_t g_next_pullin_raw_us = 0;

static void request_notify_locked(void) {
    if (g_con_handle != HCI_CON_HANDLE_INVALID && g_notify_enabled && !g_notify_pending) {
        g_notify_pending = true;
        att_server_request_can_send_now_event(g_con_handle);
    }
}

static uint16_t att_read_cb(hci_con_handle_t con_handle, uint16_t att_handle,
                            uint16_t offset, uint8_t *buffer, uint16_t buffer_size) {
    (void)con_handle;
    if (att_handle == METER_VALUE_HANDLE) {
        return att_read_callback_handle_blob((const uint8_t *)g_latest_meter,
                                             (uint16_t)strlen(g_latest_meter),
                                             offset, buffer, buffer_size);
    }
    if (att_handle == CLOCK_VALUE_HANDLE) {
        rosc_clock_status_t st;
        rosc_get_status(&st);
        char clk_json[192];
        int n = snprintf(clk_json, sizeof(clk_json),
                         "{\"boot_hz\":%lu,\"rosc_hz\":%lu,\"scale_ppm\":%ld,"
                         "\"conn_us\":%lu,\"syncs\":%lu,\"locked\":%s}\n",
                         (unsigned long)st.boot_rosc_hz,
                         (unsigned long)st.disciplined_rosc_hz,
                         (long)st.scale_ppm,
                         (unsigned long)st.conn_interval_us,
                         (unsigned long)st.ble_sync_count,
                         st.ble_locked ? "true" : "false");
        if (n < 0) n = 0;
        return att_read_callback_handle_blob((const uint8_t *)clk_json,
                                             (uint16_t)n, offset, buffer, buffer_size);
    }
    return 0;
}

static int att_write_cb(hci_con_handle_t con_handle, uint16_t att_handle,
                        uint16_t transaction_mode, uint16_t offset,
                        uint8_t *buffer, uint16_t buffer_size) {
    (void)transaction_mode;
    if (att_handle == METER_CCCD_HANDLE && buffer_size >= 2u) {
        uint16_t cfg = little_endian_read_16(buffer, 0);
        g_notify_enabled = (cfg == GATT_CLIENT_CHARACTERISTICS_CONFIGURATION_NOTIFICATION);
        g_con_handle = con_handle;
        if (g_notify_enabled) {
            g_next_pullin_raw_us = time_us_64() + 100000ull;
            request_notify_locked();
        }
        return 0;
    }
    if (att_handle == CMD_WRITE_HANDLE && offset == 0 && buffer_size > 0 && g_cmd_cb) {
        char cmd[48];
        size_t len = (buffer_size < sizeof(cmd) - 1u) ? buffer_size : (sizeof(cmd) - 1u);
        memcpy(cmd, buffer, len);
        while (len > 0 && (cmd[len - 1] == '\n' || cmd[len - 1] == '\r' || cmd[len - 1] == ' ')) {
            --len;
        }
        cmd[len] = '\0';
        char reply[192] = {0};
        g_cmd_cb(cmd, reply, sizeof(reply));
        if (reply[0]) {
            snprintf(g_latest_meter, sizeof(g_latest_meter), "%s", reply);
            request_notify_locked();
        }
    }
    return 0;
}

static void on_le_connected(hci_con_handle_t handle, uint16_t interval_units) {
    g_con_handle = handle;
    g_conn_interval_units = interval_units;
    g_notify_enabled = false;
    g_notify_pending = false;
    rosc_ble_reset_lock(interval_units);

    // Request deterministic 50.00 ms (40 * 1.25 ms) connection interval, 0 peripheral latency.
    gap_request_connection_parameter_update(handle, 40u, 40u, 0u, 400u);
}

static void packet_handler(uint8_t packet_type, uint16_t channel, uint8_t *packet, uint16_t size) {
    (void)channel;
    if (packet_type != HCI_EVENT_PACKET || size < 2u) return;

    uint8_t event_type = hci_event_packet_get_type(packet);
    switch (event_type) {
        case BTSTACK_EVENT_STATE:
            if (btstack_event_state_get_state(packet) == HCI_STATE_WORKING) {
                bd_addr_t null_addr = {0};
                gap_advertisements_set_params(160u, 160u, 0u, 0u, null_addr, 0x07u, 0x00u);
                gap_advertisements_set_data((uint8_t)sizeof(adv_data), adv_data);
                gap_advertisements_enable(1);
            }
            break;

        case HCI_EVENT_LE_META: {
            uint8_t sub = hci_event_le_meta_get_subevent_code(packet);
            if (sub == HCI_SUBEVENT_LE_CONNECTION_COMPLETE) {
                if (hci_subevent_le_connection_complete_get_status(packet) == ERROR_CODE_SUCCESS) {
                    on_le_connected(
                        hci_subevent_le_connection_complete_get_connection_handle(packet),
                        hci_subevent_le_connection_complete_get_conn_interval(packet));
                }
            } else if (sub == HCI_SUBEVENT_LE_ENHANCED_CONNECTION_COMPLETE_V1) {
                if (hci_subevent_le_enhanced_connection_complete_v1_get_status(packet) == ERROR_CODE_SUCCESS) {
                    on_le_connected(
                        hci_subevent_le_enhanced_connection_complete_v1_get_connection_handle(packet),
                        hci_subevent_le_enhanced_connection_complete_v1_get_conn_interval(packet));
                }
            } else if (sub == HCI_SUBEVENT_LE_ENHANCED_CONNECTION_COMPLETE_V2) {
                if (hci_subevent_le_enhanced_connection_complete_v2_get_status(packet) == ERROR_CODE_SUCCESS) {
                    on_le_connected(
                        hci_subevent_le_enhanced_connection_complete_v2_get_connection_handle(packet),
                        hci_subevent_le_enhanced_connection_complete_v2_get_conn_interval(packet));
                }
            } else if (sub == HCI_SUBEVENT_LE_CONNECTION_UPDATE_COMPLETE) {
                if (hci_subevent_le_connection_update_complete_get_status(packet) == ERROR_CODE_SUCCESS) {
                    g_conn_interval_units =
                        hci_subevent_le_connection_update_complete_get_conn_interval(packet);
                    rosc_ble_reset_lock(g_conn_interval_units);
                }
            }
            break;
        }

        case HCI_EVENT_DISCONNECTION_COMPLETE:
            g_con_handle = HCI_CON_HANDLE_INVALID;
            g_conn_interval_units = 0;
            g_notify_enabled = false;
            g_notify_pending = false;
            rosc_ble_reset_lock(0);
            gap_advertisements_enable(1);
            break;

        case HCI_EVENT_NUMBER_OF_COMPLETED_PACKETS: {
            if (g_con_handle != HCI_CON_HANDLE_INVALID && g_conn_interval_units > 0 && size >= 7u) {
                uint64_t now_raw = time_us_64();
                uint64_t irq_raw = rosc_last_wl_irq_raw_us();
                uint64_t edge_raw = now_raw;
                uint64_t poll_delay_us = 0;
                if (irq_raw > 0 && now_raw >= irq_raw) {
                    poll_delay_us = now_raw - irq_raw;
                    edge_raw = irq_raw;
                }
                rosc_ble_on_completed_packet(edge_raw, poll_delay_us, g_conn_interval_units);
            }
            break;
        }

        case ATT_EVENT_CAN_SEND_NOW:
            g_notify_pending = false;
            if (g_con_handle != HCI_CON_HANDLE_INVALID && g_notify_enabled) {
                uint16_t mtu = att_server_get_mtu(g_con_handle);
                uint16_t max_payload = (mtu > 3u) ? (uint16_t)(mtu - 3u) : 20u;
                uint16_t len = (uint16_t)strlen(g_latest_meter);
                if (len > max_payload) len = max_payload;
                att_server_notify(g_con_handle, METER_VALUE_HANDLE,
                                  (const uint8_t *)g_latest_meter, len);
            }
            break;

        default:
            break;
    }
}

void ble_clock_init(ble_command_cb_t cmd_cb) {
    g_cmd_cb = cmd_cb;
    rosc_clock_attach_wl_irq_timestamp();

    async_context_t *ctx = cyw43_arch_async_context();
    async_context_acquire_lock_blocking(ctx);

    l2cap_init();
    sm_init();
    att_server_init(profile_data, att_read_cb, att_write_cb);

    hci_cb_reg.callback = &packet_handler;
    hci_add_event_handler(&hci_cb_reg);
    att_server_register_packet_handler(&packet_handler);

    hci_power_control(HCI_POWER_ON);

    async_context_release_lock(ctx);
}

void ble_clock_poll(void) {
    if (g_con_handle == HCI_CON_HANDLE_INVALID) return;

    rosc_clock_status_t st;
    rosc_get_status(&st);
    if (st.ble_sync_count < 8u) {
        uint64_t now_raw = time_us_64();
        if (now_raw >= g_next_pullin_raw_us) {
            g_next_pullin_raw_us = now_raw + rosc_true_us_to_raw_delta(200000ull);
            async_context_t *ctx = cyw43_arch_async_context();
            async_context_acquire_lock_blocking(ctx);
            request_notify_locked();
            async_context_release_lock(ctx);
        }
    }
}

void ble_clock_publish_meter(const char *meter_json) {
    async_context_t *ctx = cyw43_arch_async_context();
    async_context_acquire_lock_blocking(ctx);
    if (meter_json) {
        snprintf(g_latest_meter, sizeof(g_latest_meter), "%s", meter_json);
    }
    request_notify_locked();
    async_context_release_lock(ctx);
}

bool ble_clock_is_connected(void) {
    return g_con_handle != HCI_CON_HANDLE_INVALID;
}
