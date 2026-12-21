#!/usr/bin/env python3
"""Build minimal black-screen Krotoa hotspot rootfs (0.0.1-krotoakernel, Debian 12 Bookworm ARM64).
Single-pass deterministic build -> artifacts/krotoa-0.0.1/krotoa-0.0.1.{ext4,sparse.img}.
"""
import configparser
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile

assert Path("/.dockerenv").exists(), "Run inside krotoa-builder:v0.0.1"

WORK = Path("/work")
OUT = WORK / "artifacts/krotoa-0.0.1"
KERN_DIR = WORK / "artifacts/krotoakernel-0.0.1"
# Private, device-specific firmware/config subset; not a whole installed-system backup.
BACKUP_TAR = WORK / "artifacts/reference/krotoa-hardware-recovery.tar.gz"
ROOTFS = Path("/tmp/krotoa-0.0.1-rootfs")

KERNEL_REL = "0.0.1-krotoakernel"
ROOT_PARTUUID = "ca656aaf-7ddd-7711-dcdd-50735f45bdf1"
ROOT_LABEL = "KROTOA_ROOT"
SERIAL = "ZL8324ZNRK"

# Never bake an operator key into source.  The old literal key was rotated
# after the workstation compromise and must not silently return in a rebuild.
# The build is intentionally fail-closed until the operator supplies the key
# for this release (for example, KROTOA_SSH_PUBKEY_FILE=/run/secrets/krotoa.pub).
_ssh_pubkey_path = os.environ.get("KROTOA_SSH_PUBKEY_FILE")
if not _ssh_pubkey_path:
    raise SystemExit("Set KROTOA_SSH_PUBKEY_FILE to the current Krotoa operator public key")
SSH_PUBKEY_FILE = Path(_ssh_pubkey_path)
if not SSH_PUBKEY_FILE.is_file():
    raise SystemExit(f"Krotoa operator key not found: {SSH_PUBKEY_FILE}")
SSH_PUBKEY = SSH_PUBKEY_FILE.read_text().strip() + "\n"

PACKAGES = [
    "systemd",
    "systemd-sysv",
    "systemd-resolved",
    "systemd-timesyncd",
    "udev",
    "dbus",
    "kmod",
    "e2fsprogs",
    "util-linux",
    "passwd",
    "iproute2",
    "iputils-ping",
    "ifupdown",
    "openssh-server",
    "ca-certificates",
    "curl",
    "python3",
    "sudo",
    "nano",
    "procps",
    "less",
    "psmisc",
    "rfkill",
    "iwd",
    "network-manager",
    "dnsmasq-base",
    "nftables",
    "modemmanager",
    "libqmi-glib5",
    "libqmi-proxy",
    "libqmi-utils",
    "libmbim-glib4",
    "libmbim-proxy",
    "libmbim-utils",
    "libqrtr-glib0",
    "libqrtr1",
    "bluez",
    "bluez-tools",
    "locales",
    "kbd",
    "console-setup-linux",
    "xserver-xorg-core",
    "xserver-xorg-video-fbdev",
    "xserver-xorg-input-libinput",
    "xinit",
    "x11-xserver-utils",
    "xauth",
    "openbox",
    "xterm",
    "libxtst6",
    "libx11-6",
    "libgomp1",
    "make",
    "alsa-utils",
    "python3-pygame",
    "fonts-dejavu-core",
]


def write_file(rel: str, content: str | bytes, mode: int = 0o644) -> Path:
    p = ROOTFS / rel.lstrip("/")
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
        p.write_text(content)
    else:
        p.write_bytes(content)
    os.chmod(p, mode)
    os.chown(p, 0, 0)
    return p


def symlink_force(target: str, rel_link: str) -> None:
    p = ROOTFS / rel_link.lstrip("/")
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.is_symlink() or p.exists():
        p.unlink()
    p.symlink_to(target)


def chroot_run(cmd: list[str]) -> None:
    env = dict(
        os.environ,
        DEBIAN_FRONTEND="noninteractive",
        LC_ALL="C",
        LANG="C",
        PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
    )
    subprocess.run(["chroot", str(ROOTFS), *cmd], env=env, check=True)


