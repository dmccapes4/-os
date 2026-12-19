#!/usr/bin/env python3
"""Preflight or install Krotoa's temporary SMS/BLE appliance service."""
import argparse
import io
from pathlib import Path
import re
import shlex
import subprocess
import tarfile


ROOT = Path(__file__).resolve().parents[2]
SERIAL = "ZL8324ZNRK"
REEF_SERIAL = "ZL8326FWKM"
KNOWN_HOSTS = ROOT / "krotoa/config/krotoa-known-hosts-20261212"
PHONE = [
    "ssh", "-F", "/dev/null", "-i", str(Path.home() / ".ssh/id_ed25519"),
    "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
    "-o", "StrictHostKeyChecking=yes", "-o", "UserKnownHostsFile=" + str(KNOWN_HOSTS),
    "root@172.16.43.1",
]
FILES = {
    "krotoa/network-rootfs/usr/local/sbin/krotoa-sms-ble": "usr/local/sbin/krotoa-sms-ble",
    "krotoa/network-rootfs/etc/systemd/system/krotoa-sms-ble.service":
        "etc/systemd/system/krotoa-sms-ble.service",
}


def remote(command, data=None, timeout=60, check=True):
    result = subprocess.run(PHONE + [command], input=data, capture_output=True, timeout=timeout)
    if check and result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace").strip())
    return result


def read_text(command):
    return remote(command).stdout.decode(errors="replace").strip()


def reject_wrong_fastboot_target():
    try:
        result = subprocess.run(["fastboot", "devices"], capture_output=True,
                                text=True, timeout=5)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return
    serials = {line.split()[0] for line in result.stdout.splitlines() if line.split()}
    if REEF_SERIAL in serials:
        raise RuntimeError(
            f"Reef ({REEF_SERIAL}) is connected in fastboot, not Krotoa ({SERIAL}). "
            "No changes made; do not install Krotoa files on Reef."
        )
    if SERIAL in serials:
        raise RuntimeError(
            f"Krotoa ({SERIAL}) is connected in fastboot and cannot answer SSH. "
            "Boot its installed Debian system, then rerun the preflight."
        )


def preflight(address):
    reject_wrong_fastboot_target()
    identity = read_text(
        "printf 'hostname='; hostname; printf '\\nserial='; "
        "tr -d '\\000' </sys/firmware/devicetree/base/serial-number; "
        "printf '\\nos='; . /etc/os-release; printf '%s %s' \"$ID\" \"$VERSION_ID\""
    )
    expected = "hostname=krotoa\nserial=" + SERIAL + "\nos=debian 12"
    if identity != expected:
        raise RuntimeError("wrong or unexpected target:\n" + identity)
    tools = read_text("command -v mmcli bluetoothctl python3; mmcli -L")
    if "/Modem/" not in tools:
        raise RuntimeError("Krotoa has no ModemManager modem")
    messaging = remote("mmcli -m any --messaging-status", check=False)
    if messaging.returncode:
        raise RuntimeError("ModemManager SMS messaging is not ready:\n" +
                           messaging.stderr.decode(errors="replace").strip())
    modem = read_text("mmcli -m any -K")
    if not re.search(r"modem\.generic\.state\s*:\s*'?((registered)|(connected))'?\s*$",
                     modem, re.MULTILINE):
        raise RuntimeError("SIM/modem is not registered or connected:\n" + modem)
    controller = remote("bluetoothctl show", check=False)
    if controller.returncode or "Controller " not in controller.stdout.decode(errors="replace"):
        raise RuntimeError("Krotoa's BlueZ controller is not ready")
    peer = remote("bluetoothctl info " + shlex.quote(address), check=False)
    print(identity)
    print(tools)
    print(messaging.stdout.decode(errors="replace").strip())
    print(modem)
    if peer.returncode:
        print("BLE peer is not yet known to BlueZ; the service will keep retrying the explicit address.")
    else:
        print(peer.stdout.decode(errors="replace").strip())
    print("Preflight passed. No files or device settings changed.")


def archive():
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for source, destination in FILES.items():
            content = (ROOT / source).read_bytes()
            item = tarfile.TarInfo(destination)
            item.mode = 0o755 if "/sbin/" in destination else 0o644
            item.size = len(content)
            tar.addfile(item, io.BytesIO(content))
    return buffer.getvalue()


def install(address):
    paths = " ".join(shlex.quote("/" + path) for path in FILES.values())
    remote(
        "backup=/var/backups/krotoa-sms-ble; mkdir -p \"$backup\"; "
        "for path in " + paths + "; do "
        "if test -f \"$path\" && ! test -e \"$backup$path\"; then "
        "mkdir -p \"$backup$(dirname \"$path\")\"; cp -p \"$path\" \"$backup$path\"; fi; done"
    )
    remote("tar -xzf - -C /", archive())
    config = (
        "# Temporary Krotoa SMS/BLE appliance profile.\n"
        f"BLE_ADDRESS={address}\n"
        "MODEM=any\nSMS_TRIGGER=hey\nSMS_REPLY=sup\n"
        "POLL_SECONDS=3\nBLE_RECONNECT_SECONDS=10\n"
    ).encode()
    remote("install -m 600 /dev/stdin /etc/default/krotoa-sms-ble", config)
    remote("systemctl daemon-reload; systemctl enable --now krotoa-sms-ble.service")
    status = read_text("systemctl --no-pager --full status krotoa-sms-ble.service; "
                       "journalctl -u krotoa-sms-ble.service -n 20 --no-pager")
    print(status)
    print("Installed without flashing. Existing carrier, APN, modem storage and phone data were preserved.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ble-address", required=True,
                        help="exact BLE peer address, e.g. B8:27:EB:0B:38:78")
    parser.add_argument("--install", action="store_true",
                        help="install after passing preflight; omit for read-only preflight")
    args = parser.parse_args()
    address = args.ble_address.strip().upper()
    if not re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", address) or address in {
        "00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF"
    }:
        raise SystemExit("invalid BLE address")
    preflight(address)
    if args.install:
        install(address)


if __name__ == "__main__":
    main()

