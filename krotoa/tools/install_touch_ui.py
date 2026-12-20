"""Snapshot the shared Gadget touch app; optionally install on verified Krotoa."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile

parser = argparse.ArgumentParser()
parser.add_argument("release", help="New immutable artifact directory name")
parser.add_argument("--install", action="store_true")
args = parser.parse_args()
if not args.release.startswith("touch-") or not all(c.isalnum() or c == "-" for c in args.release):
    parser.error("release must start touch- and contain only letters, digits and hyphens")
root = Path(__file__).resolve().parents[1]
out = root / "artifacts" / args.release
out.mkdir()  # Never replace an earlier candidate or its evidence.
overlay = out / "rootfs"
shutil.copytree(root / "ui-rootfs", overlay)
pad = overlay / "opt/krotoa-ui/pad"
pad.mkdir(parents=True)
for name in ("osk_popup.py", "xterm_gamepad.py", "touch_keys.py", "touch_terminal.py", "terminal_keys.py"):
    shutil.copy2(root.parent / "gadget/handheld/pad" / name, pad / name)
shutil.copytree(root / 'apps', overlay / 'opt/krotoa-ui/apps', ignore=shutil.ignore_patterns('__pycache__'))
files = {str(p.relative_to(overlay)): hashlib.sha256(p.read_bytes()).hexdigest()
         for p in sorted(overlay.rglob("*")) if p.is_file()}
manifest = {"serial": "ZL8324ZNRK", "release": args.release,
            "source_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
            "note": "Snapshot includes working-tree changes; per-file hashes identify exact content.",
            "files": files}
(out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
with tarfile.open(out / "rootfs.tar.gz", "w:gz") as archive:
    archive.add(overlay, arcname=".")
if not args.install:
    print(out)
    raise SystemExit(0)
opts = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=5",
        "-o", "ServerAliveCountMax=3", "-o", "StrictHostKeyChecking=yes", "-o",
        f"UserKnownHostsFile={root}/artifacts/installation/bookworm-known-hosts-20261208"]
guard = r'''set -eu
test "$(tr -d '\000' </sys/firmware/devicetree/base/serial-number)" = ZL8324ZNRK
test "$(blkid -s PARTUUID -o value "$(findmnt -nro SOURCE /)")" = ca656aaf-7ddd-7711-dcdd-50735f45bdf1
'''
subprocess.run(["ssh", *opts, "root@172.16.43.1", "sh", "-s"], input=guard, text=True, check=True)
staging = '/var/lib/krotoa/ui-releases'
subprocess.run(["ssh", *opts, "root@172.16.43.1", f"install -d -m 700 {staging}"], check=True)
subprocess.run(["scp", *opts, "-r", str(out), f"root@172.16.43.1:{staging}/"], check=True)
script = guard + f"release={args.release}\n" + r'''
cd "/var/lib/krotoa/ui-releases/$release"
python3 - <<'CHECK'
import hashlib, json, pathlib
for path, expected in json.loads(pathlib.Path('manifest.json').read_text())['files'].items():
    assert hashlib.sha256((pathlib.Path('rootfs') / path).read_bytes()).hexdigest() == expected, path
CHECK
test ! -e "rollback.tar.gz"
command -v make >/dev/null
visudo -cf rootfs/etc/sudoers.d/40-krotoa-touch-feedback
tar --ignore-failed-read -czf "rollback.tar.gz" \
    /opt/krotoa-ui /etc/krotoa/openbox.xml /etc/systemd/system/krotoa-search.service \
    /etc/default/krotoa-ui /etc/sudoers.d/40-krotoa-touch-feedback \
    /usr/local/sbin/krotoa-ui /usr/local/bin/krotoa-search-session /mk 2>/dev/null
systemctl stop krotoa-search.service 2>/dev/null || true
# Account creation and passwords are separate operator-authorized steps.
. rootfs/etc/default/krotoa-ui
id "$KROTOA_UI_USER" >/dev/null
# /mk is operator-editable. Install missing app decks; never replace edits.
for tree in etc opt usr; do cp -a "rootfs/$tree/." "/$tree/"; done
install -d -o "$KROTOA_UI_USER" -g "$(id -gn "$KROTOA_UI_USER")" /mk
for app in camera ddgr peripherals terminal godot solar; do
    install -d -o "$KROTOA_UI_USER" -g "$(id -gn "$KROTOA_UI_USER")" "/mk/$app"
    if test ! -e "/mk/$app/Makefile"; then
        install -m644 -o "$KROTOA_UI_USER" -g "$(id -gn "$KROTOA_UI_USER")" "rootfs/mk/$app/Makefile" "/mk/$app/Makefile"
    fi
done
# Preserve personal nano settings, adding only the requested literal-tab policy.
ui_home=$(getent passwd "$KROTOA_UI_USER" | cut -d: -f6)
install -d -o "$KROTOA_UI_USER" -g "$(id -gn "$KROTOA_UI_USER")" "$ui_home/.config" "$ui_home/.config/godot"
if test ! -e "$ui_home/.config/godot/editor_settings-4.3.tres"; then
    install -m644 -o "$KROTOA_UI_USER" -g "$(id -gn "$KROTOA_UI_USER")" \
        /etc/krotoa/godot-editor-settings-4.3.tres "$ui_home/.config/godot/editor_settings-4.3.tres"
fi
if test -f "$ui_home/.nanorc"; then cp -a "$ui_home/.nanorc" nanorc-before; fi
if ! grep -qx 'unset tabstospaces' "$ui_home/.nanorc" 2>/dev/null; then
    printf '\n# Krotoa: Makefile recipes require real tabs.\nunset tabstospaces\n' >> "$ui_home/.nanorc"
    chown "$KROTOA_UI_USER:$(id -gn "$KROTOA_UI_USER")" "$ui_home/.nanorc"
fi
chmod 440 /etc/sudoers.d/40-krotoa-touch-feedback
visudo -c
chmod 755 /usr/local/sbin/krotoa-ui /usr/local/bin/krotoa-search-session
if test ! -x /opt/krotoa-ui/venv/bin/python; then
    python3 -m venv --system-site-packages /opt/krotoa-ui/venv
fi
# R1 stopped at a missing uinput module. XTest uses the existing X server.
rm -f /etc/udev/rules.d/71-krotoa-uinput.rules /etc/modules-load.d/krotoa-ui.conf
gpasswd -d krotoa input >/dev/null 2>&1 || true
systemctl daemon-reload
systemd-analyze --man=no verify krotoa-search.service
cp manifest.json /usr/local/share/krotoa/touch-addon-manifest.json
systemctl start krotoa-search.service
sleep 3
systemctl is-active krotoa-search.service
'''
subprocess.run(["ssh", *opts, "root@172.16.43.1", "sh", "-s"], input=script, text=True, check=True)
print("Installed for testing; autostart is enabled separately after validation.")
token = Path.home() / '.config/krotoa-photos/token'
if token.exists():
    # Pass secret through encrypted stdin, never command arguments or the archive.
    subprocess.run(["ssh", *opts, "root@172.16.43.1", "umask 077; install -d -m700 -o dylan -g dylan /home/dylan/.config/krotoa; cat > /home/dylan/.config/krotoa/photos.token; chown dylan:dylan /home/dylan/.config/krotoa/photos.token"],
                   input=token.read_bytes(), check=True)