def extract_hardware_assets_and_build_modules_json() -> None:
    print("==> Extracting verified radio/firmware/hotspot assets from backup...")
    mod_src = KERN_DIR / "rootfs/lib/modules" / KERNEL_REL
    mod_dst = ROOTFS / "lib/modules" / KERNEL_REL
    if mod_dst.exists():
        shutil.rmtree(mod_dst)
    shutil.copytree(mod_src, mod_dst, symlinks=True)
    for r, dirs, files in os.walk(mod_dst, followlinks=False):
        os.lchown(r, 0, 0)
        for d in dirs:
            os.lchown(os.path.join(r, d), 0, 0)
        for f in files:
            os.lchown(os.path.join(r, f), 0, 0)

    ko_by_name = {
        p.stem.replace("-", "_"): p.relative_to(mod_dst)
        for p in mod_dst.rglob("*.ko")
    }

    exact_files = {
        "usr/local/libexec/krotoa/rmtfs": 0o755,
        "usr/local/libexec/krotoa/tqftpserv": 0o755,
        "usr/local/libexec/krotoa/publish_radio_variant.py": 0o755,
        "usr/local/libexec/krotoa/validate_modem_storage.py": 0o755,
        "usr/local/sbin/krotoa-load-modules": 0o755,
        "usr/local/sbin/krotoa-usb": 0o755,
        "usr/local/sbin/krotoa-bluetooth-address": 0o755,
        "usr/local/share/krotoa/wifi-files.sha256": 0o644,
        "etc/krotoa/modules.json": 0o644,
        "etc/NetworkManager/NetworkManager.conf": 0o644,
        "etc/NetworkManager/conf.d/20-krotoa.conf": 0o644,
        "etc/NetworkManager/dnsmasq-shared.d/20-adelaine.conf": 0o644,
        "etc/NetworkManager/dnsmasq-shared.d/21-herrij.conf": 0o644,
        "etc/NetworkManager/system-connections/krotoa-cellular.nmconnection": 0o600,
        "etc/NetworkManager/system-connections/krotoa-hotspot.nmconnection": 0o600,
        "etc/NetworkManager/system-connections/krotoa-home.nmconnection": 0o600,
        "etc/iwd/main.conf": 0o644,
        "etc/bluetooth/main.conf": 0o644,
        "etc/bluetooth/input.conf": 0o644,
        "etc/bluetooth/network.conf": 0o644,
        "etc/default/krotoa-bluetooth": 0o644,
        "etc/modprobe.d/krotoa-bringup.conf": 0o644,
        "etc/sysctl.d/60-krotoa-explicit-modules.conf": 0o644,
        "etc/systemd/network/10-krotoa-usb.link": 0o644,
        "etc/systemd/network/11-krotoa-wlan.link": 0o644,
        "etc/udev/rules.d/70-krotoa-rtc.rules": 0o644,
        "etc/tmpfiles.d/krotoa-reboot.conf": 0o644,
    }
    dir_prefixes = (
        "usr/lib/firmware/",
        "var/lib/tqftpserv/",
        "var/lib/krotoa/modem-storage/",
        "var/lib/krotoa/hotspot/",
    )

    old_modules_manifest = None
    with tarfile.open(BACKUP_TAR, "r:gz") as tf:
        for m in tf.getmembers():
            n = m.name.lstrip("./")
            if not n:
                continue
            if n == "etc/krotoa/modules.json" and m.isfile():
                old_modules_manifest = json.loads(tf.extractfile(m).read())
                continue
            if n in exact_files and m.isfile():
                data = tf.extractfile(m).read()
                write_file(n, data, exact_files[n])
                continue
            if any(n.startswith(pref) for pref in dir_prefixes):
                dst = ROOTFS / n
                if m.isdir():
                    dst.mkdir(parents=True, exist_ok=True)
                    os.chmod(dst, m.mode & 0o777)
                    os.chown(dst, 0, 0)
                elif m.isfile():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(tf.extractfile(m).read())
                    os.chmod(dst, m.mode & 0o777)
                    os.chown(dst, 0, 0)
                elif m.issym():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    if dst.is_symlink() or dst.exists():
                        dst.unlink()
                    dst.symlink_to(m.linkname)
                    os.lchown(dst, 0, 0)

    assert old_modules_manifest is not None, "Missing etc/krotoa/modules.json in backup"

    # Enforce strict permissions on modem-storage & hotspot directories
    os.chmod(ROOTFS / "var/lib/krotoa/modem-storage", 0o700)
    for f in (ROOTFS / "var/lib/krotoa/modem-storage").iterdir():
        if f.is_file():
            os.chmod(f, 0o600)
    os.chmod(ROOTFS / "var/lib/krotoa/hotspot", 0o700)
    for f in (ROOTFS / "var/lib/krotoa/hotspot").iterdir():
        if f.is_file():
            os.chmod(f, 0o600)

    # Install freshly built read-charger helper from 0.0.1-krotoakernel
    write_file(
        "usr/local/libexec/krotoa/read-charger",
        (KERN_DIR / "read-charger").read_bytes(),
        0o755,
    )

    # Saved Wi-Fi profiles are explicit-only; photo requests briefly own the AP.
    home_nm = ROOTFS / "etc/NetworkManager/system-connections/krotoa-home.nmconnection"
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    cp.read_string(home_nm.read_text())
    cp["connection"]["autoconnect"] = "false"
    buf = io.StringIO()
    cp.write(buf, space_around_delimiters=False)
    write_file("etc/NetworkManager/system-connections/krotoa-home.nmconnection", buf.getvalue(), 0o600)
    ap_nm = ROOTFS / "etc/NetworkManager/system-connections/krotoa-hotspot.nmconnection"
    ap = configparser.ConfigParser(interpolation=None)
    ap.read_string(ap_nm.read_text())
    ap['connection']['autoconnect'] = 'false'
    buf = io.StringIO()
    ap.write(buf, space_around_delimiters=False)
    write_file(str(ap_nm.relative_to(ROOTFS)), buf.getvalue(), 0o600)

    # Regenerate /etc/krotoa/modules.json for 0.0.1-krotoakernel (includes chipone_icnl9916 touchscreen)
    omit: set[str] = set()
    new_profiles = {}
    for prof, entries in old_modules_manifest["profiles"].items():
        out_entries = []
        for entry in entries:
            nm = entry["name"]
            if nm in omit:
                continue
            rel_ko = ko_by_name[nm]
            sha = hashlib.sha256((mod_dst / rel_ko).read_bytes()).hexdigest()
            out_entries.append({"name": nm, "path": str(rel_ko), "sha256": sha})
        new_profiles[prof] = out_entries

    new_roots = {
        prof: [r for r in roots if r not in omit]
        for prof, roots in old_modules_manifest["roots"].items()
    }
    new_manifest = {
        "serial": SERIAL,
        "kernel": KERNEL_REL,
        "roots": new_roots,
        "profiles": new_profiles,
    }
    write_file("etc/krotoa/modules.json", json.dumps(new_manifest, indent=2) + "\n", 0o644)

    # Write krotoa-radio updated cleanly for 0.0.1-krotoakernel
    write_file(
        "usr/local/sbin/krotoa-radio",
        f"""#!/bin/sh
# Shared Wi-Fi/cellular firmware. Factory partitions remain read-only.
set -eu
test "$(tr -d '\\000' </sys/firmware/devicetree/base/serial-number)" = {SERIAL}
test "$(uname -r)" = {KERNEL_REL}
sha256sum -c /usr/local/share/krotoa/wifi-files.sha256 >/dev/null
modem=
for candidate in /sys/class/remoteproc/remoteproc*; do
    if test "$(cat "$candidate/name")" = modem; then
        test -z "$modem"
        modem=$candidate
    fi
done
test -n "$modem"
test "$(cat "$modem/state")" = offline
/usr/bin/python3 /usr/local/libexec/krotoa/validate_modem_storage.py
work=/run/krotoa-radio
mkdir -p "$work/targets"
ln -s /dev/disk/by-partuuid/22f95e2a-ccc8-ebac-0dc1-a027179ac78c "$work/targets/fsg"
ln -s /dev/disk/by-partuuid/3e7f0f50-db6b-ab54-3c80-336996f525a5 "$work/targets/fsc"
ln -s /dev/disk/by-partuuid/964166a1-e257-0cff-88c1-64009dfd7ce2 "$work/targets/modemst1"
ln -s /dev/disk/by-partuuid/f472a213-3d44-0eca-7a76-d6116fc8f5a3 "$work/targets/modemst2"
sha256sum "$work/targets/"* >"$work/calibration-before.sha256"
cat "$modem/recovery" >"$work/previous-recovery"
cat "$modem/firmware" >"$work/previous-firmware"
rmtfs_pid=
tftp_pid=
cleanup() {{
    trap - EXIT INT TERM
    set +e
    if test -d /sys/module/ath10k_snoc; then
        /sbin/ip link set wlan0 down 2>/dev/null || true
        timeout 15 /sbin/rmmod ath10k_snoc
    fi
    if test "$(cat "$modem/state")" != offline; then
        timeout 25 sh -c 'printf stop >"$1/state"' sh "$modem"
    fi
    test -z "$rmtfs_pid" || kill "$rmtfs_pid"
    test -z "$tftp_pid" || kill "$tftp_pid"
    wait
    cat "$work/previous-recovery" >"$modem/recovery"
    if test "$(cat "$modem/state")" = offline; then
        cat "$work/previous-firmware" >"$modem/firmware"
    fi
    sha256sum -c "$work/calibration-before.sha256"
    printf 'Krotoa radio stopped; modem=%s\\n' "$(cat "$modem/state")"
}}
trap cleanup EXIT
trap 'exit 0' TERM INT
printf disabled >"$modem/recovery"
printf krotoa/modem.mdt >"$modem/firmware"
/usr/local/libexec/krotoa/rmtfs -o /var/lib/krotoa/modem-storage &
rmtfs_pid=$!
/usr/local/libexec/krotoa/tqftpserv &
tftp_pid=$!
sleep 2
kill -0 "$rmtfs_pid" "$tftp_pid"
/usr/local/sbin/krotoa-load-modules wifi
printf start >"$modem/state"
printf 'Krotoa radio running with private writable modem storage; factory partitions unchanged\\n'
while :; do
    kill -0 "$rmtfs_pid" "$tftp_pid"
    test "$(cat "$modem/state")" = running
    sleep 5 &
    wait $!
done
""",
        0o755,
    )


