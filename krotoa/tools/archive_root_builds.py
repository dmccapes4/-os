"""Move an explicit list of old bring-up artifacts out of /root, preserving bytes."""
import hashlib
import json
import os
from pathlib import Path
import shutil

assert os.geteuid() == 0
assert Path('/sys/firmware/devicetree/base/serial-number').read_bytes().rstrip(b'\0') == b'ZL8324ZNRK'
dest = Path('/var/backups/krotoa/root-builds-20261208')
assert not dest.exists()
dest.mkdir(mode=0o700)
names = '''board-hardware-r2.dtb cw2217_readonly.ko krotoa_charger.ko
hardware-20261208-r1 hardware-20261208-r3 hardware-rootfs-r2 install_hardware.py
iw_5.19-1_arm64.deb krotoa-hardware-r3-rollback-20261208 krotoa-hardware-rollback-20261208
krotoa-identity-20261208 krotoa-prepare-wifi-board.sh krotoa-radio-runtime-trial-r3.sh
krotoa-radio-test krotoa-radio-tools krotoa-rmtfs-targets krotoa-tqftpserv-1.1.1
krotoa-wifi-credential-format-20261208 krotoa-wifi-install-rollback-20261208
krotoa-wifi-resume-20261208 krotoa-wifi-rollback-20261208 radio-tools.tar
read-charger read-charger-board-identity-r2 read-charger-fixed-bus-r1.bak read_charger.py
systemd-resolved_252.39-1~deb12u2_arm64.deb systemd-timesyncd_252.39-1~deb12u2_arm64.deb
touch-20261208-r1 touch-20261208-r2 touch-20261208-r3 touch-20261208-r4 touch-20261208-r5
touch-probe.py wifi-20261208-r3 wifi-quarantine-20261208
wireless-regdb_2026.05.30-1~deb12u1_all.deb'''.split()

def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

diagnostic = Path('/root/read-charger')
expected = '22fbc4d3eecf0422535b046f53e4db8ea62951914ddabfe57c2bc7657eff0cf0'
assert sha(diagnostic) == expected
active = Path('/usr/local/libexec/krotoa/read-charger')
assert not active.exists()
shutil.copyfile(diagnostic, active)
active.chmod(0o755)
assert sha(active) == expected

records = []
for name in names:
    src = Path('/root') / name
    assert src.exists() or src.is_symlink(), name
    files = [src] if not src.is_dir() or src.is_symlink() else sorted(src.rglob('*'))
    hashes = {}
    for p in files:
        relative = str(p.relative_to('/root'))
        if p.is_symlink():
            hashes[relative] = {'symlink': os.readlink(p)}
        elif p.is_file():
            hashes[relative] = {'sha256': sha(p)}
    src.rename(dest / name)
    for relative, info in hashes.items():
        p = dest / relative
        if 'symlink' in info:
            assert p.is_symlink() and os.readlink(p) == info['symlink']
        else:
            assert sha(p) == info['sha256'], relative
    records.append({'from': str(src), 'to': str(dest / name), 'files': hashes})
with (dest / 'moves.json').open('x') as f:
    json.dump({'moves': records, 'active_diagnostic': str(active), 'diagnostic_sha256': expected}, f, indent=2)
    f.write('\n')
print(f'Archived {len(records)} entries with content verification; personal dotfiles untouched.')
