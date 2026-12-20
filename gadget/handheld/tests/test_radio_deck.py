"""Adelaine radio_deck scan parse + option pages."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest
from unittest.mock import patch, Mock

PAD_DIR = Path(__file__).resolve().parents[1] / "pad"
if str(PAD_DIR) not in sys.path:
    sys.path.insert(0, str(PAD_DIR))

from radio_deck import (  # noqa: E402
    HOME_SSID,
    HOTSPOT_SSID,
    _ssh_control,
    RadioState,
    build_radio_options,
    parse_scan_payload,
)


class TestRadioDeck(unittest.TestCase):
    def test_parse_scan_payload(self) -> None:
        seen = parse_scan_payload("ok scan Breakdown:-55 Krotoa:-72 Guest_Net:-80")
        self.assertEqual(seen["Breakdown"], -55)
        self.assertEqual(seen["Krotoa"], -72)
        self.assertEqual(seen["Guest Net"], -80)

    def test_parse_scan_with_chatter(self) -> None:
        text = "Connecting…\nok scan Breakdown:-48\n"
        self.assertEqual(parse_scan_payload(text)["Breakdown"], -48)

    def test_build_options_order_and_extras(self) -> None:
        opts = build_radio_options({HOME_SSID: -50, "OtherAP": -90})
        self.assertEqual([o.action for o in opts[:4]], ["home", "hotspot", "disconnect", "rescan"])
        self.assertIn("-50 dBm", opts[0].detail)
        self.assertIn("not seen", opts[1].detail)
        self.assertEqual(opts[-1].action, "noop")
        self.assertFalse(opts[-1].enabled)
        self.assertEqual(opts[-1].title, "OtherAP")

    def test_device_pages_map_face_keys_without_changing_network_page(self):
        state = RadioState(options=build_radio_options({}), page=1)
        self.assertEqual(state.option_for_face('A').action, 'screen-toggle')
        self.assertEqual(state.option_for_face('B').action, 'grafo-connect')
        self.assertEqual(state.option_for_face('X').action, 'camera-start')
        self.assertEqual(state.option_for_face('Y').action, 'camera-stop')
        state.page = 2
        self.assertEqual(state.option_for_face('A').action, 'camera-interval 1')

    def test_ssh_interval_is_separate_validated_argument(self):
        with patch('radio_deck.subprocess.run', return_value=Mock(stdout='ok interval 5s')) as run:
            _ssh_control('10.0.0.241', 'camera-interval 5')
            self.assertEqual(run.call_args.args[0][-2:], ['camera-interval', '5'])
            with self.assertRaises(ValueError):
                _ssh_control('10.0.0.241', 'camera-interval 5;reboot')
            self.assertEqual(run.call_count, 1)


if __name__ == "__main__":
    unittest.main()