def configure_system() -> None:
    print("==> Installing boot payload, black-screen service, SSH, and systemd units...")
    # Kernel + DTB in /boot
    write_file("boot/vmlinuz.gz", (KERN_DIR / "vmlinuz.gz").read_bytes(), 0o644)
    write_file(
        "boot/dtbs/sm6225-motorola-fogona-krotoa.dtb",
        (KERN_DIR / "dtbs/sm6225-motorola-fogona-krotoa.dtb").read_bytes(),
        0o644,
    )
    write_file("boot/kernel.config", (KERN_DIR / "kernel.config").read_bytes(), 0o644)

    # Hostname, hosts, fstab, machine-id
    write_file("etc/hostname", "krotoa\n", 0o644)
    write_file(
        "etc/hosts",
        "127.0.0.1 localhost\n127.0.1.1 krotoa\n::1 localhost ip6-localhost ip6-loopback\n",
        0o644,
    )
    write_file("etc/fstab", f"LABEL={ROOT_LABEL} / ext4 defaults,noatime 0 1\n", 0o644)
    write_file("etc/machine-id", "", 0o444)
    symlink_force("/run/systemd/resolve/stub-resolv.conf", "etc/resolv.conf")

    # libc6 preinst compatibility shim for 0.0.1-krotoakernel
    chroot_run(
        [
            "dpkg-divert",
            "--local",
            "--rename",
            "--divert",
            "/usr/bin/uname.real",
            "--add",
            "/usr/bin/uname",
        ]
    )
    write_file(
        "usr/bin/uname",
        """#!/bin/sh
if [ "${DPKG_MAINTSCRIPT_PACKAGE:-}" = "libc6" ] && [ "${1:-}" = "-r" ]; then
    echo "6.1.0-krotoa-compat"
    exit 0
fi
exec /usr/bin/uname.real "$@"
""",
        0o755,
    )

    # Full Debian 12 Bookworm apt sources + UTF-8 locale
    write_file(
        "etc/apt/sources.list",
        "deb https://deb.debian.org/debian bookworm main contrib non-free-firmware\n"
        "deb https://deb.debian.org/debian bookworm-updates main contrib non-free-firmware\n"
        "deb https://security.debian.org/debian-security bookworm-security main contrib non-free-firmware\n",
        0o644,
    )
    chroot_run(["sed", "-i", "s/^# *en_US.UTF-8 UTF-8/en_US.UTF-8 UTF-8/", "/etc/locale.gen"])
    chroot_run(["locale-gen"])
    write_file("etc/default/locale", "LANG=en_US.UTF-8\n", 0o644)

    # Readable 12x24 TerminusBold console + live tty1 status banner & root command line
    write_file(
        "etc/default/console-setup",
        'ACTIVE_CONSOLES="/dev/tty[1-6]"\n'
        'CHARMAP="UTF-8"\n'
        'CODESET="Uni2"\n'
        'FONTFACE="TerminusBold"\n'
        'FONTSIZE="24x12"\n'
        "VIDEOMODE=\n",
        0o644,
    )
    write_file(
        "usr/local/sbin/krotoa-console-init",
        """#!/bin/sh
set -eu
if [ -e /sys/class/graphics/fb0/blank ]; then
    echo 0 > /sys/class/graphics/fb0/blank || true
fi
for bl in /sys/class/backlight/*; do
    [ -d "$bl" ] || continue
    [ -e "$bl/bl_power" ] && echo 0 > "$bl/bl_power" || true
    [ -e "$bl/brightness" ] && echo 600 > "$bl/brightness" || true
done
for f in /usr/share/consolefonts/Uni2-TerminusBold24x12.psf.gz /usr/share/consolefonts/Lat15-TerminusBold24x12.psf.gz; do
    if [ -f "$f" ] && [ -e /dev/tty1 ]; then
        /bin/setfont -C /dev/tty1 "$f" || true
        break
    fi
done
""",
        0o755,
    )
    write_file(
        "etc/systemd/system/krotoa-console.service",
        """[Unit]
Description=Wake Krotoa framebuffer console and set readable font
After=systemd-udevd.service local-fs.target
Before=getty@tty1.service

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/krotoa-console-init
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
""",
        0o644,
    )
    write_file(
        "usr/local/sbin/krotoa-tty1-banner",
        """#!/usr/bin/python3
import configparser
import json
from pathlib import Path
import socket
import subprocess
import textwrap
import time

def ipv4_map() -> dict[str, str]:
    out = {}
    p = subprocess.run(["/sbin/ip", "-4", "-j", "addr", "show"], capture_output=True, text=True)
    if p.returncode == 0 and p.stdout.strip():
        for iface in json.loads(p.stdout):
            name = iface.get("ifname", "")
            for ai in iface.get("addr_info", []):
                if ai.get("family") == "inet" and ai.get("local"):
                    out[name] = ai["local"]
                    break
    return out

deadline = time.monotonic() + 20
ips = ipv4_map()
while "wlan0" not in ips and time.monotonic() < deadline:
    time.sleep(1.0)
    ips = ipv4_map()

host = socket.gethostname()
wlan_ip = ips.get("wlan0", "")
usb_ip = ips.get("usb0", "")
lte_ip = next((v for k, v in ips.items() if k.startswith("qmapmux") or k.startswith("wwan")), "")
primary_ip = wlan_ip or usb_ip or lte_ip or "unavailable"

ssid = "Krotoa"
psk = "(unavailable)"
nm_path = Path("/etc/NetworkManager/system-connections/krotoa-hotspot.nmconnection")
if nm_path.is_file():
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(nm_path)
    ssid = cp.get("wifi", "ssid", fallback=ssid)
    psk = cp.get("wifi-security", "psk", fallback=psk)

print(textwrap.fill(f"Hello I am Krotoa my IPv4 address is {primary_ip} and my hostname is {host}.", width=58))
print()
print("SSH & Addresses:")
if wlan_ip:
    print(f"  Hotspot : {wlan_ip}  (ssh root@{wlan_ip})")
if usb_ip:
    print(f"  USB     : {usb_ip}  (ssh root@{usb_ip})")
if lte_ip:
    print(f"  LTE WAN : {lte_ip}")
print()
print("Hotspot Credentials:")
print(f"  SSID     : {ssid}")
print(f"  Password : {psk}")
print()
""",
        0o755,
    )
    write_file(
        "etc/profile.d/krotoa-tty1.sh",
        """if [ "$(tty 2>/dev/null || true)" = "/dev/tty1" ]; then
    printf "\\033c"
    /usr/local/sbin/krotoa-console-init >/dev/null 2>&1 || true
    /usr/local/sbin/krotoa-tty1-banner
fi
""",
        0o644,
    )
    write_file(
        "etc/systemd/system/getty@tty1.service.d/krotoa.conf",
        """[Unit]
After=krotoa-console.service krotoa-usb.service krotoa-hotspot.service
Wants=krotoa-console.service

[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin root --noclear %I linux
""",
        0o644,
    )

    # Online rootfs expansion to full userdata partition on first boot
    write_file(
        "usr/local/sbin/krotoa-growfs",
        f"""#!/bin/sh
set -eu
DEV=/dev/disk/by-partuuid/{ROOT_PARTUUID}
if [ -b "$DEV" ]; then
    /sbin/resize2fs "$DEV"
fi
""",
        0o755,
    )
    write_file(
        "etc/systemd/system/krotoa-growfs.service",
        f"""[Unit]
Description=Expand Krotoa root filesystem inside userdata partition
After=local-fs.target systemd-udevd.service
ConditionPathExists=/dev/disk/by-partuuid/{ROOT_PARTUUID}

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/krotoa-growfs
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
""",
        0o644,
    )

    # Core Krotoa systemd units & drop-ins
    write_file(
        "etc/systemd/system/krotoa-modules.service",
        """[Unit]
Description=Krotoa explicitly selected kernel modules
DefaultDependencies=no
After=systemd-remount-fs.service systemd-udevd.service
Before=sysinit.target shutdown.target systemd-timesyncd.service krotoa-radio.service iwd.service NetworkManager.service bluetooth.service
Conflicts=shutdown.target
ConditionPathExists=/sys/firmware/devicetree/base/serial-number

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/krotoa-load-modules boot
ExecStart=/usr/local/sbin/krotoa-load-modules crypto
RemainAfterExit=yes
TimeoutStartSec=90

[Install]
WantedBy=multi-user.target
""",
        0o644,
    )
    write_file(
        "etc/systemd/system/krotoa-radio.service",
        """[Unit]
Description=Krotoa Qualcomm radio firmware support
Requires=krotoa-modules.service
After=local-fs.target krotoa-modules.service
Before=NetworkManager.service iwd.service ModemManager.service
ConditionPathExists=/sys/firmware/devicetree/base/serial-number
StartLimitIntervalSec=300
StartLimitBurst=2

[Service]
Type=exec
ExecStartPre=/usr/bin/python3 /usr/local/libexec/krotoa/publish_radio_variant.py
ExecStart=/usr/local/sbin/krotoa-radio
RuntimeDirectory=krotoa-radio
RuntimeDirectoryMode=0700
KillMode=mixed
TimeoutStopSec=25
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
""",
        0o644,
    )
    write_file(
        "usr/local/sbin/krotoa-hotspot-watch",
        (WORK / "network-rootfs/usr/local/sbin/krotoa-hotspot-watch").read_bytes(),
        0o755,
    )
    for name in ('krotoa-adelaine', 'krotoa-photo-command', 'krotoa-photo-remote'):
        write_file('usr/local/sbin/' + name,
                   (WORK / 'network-rootfs/usr/local/sbin' / name).read_bytes(), 0o755)
    for name in ('krotoa-adelaine.service', 'krotoa-photo-ap-deadline.service', 'krotoa-photo-remote.service'):
        write_file('etc/systemd/system/' + name,
                   (WORK / 'network-rootfs/etc/systemd/system' / name).read_bytes())
    write_file(
        "usr/local/sbin/krotoa-load-modules",
        (WORK / "network-rootfs/usr/local/sbin/krotoa-load-modules").read_bytes(),
        0o755,
    )
    write_file(
        "etc/systemd/system/krotoa-hotspot.service",
        """[Unit]
Description=Start Krotoa's saved cellular-sharing hotspot
After=NetworkManager.service iwd.service krotoa-radio.service
Wants=iwd.service krotoa-radio.service
PartOf=NetworkManager.service
ConditionPathExists=/etc/NetworkManager/system-connections/krotoa-hotspot.nmconnection
ConditionPathExists=/sys/firmware/devicetree/base/serial-number
StartLimitIntervalSec=120
StartLimitBurst=12

[Service]
Type=simple
ExecStart=/usr/local/sbin/krotoa-hotspot-watch
Restart=always
RestartSec=10
TimeoutStartSec=40

[Install]
WantedBy=NetworkManager.service
""",
        0o644,
    )
    write_file(
        "etc/systemd/system/krotoa-usb.service",
        """[Unit]
Description=Krotoa USB maintenance connection
After=systemd-udevd.service local-fs.target
Before=ssh.service
ConditionPathExists=/sys/class/udc

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/krotoa-usb
RemainAfterExit=yes
TimeoutStartSec=50

[Install]
WantedBy=multi-user.target
""",
        0o644,
    )
    write_file(
        "etc/systemd/system/krotoa-ssh-keys.service",
        """[Unit]
Description=Generate SSH host keys on first boot
Before=ssh.service
ConditionPathExistsGlob=!/etc/ssh/ssh_host_*_key

[Service]
Type=oneshot
ExecStart=/usr/bin/ssh-keygen -A
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
""",
        0o644,
    )
    write_file(
        "etc/systemd/system/ssh.service.d/krotoa.conf",
        """[Unit]
Wants=krotoa-usb.service krotoa-ssh-keys.service
After=krotoa-usb.service krotoa-ssh-keys.service
""",
        0o644,
    )
    write_file(
        "etc/systemd/system/iwd.service.d/krotoa.conf",
        """[Unit]
Wants=krotoa-modules.service
After=krotoa-modules.service
""",
        0o644,
    )
    write_file(
        "etc/systemd/system/systemd-timesyncd.service.d/krotoa.conf",
        """[Unit]
Wants=dev-rtc0.device
After=dev-rtc0.device
""",
        0o644,
    )
    write_file(
        "etc/systemd/system/bluetooth.service.d/20-krotoa-address.conf",
        """[Unit]
After=krotoa-modules.service

[Service]
EnvironmentFile=/etc/default/krotoa-bluetooth
Environment=LD_PRELOAD=/usr/local/lib/krotoa_ble_mtu23.so
ExecStartPre=/usr/local/sbin/krotoa-bluetooth-address
ExecStartPost=-/usr/bin/hcitool -i hci0 cmd 0x08 0x0024 1b 00 48 01
TimeoutStartSec=60
""",
        0o644,
    )
    bt_main = ROOTFS / "etc/bluetooth/main.conf"
    if bt_main.is_file():
        bt_txt = bt_main.read_text()
        bt_txt = bt_txt.replace("#ExchangeMTU = 517", "ExchangeMTU = 23", 1)
        bt_txt = bt_txt.replace("#Channels = 3", "Channels = 1", 1)
        bt_main.write_text(bt_txt)

    # SSH configuration + operator key (root + krotoa sudo user)
    for k in (ROOTFS / "etc/ssh").glob("ssh_host_*"):
        k.unlink()
    write_file(
        "etc/ssh/sshd_config.d/20-krotoa.conf",
        "PermitRootLogin prohibit-password\nPasswordAuthentication no\nPubkeyAuthentication yes\n",
        0o644,
    )
    os.makedirs(ROOTFS / "root/.ssh", mode=0o700, exist_ok=True)
    write_file("root/.ssh/authorized_keys", SSH_PUBKEY, 0o600)

    # Install Krotoa Touch Terminal + Standard QWERTY Keyboard + Hotspot ctl + Black Hotspot + Power + Qwen Chat
    term_src = WORK / "terminal"
    write_file("usr/local/sbin/krotoa-hotspot-ctl", (term_src / "krotoa-hotspot-ctl").read_bytes(), 0o755)
    symlink_force("/usr/local/sbin/krotoa-hotspot-ctl", "usr/local/bin/hotspot")
    symlink_force("/usr/local/sbin/krotoa-hotspot-ctl", "usr/local/bin/krotoa-hotspot-ctl")
    write_file("usr/local/sbin/krotoa-power", (term_src / "krotoa-power").read_bytes(), 0o755)
    symlink_force("/usr/local/sbin/krotoa-power", "usr/local/bin/krotoa-power")
    write_file("usr/local/sbin/krotoa-black-hotspot", (term_src / "krotoa-black-hotspot").read_bytes(), 0o755)
    symlink_force("/usr/local/sbin/krotoa-black-hotspot", "usr/local/bin/black-hotspot")
    symlink_force("/usr/local/sbin/krotoa-black-hotspot", "usr/local/bin/krotoa-black-hotspot")
    write_file("usr/local/lib/krotoa_ble_mtu23.so", (term_src / "krotoa_ble_mtu23.so").read_bytes(), 0o755)
    write_file("usr/local/sbin/krotoa-pair-grafo", (term_src / "krotoa-pair-grafo").read_bytes(), 0o755)
    symlink_force("/usr/local/sbin/krotoa-pair-grafo", "usr/local/bin/pair-grafo")
    symlink_force("/usr/local/sbin/krotoa-pair-grafo", "usr/local/bin/krotoa-pair-grafo")
    write_file("usr/local/sbin/krotoa-powerkey", (term_src / "krotoa-powerkey").read_bytes(), 0o755)
    write_file("usr/local/sbin/krotoa-offcharge", (term_src / "krotoa-offcharge").read_bytes(), 0o755)
    write_file("etc/systemd/system/krotoa-powerkey.service", (term_src / "krotoa-powerkey.service").read_bytes(), 0o644)
    write_file("etc/systemd/system/krotoa-offcharge.service", (term_src / "krotoa-offcharge.service").read_bytes(), 0o644)
    write_file("etc/systemd/system/krotoa-offcharge.target", (term_src / "krotoa-offcharge.target").read_bytes(), 0o644)
    write_file(
        "etc/systemd/logind.conf.d/krotoa-power.conf",
        "[Login]\nHandlePowerKey=ignore\n",
        0o644,
    )
    write_file(
        "etc/systemd/system.conf.d/krotoa-power.conf",
        "[Manager]\nRuntimeWatchdogSec=off\nRebootWatchdogSec=off\nKExecWatchdogSec=off\nDefaultTimeoutStopSec=25s\n",
        0o644,
    )
    write_file(
        "etc/sysctl.d/99-krotoa-no-autoreboot.conf",
        "kernel.panic = 0\nkernel.panic_on_oops = 0\nkernel.hung_task_panic = 0\n",
        0o644,
    )
    write_file("usr/local/bin/qwen-chat", (term_src / "qwen-chat").read_bytes(), 0o755)
    symlink_force("/usr/local/bin/qwen-chat", "usr/local/bin/qwen-local")
    write_file("usr/local/sbin/krotoa-mic-route", (term_src / "krotoa-mic-route").read_bytes(), 0o755)
    write_file("usr/local/bin/krotoa-ramble", (term_src / "ramble" / "ramble.py").read_bytes(), 0o755)
    ramble_mk = (term_src / "ramble" / "Makefile").read_bytes()
    write_file("home/krotoa/Makefile", ramble_mk, 0o644)
    write_file("home/krotoa/ramble/Makefile", ramble_mk, 0o644)
    write_file("root/Makefile", ramble_mk, 0o644)
    offline_cache = WORK / "artifacts/offline-ai"
    for bin_name in ("llama-completion", "llama-server", "whisper-cli"):
        if (offline_cache / bin_name).is_file():
            write_file(f"usr/local/bin/{bin_name}", (offline_cache / bin_name).read_bytes(), 0o755)
    for model_name in ("Qwen3-0.6B-Q4_K_M.gguf", "Qwen3-1.7B-Q4_K_M.gguf", "ggml-base.en-q5_1.bin"):
        if (offline_cache / model_name).is_file():
            write_file(
                f"var/lib/krotoa/models/{model_name}",
                (offline_cache / model_name).read_bytes(),
                0o644,
            )
    write_file("usr/local/sbin/krotoa-tty1-banner", (term_src / "krotoa-tty1-banner").read_bytes(), 0o755)
    symlink_force("/usr/local/sbin/krotoa-tty1-banner", "usr/local/bin/krotoa-tty1-banner")
    write_file("opt/krotoa-terminal/krotoa_keyboard.py", (term_src / "krotoa_keyboard.py").read_bytes(), 0o755)
    write_file("usr/local/bin/krotoa-terminal-session", (term_src / "krotoa-terminal-session").read_bytes(), 0o755)
    write_file("usr/local/sbin/krotoa-ui", (term_src / "krotoa-ui").read_bytes(), 0o755)
    write_file("etc/krotoa/openbox.xml", (term_src / "openbox.xml").read_bytes(), 0o644)
    write_file("etc/X11/xorg.conf.d/20-krotoa-framebuffer.conf", (term_src / "20-krotoa-framebuffer.conf").read_bytes(), 0o644)
    write_file("etc/systemd/system/krotoa-terminal.service", (term_src / "krotoa-terminal.service").read_bytes(), 0o644)

    # Create unprivileged sudo user 'krotoa' with same SSH key
    chroot_run(["sh", "-c", "id -u krotoa >/dev/null 2>&1 || useradd -m -s /bin/bash -G sudo,netdev,bluetooth,video,input,audio,tty krotoa"])
    chroot_run(["usermod", "-aG", "sudo,netdev,bluetooth,video,input,audio,tty", "krotoa"])
    write_file("etc/sudoers.d/90-krotoa-nopasswd", "krotoa ALL=(ALL) NOPASSWD:ALL\n", 0o440)
    kssh = ROOTFS / "home/krotoa/.ssh"
    kssh.mkdir(parents=True, exist_ok=True)
    (kssh / "authorized_keys").write_text(SSH_PUBKEY)
    os.chmod(kssh, 0o700)
    os.chmod(kssh / "authorized_keys", 0o600)
    chroot_run(["chown", "-R", "krotoa:krotoa", "/home/krotoa"])

    # Mask systemd-backlight so krotoa-console.service owns brightness cleanly
    symlink_force("/dev/null", "etc/systemd/system/systemd-backlight@.service")

    # Enable required services cleanly
    chroot_run(
        [
            "systemctl",
            "enable",
            "krotoa-console.service",
            "krotoa-terminal.service",
            "krotoa-powerkey.service",
            "krotoa-growfs.service",
            "krotoa-modules.service",
            "krotoa-radio.service",
            "krotoa-usb.service",
            "krotoa-ssh-keys.service",
            "ssh.service",
            "iwd.service",
            "NetworkManager.service",
            "ModemManager.service",
            "systemd-resolved.service",
            "systemd-timesyncd.service",
            "bluetooth.service",
        ]
    )

    # Manual sharing remains available, but must not drain the battery at boot.
    chroot_run(['systemctl', 'disable', 'krotoa-hotspot.service'])

    # Clean apt caches & logs
    for p in (ROOTFS / "var/cache/apt/archives").glob("*.deb"):
        p.unlink()
    for p in (ROOTFS / "var/lib/apt/lists").iterdir():
        if p.is_file():
            p.unlink()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if ROOTFS.exists():
        shutil.rmtree(ROOTFS)
    ROOTFS.mkdir(parents=True)

    binfmt_dir = Path("/proc/sys/fs/binfmt_misc")
    handler = binfmt_dir / "krotoa-arm64-build"
    own_handler = False
    if subprocess.run(["mountpoint", "-q", str(binfmt_dir)]).returncode != 0:
        subprocess.run(["mount", "-t", "binfmt_misc", "binfmt_misc", str(binfmt_dir)], check=True)
    if not handler.exists():
        subprocess.run(["python3", "/work/tools/register_binfmt.py", "krotoa-arm64-build"], check=True)
        own_handler = True

    try:
        print("==> Running single-pass mmdebstrap (Debian 12 Bookworm ARM64 minbase)...")
        subprocess.run(
            [
                "mmdebstrap",
                "--variant=minbase",
                "--arch=arm64",
                "--components=main,contrib,non-free-firmware",
                "--aptopt=APT::Install-Recommends \"false\"",
                f"--include={','.join(PACKAGES)}",
                "bookworm",
                str(ROOTFS),
                "https://deb.debian.org/debian",
            ],
            check=True,
        )

        extract_hardware_assets_and_build_modules_json()
        configure_system()

        # Verify wifi-files.sha256 and validate_modem_storage.py right inside chroot!
        print("==> Validating firmware & private modem storage hashes inside rootfs...")
        chroot_run(["sh", "-c", "sha256sum -c /usr/local/share/krotoa/wifi-files.sha256 >/dev/null"])
        chroot_run(["/usr/bin/python3", "/usr/local/libexec/krotoa/validate_modem_storage.py"])

        ext4_img = OUT / "krotoa-0.0.1.ext4"
        sparse_img = OUT / "krotoa-0.0.1.sparse.img"
        for p in (ext4_img, sparse_img):
            if p.exists():
                p.unlink()

        print("==> Packing U-Boot-compatible ext4 + Android sparse image...")
        subprocess.run(
            [
                "/sbin/mke2fs",
                "-t", "ext4",
                "-b", "4096",
                "-O", "^metadata_csum_seed,^orphan_file",
                "-L", ROOT_LABEL,
                "-d", str(ROOTFS),
                str(ext4_img),
                "2048M",
            ],
            check=True,
        )
        subprocess.run(["/sbin/e2fsck", "-fy", str(ext4_img)], check=True)
        subprocess.run(["img2simg", str(ext4_img), str(sparse_img)], check=True)

        uid = int(os.environ.get("HOST_UID", "1000"))
        gid = int(os.environ.get("HOST_GID", "1000"))
        for p in (OUT, ext4_img, sparse_img):
            os.chown(p, uid, gid)

        shutil.rmtree(ROOTFS)
        for p in (ext4_img, sparse_img):
            h = hashlib.sha256(p.read_bytes()).hexdigest()
            print(f"Built {p.name}: {p.stat().st_size / (1024*1024):.1f} MiB (sha256={h})")
    finally:
        if own_handler and handler.exists():
            handler.write_text("-1\n")


if __name__ == "__main__":
    main()
