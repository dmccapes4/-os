"""Exercise call/SMS commands without contacting a recipient."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).parent


class PhoneTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        fake = self.root / "mmcli"
        fake.write_text('''#!/usr/bin/python3
import os, sys
from pathlib import Path
a = sys.argv[1:]
with open(os.environ["LOG"], "a") as f:
    f.write(repr(a) + "\\n")
if a == ["-L"]:
    print("/org/freedesktop/ModemManager1/Modem/0")
elif "-K" in a:
    print("modem.generic.state : " + os.environ.get("STATE", "registered"))
elif any(x.startswith("--voice-create-call=") for x in a):
    print("Successfully created /org/freedesktop/ModemManager1/Call/7")
elif any(x.startswith("--messaging-create-sms=") for x in a):
    p = Path(next(x.split("=", 1)[1] for x in a if x.startswith("--messaging-create-sms-with-text=")))
    Path(os.environ["MESSAGE"]).write_bytes(p.read_bytes())
    Path(os.environ["TMP_PATH"]).write_text(str(p))
    print("Successfully created /org/freedesktop/ModemManager1/SMS/8")
''')
        fake.chmod(0o755)
        self.env = dict(os.environ, MMCLI=str(fake), LOG=str(self.root / "log"),
                        MESSAGE=str(self.root / "message"), TMP_PATH=str(self.root / "tmp_path"))

    def run_phone(self, *args, text=""):
        return subprocess.run(["sh", str(HERE / "reef-phone"), *args], env=self.env,
                              input=text, text=True, capture_output=True, timeout=5)

    def test_invalid_number_never_contacts_modem(self):
        for number in ("", "*123#", "+123;touch /tmp/no", "1", "1234567890123456"):
            result = self.run_phone("phone", number)
            self.assertEqual(result.returncode, 2, result.stderr)
        self.assertFalse((self.root / "log").exists())

    def test_unregistered_does_not_create_call_or_sms(self):
        self.env["STATE"] = "enabled"
        for action in ("phone", "sms"):
            result = self.run_phone(action, "+15551234567", text="do not send\n")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("carrier registration", result.stderr)
        self.assertNotIn("create-", (self.root / "log").read_text())

    def test_call_starts_returned_object(self):
        result = self.run_phone("phone", "+15551234567")
        self.assertEqual(result.returncode, 0, result.stderr)
        log = (self.root / "log").read_text()
        self.assertIn("number=+15551234567", log)
        self.assertIn("['-o', '/org/freedesktop/ModemManager1/Call/7', '--start']", log)

    def test_sms_preserves_punctuation_and_cleans_tempfile(self):
        message = "Poetry, 'words', \\backslash and + signs!"
        result = self.run_phone("sms", "+15551234567", text=message + "\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "message").read_text(), message)
        self.assertFalse(Path((self.root / "tmp_path").read_text()).exists())
        self.assertIn("['-s', '/org/freedesktop/ModemManager1/SMS/8', '--send']", (self.root / "log").read_text())

    def test_empty_sms_not_sent(self):
        result = self.run_phone("sms", "+15551234567", text="\n")
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("create-", (self.root / "log").read_text())

    def test_make_argument_and_missing_number(self):
        result = subprocess.run(["make", "-sn", "-C", str(HERE), "phone", "+15551234567"], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("reef-phone phone '+15551234567'", result.stdout)
        result = subprocess.run(["make", "-sn", "-C", str(HERE), "sms"], text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Usage:", result.stderr)


if __name__ == "__main__":
    unittest.main()
