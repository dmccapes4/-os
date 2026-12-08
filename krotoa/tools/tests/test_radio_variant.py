"""Reject ambiguous or damaged hardware records rather than guessing RF wiring."""
import importlib.util
from pathlib import Path
import struct
import unittest

source = Path(__file__).resolve().parents[2] / 'network-rootfs/usr/local/libexec/krotoa/publish_radio_variant.py'
spec = importlib.util.spec_from_file_location('publish_radio_variant', source)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def record(name, value):
    payload = value.encode() + b'\0'
    return (name.encode().ljust(32, b'\0') + struct.pack('>I', len(payload))
            + b'\0' * 8 + payload + b'\0' * (-len(payload) % 4))


class RadioVariant(unittest.TestCase):
    def test_both_recorded_variants(self):
        for value in ('RET', 'ATT'):
            data = record('radio/.range', 'ATT,RET') + record('radio', value)
            self.assertEqual(module.radio_variant(data + b'\0' * 100), value)

    def test_unrelated_records_and_padding(self):
        data = record('radio/.auto', 'key=hwid;index=2;map=1:ATT,2:RET')
        data += record('radio', 'RET') + record('radio/.range', 'ATT,RET')
        self.assertEqual(module.radio_variant(data), 'RET')

    def test_missing_or_out_of_range(self):
        for data in (b'', record('radio', 'RET'), record('radio/.range', 'ATT') + record('radio', 'RET'),
                     record('radio/.range', 'OTHER') + record('radio', 'OTHER')):
            with self.assertRaises(ValueError):
                module.radio_variant(data)

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            module.radio_variant(record('radio', 'RET') + record('radio', 'ATT'))

    def test_truncated(self):
        with self.assertRaises(ValueError):
            module.radio_variant(record('radio', 'RET')[:-2])

    def test_oversized(self):
        with self.assertRaises(ValueError):
            module.radio_variant(b'radio'.ljust(32, b'\0') + struct.pack('>I', 8192) + b'\0' * 8)


if __name__ == '__main__':
    unittest.main()
