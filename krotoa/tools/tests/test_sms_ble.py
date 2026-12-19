#!/usr/bin/env python3
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import unittest


PROGRAM = Path(__file__).resolve().parents[2] / "network-rootfs/usr/local/sbin/krotoa-sms-ble"
loader = importlib.machinery.SourceFileLoader("krotoa_sms_ble", str(PROGRAM))
spec = importlib.util.spec_from_loader(loader.name, loader)
module = importlib.util.module_from_spec(spec)
loader.exec_module(module)


class SmsBleTests(unittest.TestCase):
    def test_received_list_excludes_sent_messages(self):
        listing = """/org/freedesktop/ModemManager1/SMS/7 (received)
/org/freedesktop/ModemManager1/SMS/8 (sent)
/org/freedesktop/ModemManager1/SMS/12 (received)
"""
        self.assertEqual(module.parse_sms_list(listing), ["7", "12"])

    def test_keyvalue_parses_sms_fields(self):
        values = module.parse_keyvalue("""sms.content.number : '+17075550123'
sms.content.text : 'hey'
sms.properties.state : 'received'
""")
        self.assertEqual(module.ending(values, ".number"), "+17075550123")
        self.assertEqual(module.ending(values, ".text"), "hey")
        self.assertEqual(module.ending(values, ".state"), "received")

    def test_configuration_normalizes_trigger_and_address(self):
        old = os.environ.copy()
        try:
            os.environ.update({
                "BLE_ADDRESS": "b8:27:eb:0b:38:78",
                "SMS_TRIGGER": " HeY ",
                "SMS_REPLY": "sup",
            })
            config = module.configuration()
        finally:
            os.environ.clear()
            os.environ.update(old)
        self.assertEqual(config["address"], "B8:27:EB:0B:38:78")
        self.assertEqual(config["trigger"], "hey")

    def test_configuration_requires_specific_peer(self):
        old = os.environ.copy()
        try:
            os.environ["BLE_ADDRESS"] = ""
            with self.assertRaises(ValueError):
                module.configuration()
        finally:
            os.environ.clear()
            os.environ.update(old)


if __name__ == "__main__":
    unittest.main()

