#pragma once

#include <stdbool.h>
#include <stddef.h>

typedef void (*ble_command_cb_t)(const char *cmd, char *reply, size_t reply_cap);

void ble_clock_init(ble_command_cb_t cmd_cb);
void ble_clock_poll(void);
void ble_clock_publish_meter(const char *meter_json);
bool ble_clock_is_connected(void);
