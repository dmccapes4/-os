"""Exercise profile selection and rejection without touching a live network."""
import importlib.machinery
import importlib.util
from pathlib import Path
import unittest

loader = importlib.machinery.SourceFileLoader("gadget_wifi", str(Path(__file__).with_name("gadget-wifi")))
spec = importlib.util.spec_from_loader(loader.name, loader)
wifi = importlib.util.module_from_spec(spec)
loader.exec_module(wifi)


class FakeWifi(wifi.Supplicant):
    def __init__(self):
        self.commands = []

    def profiles(self):
        return [{"id": "7", "ssid": "Saved network", "flags": ""}]

    def request(self, command):
        self.commands.append(command)
        return "OK"


class WifiTests(unittest.TestCase):
    def test_saved_network_reuses_credentials(self):
        client = FakeWifi()
        client.join({"ssid": "Saved network"})
        self.assertEqual(client.commands, ["SELECT_NETWORK 7"])

    def test_invalid_new_password_never_changes_networks(self):
        client = FakeWifi()
        with self.assertRaises(ValueError):
            client.join({"ssid": "New network", "flags": "[WPA2-PSK-CCMP]", "password": "short"})
        self.assertEqual(client.commands, [])

    def test_ssid_limit_is_bytes(self):
        client = FakeWifi()
        with self.assertRaises(ValueError):
            client.join({"ssid": "α" * 17})
        self.assertEqual(client.commands, [])

    def test_enterprise_credentials_are_not_mistaken_for_personal_psk(self):
        client = FakeWifi()
        with self.assertRaises(ValueError):
            client.join({"ssid": "Enterprise", "flags": "[WPA2-EAP-CCMP]", "password": "example123"})
        self.assertEqual(client.commands, [])

    def test_scan_decodes_escaped_utf8_ssids(self):
        self.assertEqual(wifi.ssid_text(r"caf\xc3\xa9"), "café")


if __name__ == "__main__":
    unittest.main()
