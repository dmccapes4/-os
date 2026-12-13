"""Adelaine radio_deck scan parse + option pages."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

PAD_DIR = Path(__file__).resolve().parents[1] / "pad"
if str(PAD_DIR) not in sys.path:
    sys.path.insert(0, str(PAD_DIR))

from radio_deck import (  # noqa: E402
    HOME_SSID,
    HOTSPOT_SSID,
    _http_timeout_for,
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
        self.assertEqual(opts[4].action, "noop")
        self.assertFalse(opts[4].enabled)
        self.assertEqual(opts[4].title, "OtherAP")

    def test_http_timeouts_keep_gadget_responsive(self) -> None:
        self.assertLessEqual(_http_timeout_for("status"), 6.0)
        self.assertLessEqual(_http_timeout_for("net-status"), 6.0)
        self.assertLessEqual(_http_timeout_for("scan"), 35.0)
        self.assertGreaterEqual(_http_timeout_for("connect-home"), 60.0)


if __name__ == "__main__":
    unittest.main()
