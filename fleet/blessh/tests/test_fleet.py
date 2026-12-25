import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import fleet_ssh
import target


CONFIG = {'version': 1, 'identity_file': '/etc/fleet/identity', 'known_hosts_file': '/etc/fleet/known_hosts',
          'peers': {'adelaine': {'radio_name': 'wifi-extender-a17', 'user': 'root'}}}


class PolicyTests(unittest.TestCase):
    def test_commands_require_enrollment_and_pin_host_key_over_blessh(self):
        args = fleet_ssh.ssh_args('adelaine', CONFIG)
        self.assertIn('StrictHostKeyChecking=yes', args)
        self.assertIn('HostKeyAlias=fleet-adelaine', args)
        proxy = next(x for x in args if x.startswith('ProxyCommand='))
        self.assertEqual(shlex.split(proxy.split('=', 1)[1]),
                         ['/usr/bin/blessh', 'proxy', '--scan-timeout', '15', 'wifi-extender-a17'])
        self.assertNotIn('10.0.0.241', ' '.join(args))
        with self.assertRaises(ValueError):
            fleet_ssh.ssh_args('stranger', CONFIG)

    def test_scan_excludes_unenrolled_advertisements_and_does_not_claim_authentication(self):
        rows = [{'name': 'wifi-extender-a17', 'id': 'AA:BB:CC:DD:EE:FF', 'rssi': -40},
                {'name': 'adelaine', 'id': '11:22:33:44:55:66', 'rssi': -30}]
        with patch.object(fleet_ssh, 'bounded', return_value='\n'.join(map(json.dumps, rows)).encode()):
            found = fleet_ssh.scan(CONFIG)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]['name'], 'adelaine')
        self.assertFalse(found[0]['verified'])

    def test_server_policy_uses_only_fleet_keys_and_is_separate_from_network_ssh(self):
        config = target.sshd_config('root')
        self.assertIn('AuthenticationMethods publickey', config)
        self.assertIn('AuthorizedKeysFile /etc/fleet/authorized_keys/%u', config)
        self.assertIn('AllowUsers root', config)
        self.assertNotIn('Include ', config)
        self.assertIn('PasswordAuthentication no', config)

    def test_ssh_option_parser_accepts_generated_client_configuration_without_connecting(self):
        result = subprocess.run(fleet_ssh.ssh_args('adelaine', CONFIG)[:1] + ['-G'] +
                                fleet_ssh.ssh_args('adelaine', CONFIG)[1:],
                                capture_output=True, text=True, timeout=5, check=True)
        self.assertIn('hostname adelaine', result.stdout)
        self.assertIn('stricthostkeychecking true', result.stdout)


class TransferTests(unittest.TestCase):
    def camera(self, data, transferred=None):
        camera = fleet_ssh.Camera(config=CONFIG)
        def remote(*args, **kwargs):
            if args[0] == 'info':
                return json.dumps({'id': '7', 'bytes': len(data),
                                   'sha256': hashlib.sha256(data).hexdigest()}).encode()
            self.assertEqual(args[:2], ('export', '7'))
            kwargs['output'].write(data if transferred is None else transferred)
        camera.command = remote
        return camera

    def test_original_binary_transfer_has_no_chunk_or_base64_protocol(self):
        data = bytes(range(256)) * 219
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'photo.jpg'
            self.assertEqual(self.camera(data).retrieve(output=path), path)
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(list(Path(d).glob('.*')), [])

    def test_corrupt_or_truncated_transfer_keeps_old_file_and_removes_temporary(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'photo.jpg'; path.write_bytes(b'old')
            for bad in (b'new', b'truncated', b'correct data plus suffix'):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    self.camera(b'correct data', bad).retrieve(output=path)
                self.assertEqual(path.read_bytes(), b'old')
                self.assertEqual(list(Path(d).glob('.*')), [])

    def test_oversized_metadata_rejected_before_download(self):
        camera = fleet_ssh.Camera(config=CONFIG)
        camera.json = lambda *a, **k: {'id': '7', 'bytes': fleet_ssh.MAX_IMAGE + 1, 'sha256': 'a' * 64}
        with self.assertRaisesRegex(ValueError, 'size'):
            camera.retrieve()

    def test_capture_disconnect_is_not_retried(self):
        camera = fleet_ssh.Camera(config=CONFIG)
        with patch.object(camera, 'json', side_effect=ConnectionError('link lost')) as call:
            with self.assertRaisesRegex(RuntimeError, 'not repeated'):
                camera.capture()
        call.assert_called_once_with('capture', timeout=65)

    def test_remote_arguments_are_quoted_not_evaluated(self):
        camera = fleet_ssh.Camera(config=CONFIG)
        with patch.object(fleet_ssh, 'bounded', return_value=b'') as run:
            camera.command('status', '$(touch /tmp/not-a-command)')
        self.assertEqual(shlex.split(run.call_args.args[0][-1]),
                         ['/usr/local/bin/fleet-camera', 'status', '$(touch /tmp/not-a-command)'])

    def test_process_output_and_deadline_are_bounded(self):
        with self.assertRaisesRegex(ValueError, 'limit'):
            fleet_ssh.bounded([sys.executable, '-c', 'print("x" * 1000)'], 3, 20)
        with self.assertRaises(TimeoutError):
            fleet_ssh.bounded([sys.executable, '-c', 'import time;time.sleep(5)'], .1, 20)


class BundleTests(unittest.TestCase):
    def test_altered_payload_fails_integrity_check_before_install(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'payload'; p.write_bytes(b'original')
            manifest = {'files': {'payload': hashlib.sha256(b'original').hexdigest()}}
            target.verify(Path(d), manifest)
            p.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'checksum'):
                target.verify(Path(d), manifest)

    def test_wrong_device_host_key_stops_preflight_before_any_install(self):
        with patch.object(target, 'verify'), patch.object(target.platform, 'machine', return_value='x86_64'), \
             patch.object(target.platform, 'architecture', return_value=('64bit', '')), \
             patch.object(Path, 'read_text', return_value='ssh-ed25519 wrong'), patch.object(target, 'run') as run:
            with self.assertRaisesRegex(ValueError, 'host key'):
                target.preflight(Path('/unused'), {'architecture': 'amd64', 'host_key': 'ssh-ed25519 expected'})
            run.assert_not_called()

    def test_unlisted_code_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'unexpected.py').write_text('raise RuntimeError()')
            with self.assertRaisesRegex(ValueError, 'unexpected'):
                target.verify(root, {'files': {}})

    def test_32_bit_os_stops_preflight(self):
        with patch.object(target, 'verify'), patch.object(target.platform, 'machine', return_value='armv7l'):
            with self.assertRaisesRegex(ValueError, 'architecture'):
                target.preflight(Path('/unused'), {'architecture': 'arm64'})


if __name__ == '__main__':
    unittest.main()
