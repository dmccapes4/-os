#!/usr/bin/env python3
"""One bounded, automatically reverted EFS-copy experiment on Krotoa only.

Run on the handset as root via a transient systemd service. No factory block
device is opened for writing. Private copies stay on the phone, outside Git.
This is a diagnostic, not an installer or a carrier-profile selector.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

BASE = Path('/var/lib/krotoa/cellular-efs-probe-20261208')
DROP = Path('/run/systemd/system/krotoa-radio.service.d/90-efs-probe.conf')
PARTS = {
    'modem_fs1': '964166a1-e257-0cff-88c1-64009dfd7ce2',
    'modem_fs2': 'f472a213-3d44-0eca-7a76-d6116fc8f5a3',
    'modem_fsc': '3e7f0f50-db6b-ab54-3c80-336996f525a5',
    'modem_fsg': '22f95e2a-ccc8-ebac-0dc1-a027179ac78c',
}


def run(*args, timeout=70, check=True):
    p = subprocess.run(args, text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=timeout)
    if check and p.returncode:
        raise RuntimeError(f'{args[0]} exited {p.returncode}: {p.stdout}')
    return p


def digest(path):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def query(option):
    try:
        p = run('qmicli', '-p', '-d', 'qrtr://0', option, timeout=15, check=False)
        keep = ('Mode:', 'HW restricted:', 'Card state:', 'Application type:',
                'Application state:', 'PIN1 state:', 'Registration state:',
                'Selected network:', 'Total configurations:', 'error:')
        return {'exit_code': p.returncode,
                'lines': [s.strip() for s in p.stdout.splitlines()
                          if any(k in s for k in keep)]}
    except subprocess.TimeoutExpired:
        return {'error': 'query timed out'}


def main():
    assert os.geteuid() == 0
    assert Path('/sys/firmware/devicetree/base/serial-number').read_bytes().rstrip(b'\0') == b'ZL8324ZNRK'
    assert os.uname().release == '7.3.0-rc4-kangaroo-fogona+'
    assert not DROP.exists()
    original = Path('/usr/local/sbin/krotoa-radio').read_text()
    old = '/usr/local/libexec/krotoa/rmtfs -r -P -o "$work/targets" &'
    assert original.count(old) == 1
    os.umask(0o077)
    BASE.mkdir(mode=0o700)  # Refuse to overwrite an earlier experiment.
    copies = BASE / 'copies'
    copies.mkdir()
    result = {'factory_before': {}, 'copy_before': {}, 'restored': False}
    for name, uuid in PARTS.items():
        src = Path('/dev/disk/by-partuuid') / uuid
        result['factory_before'][name] = digest(src)
        with src.open('rb') as inp, (copies / name).open('xb') as out:
            shutil.copyfileobj(inp, out, 1024 * 1024)
            out.flush()
            os.fsync(out.fileno())
        result['copy_before'][name] = digest(copies / name)
        assert result['copy_before'][name] == result['factory_before'][name]
    test_script = BASE / 'radio-with-copies'
    test_script.write_text(original.replace(old,
        f'/usr/local/libexec/krotoa/rmtfs -o "{copies}" &').replace(
        'running with read-only calibration backing', 'running with diagnostic writable copies'))
    test_script.chmod(0o700)
    DROP.parent.mkdir(parents=True, exist_ok=True)
    try:
        DROP.write_text(f'[Service]\nExecStart=\nExecStart={test_script}\nRestart=no\n')
        run('systemctl', 'daemon-reload')
        run('systemctl', 'restart', 'krotoa-radio')
        time.sleep(20)
        result['online_request'] = query('--dms-set-operating-mode=online')
        time.sleep(10)
        result['queries'] = {k: query(v) for k, v in {
            'mode': '--dms-get-operating-mode',
            'sim': '--uim-get-card-status',
            'registration': '--nas-get-serving-system',
            'carrier_configs': '--pdc-list-configs=software',
        }.items()}
    except Exception as exc:
        result['error'] = str(exc)
    finally:
        # Stop the copy-backed modem before inspecting copies; always remove
        # only our own override, preserving unrelated unit configuration.
        try:
            run('systemctl', 'stop', 'krotoa-radio')
        finally:
            DROP.unlink(missing_ok=True)
            run('systemctl', 'daemon-reload')
            run('systemctl', 'start', 'krotoa-radio')
        time.sleep(20)
        result['restored_online_request'] = query('--dms-set-operating-mode=online')
        run('systemctl', 'restart', 'ModemManager')
        result['wifi_restore'] = run('nmcli', '--wait', '30', 'connection', 'up',
                                     'krotoa-home', timeout=35, check=False).returncode
        result['restored'] = run('systemctl', 'is-active', 'krotoa-radio', check=False).returncode == 0
        result['factory_unchanged'] = {name: digest(Path('/dev/disk/by-partuuid') / uuid)
                                       == result['factory_before'][name]
                                       for name, uuid in PARTS.items()}
        result['copy_changed'] = {name: digest(copies / name) != value
                                 for name, value in result['copy_before'].items()}
        result['final_sim'] = query('--uim-get-card-status')
        result['final_registration'] = query('--nas-get-serving-system')
        result['ui'] = run('systemctl', 'show', 'krotoa-search', '-p', 'ActiveState',
                           '-p', 'NRestarts', check=False).stdout.splitlines()
        # Only booleans, statuses and file hashes: no SIM/handset identifiers.
        (BASE / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps(result, indent=2), flush=True)


if __name__ == '__main__':
    main()
