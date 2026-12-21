"""The new image's initial BLE surface is read-only; verify before deployment."""
import ast
from pathlib import Path
import os
import subprocess
import unittest
from unittest.mock import patch

source = Path(__file__).resolve().parents[2] / 'fleet/adelaine/bin/adelaine-ble-agent'
if not source.exists():
    raise unittest.SkipTest('Adelaine server tests run in the repository checkout, not on Gadget')
tree = ast.parse(source.read_text())
handler = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'handle_command')
namespace = {'os': os, 'subprocess': subprocess}
exec(compile(ast.Module(body=[handler], type_ignores=[]), str(source), 'exec'), namespace)

class StatusTests(unittest.TestCase):
    def test_status_returns_identity_and_local_address(self):
        result = subprocess.CompletedProcess([], 0, '[{"addr_info":[{"family":"inet","scope":"global","local":"10.0.0.241"}]}]', '')
        with patch.dict(os.environ, ADELAINE_BLE_STATUS_ONLY='1'), patch.object(subprocess, 'run', return_value=result), patch('socket.gethostname', return_value='adelaine'):
            self.assertEqual(namespace['handle_command']('status'), 'ok status host=adelaine ip=10.0.0.241')

    def test_control_commands_are_rejected_without_running_them(self):
        with patch.dict(os.environ, ADELAINE_BLE_STATUS_ONLY='1'), patch.object(subprocess, 'run') as run:
            for command in ('hotspot', 'disconnect', 'camera-start', 'ble-off', 'image-chunk 1 0'):
                self.assertTrue(namespace['handle_command'](command).startswith('err status-only'))
            run.assert_not_called()

if __name__ == '__main__':
    unittest.main()
