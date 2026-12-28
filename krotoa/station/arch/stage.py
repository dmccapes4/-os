"""Stage the OS without modifying the phone, host services or anyone's keys."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

os.umask(0o077)

HERE = Path(__file__).resolve().parent
BOOK = HERE.parent
PHONE = BOOK.parent
BUILD = PHONE / "build/station"
FLEET = PHONE.parent / "fleet"
ROOT = BUILD / "arch/overlay"
ROOT.parent.mkdir(parents=True, exist_ok=True)
# Always stage into a new empty directory so a VM build cannot inherit handset state.
if ROOT.is_symlink():
    raise SystemExit("Unexpected overlay link")
if ROOT.is_dir():
    shutil.rmtree(ROOT)
ROOT.parent.chmod(0o700)
os.umask(0o022)
ROOT.mkdir()


def put(dest, data, mode=0o644):
    out = ROOT / dest
    out.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, Path):
        shutil.copyfile(data, out)
    else:
        out.write_text(data)
    out.chmod(mode)


def link(dest, source):
    path = ROOT / dest
    path.parent.mkdir(exist_ok=True, parents=True)
    path.symlink_to(source)


units = []


def enable(unit):
    units.append("enable " + unit)


for item in [*BOOK.glob("*.py"), BOOK / "Modelfile", BOOK / "station.css",
             BOOK / "Makefile", *BOOK.glob("mk/[0-5]*.mk"),
             HERE / "board.py", BOOK / "tests/test_station.py"]:
    put("opt/krotoa/station/" + str(item.relative_to(BOOK)), item)
for name in ("Qwen3-1.7B-Q4_K_M.gguf", "ggml-base.en-q5_1.bin"):
    put("var/lib/krotoa/models/" + name, PHONE / "artifacts/offline-ai" / name)
for project, exe in (("llama", "llama-server"), ("whisper", "whisper-cli")):
    put("usr/local/bin/" + exe, BUILD / f"{project}-arm/bin/{exe}", 0o755)

put("etc/hostname", "krotoa\n")
link("etc/resolv.conf", "/run/systemd/resolve/stub-resolv.conf")
link("etc/localtime", "/usr/share/zoneinfo/America/Los_Angeles")
for name in ("systemd-firstboot", "NetworkManager-wait-online", "systemd-networkd-wait-online"):
    link(f"etc/systemd/system/{name}.service", "/dev/null")
put("etc/locale.conf", "LANG=C.UTF-8\n")
put("etc/sysusers.d/station.conf",
    'u krotoa 1000 "Station operator" /home/krotoa /bin/bash\n'
    'm krotoa audio\nm krotoa video\nm krotoa wheel\n')
put("etc/tmpfiles.d/station.conf",
    "d /home/krotoa 0700 krotoa krotoa -\n"
    "d /home/krotoa/work 0700 krotoa krotoa -\n"
    "d /home/krotoa/.config 0700 krotoa krotoa -\n"
    "d /home/krotoa/.config/krotoa 0700 krotoa krotoa -\n"
    "L /home/krotoa/Makefile - - - - /opt/krotoa/station/Makefile\n"
    "L /home/krotoa/work/Makefile - - - - /opt/krotoa/station/Makefile\n")
put("etc/sudoers.d/10-krotoa", "krotoa ALL=(ALL:ALL) ALL\n", 0o440)
put("etc/polkit-1/rules.d/40-krotoa.rules", HERE / "40-krotoa.rules")
put("etc/X11/xorg.conf.d/20-krotoa-framebuffer.conf", PHONE / "terminal/20-krotoa-framebuffer.conf")
put("usr/local/sbin/krotoa-x", HERE / "krotoa-x", 0o755)
put("usr/local/bin/krotoa-session", HERE / "krotoa-session", 0o755)
# The unprivileged account has ALSA access through audio. Do not grant passwordless sudo.
route = (PHONE / "terminal/krotoa-mic-route").read_text()
put("usr/local/sbin/krotoa-mic-route", route.replace(
    'exec sudo -n /usr/local/sbin/krotoa-mic-route "$@"',
    'test -w /dev/snd/controlC0 || { echo "No ALSA mixer access" >&2; exit 1; }'), 0o755)

for unit in ("krotoa-station.service", "krotoa-qwen.service"):
    put("etc/systemd/system/" + unit, HERE / unit)
    enable(unit)
for unit in ("ModemManager.service", "NetworkManager.service", "systemd-resolved.service"):
    enable(unit)
for item in ("etc/systemd/network/10-krotoa-usb.link", "etc/tmpfiles.d/krotoa-reboot.conf",
             "etc/udev/rules.d/70-krotoa-rtc.rules", "etc/modprobe.d/krotoa-bringup.conf"):
    put(item, PHONE / ("hardware-rootfs" if "rtc.rules" in item else "rootfs") / item)
put("etc/NetworkManager/conf.d/20-krotoa.conf",
    PHONE / "network-rootfs/etc/NetworkManager/conf.d/20-krotoa.conf")
put("usr/local/sbin/krotoa-usb", PHONE / "rootfs/usr/local/sbin/krotoa-usb", 0o755)
usb = (PHONE / "rootfs/etc/systemd/system/krotoa-usb.service").read_text()
put("etc/systemd/system/krotoa-usb.service", usb.replace(
    "Before=ssh.service", "Before=sshd.service\nConditionDirectoryNotEmpty=/sys/class/udc"))
enable("krotoa-usb.service")
# SSH remains disabled pending device-specific enrollment.
put("etc/ssh/sshd_config.d/00-krotoa.conf",
    "ListenAddress 172.16.43.1\nPermitRootLogin no\nPasswordAuthentication no\n"
    "KbdInteractiveAuthentication no\nAllowUsers krotoa\nGatewayPorts no\n"
    "AllowTcpForwarding local\nPermitOpen 127.0.0.1:18086\n")

# Same unmodified outbound BLE client as the fleet. Do not provision any peer keys.
meta = json.loads((FLEET / "blessh/upstream.json").read_text())
asset = meta["assets"]["arm64"]
deb = FLEET / "minnakht/image/_build" / asset["file"]
if not deb.exists():
    deb = BUILD / asset["file"]
    if not deb.exists():
        url = f"{meta['project']}/releases/download/{meta['tag']}/{deb.name}"
        subprocess.run(["curl", "-fsSL", "-o", str(deb), url], check=True)
if hashlib.sha256(deb.read_bytes()).hexdigest() != asset["sha256"]:
    raise SystemExit("Bad blessh package")
with tempfile.TemporaryDirectory() as tmp:
    subprocess.run(["dpkg-deb", "-x", str(deb), tmp], check=True)
    put("usr/bin/blessh", Path(tmp) / "usr/bin/blessh", 0o755)
put("usr/local/bin/fleet", FLEET / "blessh/fleet", 0o755)
put("opt/fleet-blessh/current/fleet/blessh/fleet_ssh.py", FLEET / "blessh/fleet_ssh.py")

if os.environ.get("KROTOA_BOARD"):
    from board import add_board
    add_board(Path(os.environ["KROTOA_BOARD"]), put, enable)
    (ROOT / "var/lib/krotoa/modem-storage").chmod(0o700)
else:
    put("etc/krotoa/BASE-ONLY", "No device kernel, DTB, firmware or modem state. Do not flash.\n")
put("usr/lib/systemd/system-preset/10-krotoa.preset",
    "\n".join(units + ["disable systemd-networkd.service", "disable systemd-homed.service",
                       "disable systemd-networkd-wait-online.service", "disable *"]) + "\n")
