"""Exercise cold radio startup and failure cleanup without a modem."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).parent


class HotspotTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.state = self.root / "state.json"
        self.state.write_text(json.dumps(dict(active=[], ready=2, polls=0, calls=[])))
        fake = self.root / "nmcli"
        fake.write_text('''#!/usr/bin/python3
import json, os, sys
from pathlib import Path
p = Path(os.environ['NM_STATE'])
s = json.loads(p.read_text())
a = sys.argv[1:]
s['calls'].append(a)
rc = 0
if a == ['-g', 'NAME', 'connection', 'show', '--active']:
    print('\\n'.join(s['active']))
elif a == ['-g', 'GENERAL.STATE', 'device', 'show', 'wlan0']:
    s['polls'] += 1
    print('30 (disconnected)' if s['polls'] >= s['ready'] else '20 (unavailable)')
elif 'connection' in a and 'up' in a:
    name = a[a.index('up') + 1]
    if os.environ.get('FAIL_AP') and name == 'reef-hotspot':
        print('AP activation failed', file=sys.stderr)
        rc = 1
    else:
        s['active'].append(name)
elif a[:2] == ['connection', 'down']:
    s['active'].remove(a[2])
p.write_text(json.dumps(s))
sys.exit(rc)
''')
        fake.chmod(0o755)
        sleeper = self.root / "sleep"
        sleeper.write_text('#!/bin/sh\nexit 0\n')
        sleeper.chmod(0o755)
        self.env = dict(os.environ, NM_STATE=str(self.state),
                        PATH=str(self.root) + os.pathsep + os.environ['PATH'])

    def run_hotspot(self, action):
        return subprocess.run(['sh', str(HERE / 'reef-hotspot'), action],
                              env=self.env, text=True, capture_output=True, timeout=5)

    def test_cold_start_waits_for_supplicant(self):
        result = self.run_hotspot('on')
        self.assertEqual(result.returncode, 0, result.stderr)
        state = json.loads(self.state.read_text())
        self.assertEqual(state['polls'], 2)
        self.assertIn(['--wait', '30', 'connection', 'up', 'reef-hotspot', 'ifname', 'wlan0'], state['calls'])
        self.assertEqual(state['active'], ['reef-cellular', 'reef-hotspot'])

    def test_ap_failure_is_visible_and_preserves_cellular_data(self):
        self.env['FAIL_AP'] = '1'
        result = self.run_hotspot('on')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('AP activation failed', result.stderr)
        state = json.loads(self.state.read_text())
        self.assertEqual(state['active'], ['reef-cellular'])
        self.assertIn(['radio', 'wifi', 'off'], state['calls'])
        self.assertNotIn(['connection', 'down', 'reef-cellular'], state['calls'])

    def test_start_is_idempotent_and_stop_preserves_cellular_data(self):
        self.assertEqual(self.run_hotspot('on').returncode, 0)
        self.assertEqual(self.run_hotspot('on').returncode, 0)
        self.assertEqual(self.run_hotspot('off').returncode, 0)
        state = json.loads(self.state.read_text())
        self.assertEqual(state['active'], ['reef-cellular'])
        self.assertEqual(sum('up' in a for a in state['calls']), 2)
        self.assertNotIn(['connection', 'down', 'reef-cellular'], state['calls'])

    def test_unready_radio_has_bounded_wait_and_cleans_up(self):
        state = json.loads(self.state.read_text())
        state['ready'] = 100
        self.state.write_text(json.dumps(state))
        result = self.run_hotspot('on')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('within 15 seconds', result.stderr)
        state = json.loads(self.state.read_text())
        self.assertEqual(state['polls'], 15)
        self.assertEqual(state['active'], ['reef-cellular'])
        self.assertNotIn(['connection', 'down', 'reef-cellular'], state['calls'])

    def test_failed_ap_keeps_an_existing_remote_lte_link(self):
        state = json.loads(self.state.read_text())
        state['active'] = ['reef-cellular']
        self.state.write_text(json.dumps(state))
        self.env['FAIL_AP'] = '1'
        result = self.run_hotspot('on')
        self.assertNotEqual(result.returncode, 0)
        state = json.loads(self.state.read_text())
        self.assertEqual(state['active'], ['reef-cellular'])
        self.assertFalse(any('reef-cellular' in a for a in state['calls']))

    def test_stopping_an_inactive_ap_does_not_connect_or_disconnect_lte(self):
        result = self.run_hotspot('off')
        self.assertEqual(result.returncode, 0, result.stderr)
        state = json.loads(self.state.read_text())
        self.assertEqual(state['active'], [])
        self.assertFalse(any('reef-cellular' in a for a in state['calls']))
