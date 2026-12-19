"""Reconnect policy tests; no radio or real pairing is modified."""
import importlib.machinery
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

loader = importlib.machinery.SourceFileLoader('grafo', str(Path(__file__).with_name('gadget-grafo')))
spec = importlib.util.spec_from_loader(loader.name, loader)
grafo = importlib.util.module_from_spec(spec)
loader.exec_module(grafo)

class GrafoTests(unittest.TestCase):
    def run_auto(self, replies):
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / 'address'
            config.write_text('E7:2F:28:5F:A2:6D\n')
            with patch.object(grafo, 'CONFIG', config), patch('sys.argv', ['gadget-grafo', 'auto']), \
                 patch.object(grafo.subprocess, 'run', side_effect=[subprocess.CompletedProcess([], 0, r, '') for r in replies]) as command, \
                 patch.object(grafo, 'bluetooth') as bluetooth:
                grafo.main()
                return command.call_count, bluetooth.call_args_list

    def test_disabled_radio_is_respected(self):
        count, calls = self.run_auto(['Powered: no'])
        self.assertEqual(count, 1)
        self.assertEqual(calls, [])

    def test_connected_keyboard_is_not_reconnected(self):
        count, calls = self.run_auto(['Powered: yes', 'Connected: yes'])
        self.assertEqual(count, 2)
        self.assertEqual(calls, [])

    def test_unpaired_address_cannot_be_saved(self):
        with patch('sys.argv', ['gadget-grafo', 'save', '00:11:22:33:44:55']), \
             patch.object(grafo, 'bluetooth', return_value='Paired: no\nBonded: no'):
            with self.assertRaises(ValueError):
                grafo.main()

if __name__ == '__main__':
    unittest.main()
