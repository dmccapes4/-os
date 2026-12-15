"""Unit tests for BlueZ BLE parsing, throttle bitmask decoding, and system helpers."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

MENU_DIR = Path(__file__).resolve().parents[1] / "menu"
if str(MENU_DIR) not in sys.path:
    sys.path.insert(0, str(MENU_DIR))

from system_ops import (  # noqa: E402
    decode_throttle_flags,
    merge_ble_Inventory,
    parse_bt_device_lines,
    strip_ansi,
)


class TestBleConnection(unittest.TestCase):
    def test_zero_exit_without_connected_state_is_not_success(self):
        import system_ops
        replies = [SimpleNamespace(returncode=0, stdout='', stderr=''),
                   SimpleNamespace(returncode=0, stdout='', stderr=''),
                   SimpleNamespace(returncode=0, stdout='Connected: no', stderr='')]
        device = system_ops.BleDevice('AA:BB:CC:DD:EE:FF', 'Keyboard', paired=True)
        with patch.object(system_ops, 'ensure_bt_powered'), patch.object(system_ops.Path, 'exists', return_value=False), patch.object(system_ops, '_btctl', side_effect=replies):
            self.assertIn('Not connected', system_ops.pair_and_connect_ble(device))


class TestBleParsing(unittest.TestCase):
    def test_ansi_codes_and_device_lines_parse_cleanly(self) -> None:
        sample = (
            "\x01\x1b[0;92m\x02NEW\x01\x1b[0m\x02 Device 44:67:55:16:4E:5B Keychron K7\n"
            "Device 40:03:23:5A:D5:DB 40-03-23-5A-D5-DB\n"
            "Device aa:bb:cc:dd:ee:ff   Field Sensor  \n"
        )
        self.assertNotIn("\x1b", strip_ansi(sample))
        parsed = parse_bt_device_lines(sample)
        self.assertEqual(parsed["40:03:23:5A:D5:DB"], "40-03-23-5A-D5-DB")
        self.assertEqual(parsed["AA:BB:CC:DD:EE:FF"], "Field Sensor")

    def test_merge_ble_inventory_orders_connected_then_paired_then_named(self) -> None:
        all_txt = (
            "Device 40:03:23:5A:D5:DB 40-03-23-5A-D5-DB\n"
            "Device 11:22:33:44:55:66 Pixel Tether\n"
            "Device AA:BB:CC:DD:EE:FF BLE Key\n"
        )
        paired_txt = "Device 11:22:33:44:55:66 Pixel Tether\nDevice AA:BB:CC:DD:EE:FF BLE Key\n"
        conn_txt = "Device AA:BB:CC:DD:EE:FF BLE Key\n"
        trust_txt = paired_txt

        merged = merge_ble_Inventory(all_txt, paired_txt, conn_txt, trust_txt)
        self.assertEqual([d.mac for d in merged], [
            "AA:BB:CC:DD:EE:FF",
            "11:22:33:44:55:66",
            "40:03:23:5A:D5:DB",
        ])
        self.assertEqual(merged[0].status_tag(), "connected")
        self.assertEqual(merged[1].status_tag(), "paired")
        self.assertEqual(merged[2].status_tag(), "nearby")


class TestThrottleDecoding(unittest.TestCase):
    def test_clean_zero_bitmask(self) -> None:
        sev, desc = decode_throttle_flags("throttled=0x0\n")
        self.assertEqual(sev, "ok")
        self.assertIn("0x0", desc)

    def test_active_undervolt_is_critical(self) -> None:
        sev, desc = decode_throttle_flags("throttled=0x50005")
        self.assertEqual(sev, "crit")
        self.assertIn("UNDERVOLT", desc)
        self.assertIn("THROTTLED", desc)

    def test_historical_only_is_warning(self) -> None:
        sev, desc = decode_throttle_flags("throttled=0x50000")
        self.assertEqual(sev, "warn")
        self.assertIn("past-undervolt", desc)


if __name__ == "__main__":
    unittest.main()
