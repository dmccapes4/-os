"""Exercise SSH retry boundaries without a network or camera."""
from pathlib import Path
import subprocess
import tempfile
import unittest

LIB = Path(__file__).resolve().parents[1] / 'scripts/.adelaine_lib.sh'

class TransferTests(unittest.TestCase):
    def run_shell(self, body):
        with tempfile.TemporaryDirectory() as directory:
            return subprocess.run(['bash', '-c', 'source "$1"; export XDG_STATE_HOME="$2"; ' + body, 'test', str(LIB), directory], capture_output=True, text=True)

    def test_partial_output_discarded_before_retry(self):
        result = self.run_shell("""
        adelaine_ssh() { if [[ ! -e "$XDG_STATE_HOME/tried" ]]; then touch "$XDG_STATE_HOME/tried"; printf partial; echo broken >&2; return 255; fi; printf COMPLETE; }
        adelaine_ssh_read host image 1
        """)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, 'COMPLETE')
        self.assertIn('retrying', result.stderr)

    def test_remote_error_not_retried(self):
        result = self.run_shell("""
        adelaine_ssh() { echo remote-error >&2; return 2; }
        adelaine_ssh_read host info
        """)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn('retrying', result.stderr)
        self.assertIn('SSH exit 2', result.stderr)

    def test_connection_failure_retains_error(self):
        result = self.run_shell("""
        adelaine_ssh() { echo connection-timeout >&2; return 255; }
        adelaine_ssh_read host info
        result=$?
        cat "$XDG_STATE_HOME/adelaine/last-ssh-error.log"
        exit "$result"
        """)
        self.assertEqual(result.returncode, 1)
        self.assertIn('attempt 2', result.stdout)
        self.assertIn('connection-timeout', result.stdout)

if __name__ == '__main__':
    unittest.main()
