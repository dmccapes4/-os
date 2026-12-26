"""Real OpenSSH over stdio: authorization, pinning and binary integrity; no radio."""
import hashlib
import os
from pathlib import Path
import pwd
import shutil
import subprocess
import tempfile
import unittest


@unittest.skipUnless(shutil.which('ssh') and Path('/usr/sbin/sshd').exists(), 'OpenSSH client/server required')
class OpenSSHInterop(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='fleet-ssh-interop-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in ('host', 'member', 'outsider', 'changed-host'):
            subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(self.root / name)], check=True)
        (self.root / 'authorized_keys').write_text((self.root / 'member.pub').read_text())
        self.known('host')
        (self.root / 'sshd_config').write_text(
            f'HostKey {self.root}/host\nAuthorizedKeysFile {self.root}/authorized_keys\n'
            'StrictModes no\nUsePAM no\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n'
            'PubkeyAuthentication yes\nPidFile none\nLogLevel ERROR\n')

    def known(self, key):
        public = ' '.join((self.root / (key + '.pub')).read_text().split()[:2])
        (self.root / 'known_hosts').write_text('fleet-test ' + public + '\n')

    def ssh(self, command, identity='member'):
        # This replaces only the BLE transport with stdio, not authentication.
        args = ['ssh', '-F', '/dev/null', '-i', str(self.root / identity),
                '-o', 'IdentityAgent=none', '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes',
                '-o', 'StrictHostKeyChecking=yes', '-o', 'HostKeyAlias=fleet-test',
                '-o', 'UserKnownHostsFile=' + str(self.root / 'known_hosts'),
                '-o', f'ProxyCommand=/usr/sbin/sshd -i -f {self.root}/sshd_config -E {self.root}/sshd.log',
                pwd.getpwuid(os.getuid()).pw_name + '@test', command]
        return subprocess.run(args, capture_output=True, timeout=10)

    def test_enrolled_key_roundtrips_binary_over_real_ssh(self):
        data = bytes(range(256)) * 219
        (self.root / 'photo.jpg').write_bytes(data)
        result = self.ssh(f'cat {self.root}/photo.jpg')
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(hashlib.sha256(result.stdout).digest(), hashlib.sha256(data).digest())

    def test_unenrolled_key_cannot_execute_a_command(self):
        marker = self.root / 'unauthorized'
        result = self.ssh(f'touch {marker}', identity='outsider')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(marker.exists())

    def test_changed_host_key_stops_before_command_execution(self):
        self.known('changed-host')
        marker = self.root / 'wrong-host'
        result = self.ssh(f'touch {marker}')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(marker.exists())


if __name__ == '__main__':
    unittest.main()
