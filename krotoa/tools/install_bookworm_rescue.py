#!/usr/bin/env python3
"""Pinned Krotoa R4 install through the physically verified RAM rescue session.

Replaces userdata and boot_b only. Requires --install, exact serial/PARTUUIDs,
unmounted target partitions, checked rollback archive and pinned image hashes.
Streams gzip over SSH, then independently hashes every written byte on-device.
Leaves the new root filesystem unmounted and does not reboot.
"""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

if not __debug__:
    raise SystemExit("Refusing optimized Python: installation integrity assertions must remain enabled")

ROOT = Path(__file__).resolve().parents[1]
SERIAL = "ZL8324ZNRK"
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
       "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=3",
       "-o", "StrictHostKeyChecking=yes", "-o",
       f"UserKnownHostsFile={ROOT}/artifacts/installation/rescue-install-known-hosts-20261207",
       "root@172.16.43.1"]


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true", required=True)
    parser.parse_args()
    if not (ROOT / 'artifacts/base-20261207-r4/krotoa-bookworm-4g.ext4').is_file():
        parser.error('Historical R4 installation input was retired during cleanup. See config/retained-backups.json and tools/flash_krotoa.py for the retained Krotoa baseline.')
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    receipt = ROOT / "evidence" / f"bookworm-rescue-install-{now}.json"
    record = {"serial": SERIAL, "steps": [], "status": "preflight"}

    def save():
        receipt.write_text(json.dumps(record, indent=2) + "\n")

    def remote(command, timeout=30):
        p = subprocess.run(SSH + [command], capture_output=True, text=True, timeout=timeout)
        record["steps"].append({"command": command, "returncode": p.returncode,
                                "stdout": p.stdout, "stderr": p.stderr})
        save()
        if p.returncode:
            raise RuntimeError(f"Remote command failed; see {receipt}")
        return p.stdout

    def stream(path, device, expected):
        command = f"set -eu; set -o pipefail; gzip -d | dd of={device} bs=1M iflag=fullblock conv=fsync"
        print(f"Writing verified image to {device}", flush=True)
        with path.open("rb") as source:
            compressor = subprocess.Popen(["gzip", "-1", "-c"], stdin=source, stdout=subprocess.PIPE,
                                          stderr=subprocess.DEVNULL)
            writer = subprocess.Popen(SSH + [command], stdin=compressor.stdout,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            compressor.stdout.close()
            try:
                out, err = writer.communicate(timeout=240)
                compress_status = compressor.wait(timeout=10)
            finally:
                if writer.poll() is None:
                    writer.kill(); writer.wait()
                if compressor.poll() is None:
                    compressor.kill(); compressor.wait()
        record["steps"].append({"command": command, "source": str(path.relative_to(ROOT)),
                                "bytes": path.stat().st_size, "sha256": expected,
                                "returncode": writer.returncode, "gzip_returncode": compress_status,
                                "stdout": out.decode(), "stderr": err.decode()})
        save()
        if writer.returncode or compress_status:
            raise RuntimeError("Image stream failed; target is incomplete; remain in rescue")
        count = path.stat().st_size // 1048576
        if count * 1048576 != path.stat().st_size:
            raise RuntimeError("Readback requires whole MiB image")
        got = remote(f"set -o pipefail; dd if={device} bs=1M count={count} iflag=fullblock | sha256sum", 180)
        if got.split()[0] != expected:
            raise RuntimeError(f"Full readback hash mismatch on {device}")
        print(f"Complete byte-for-byte readback passed: {device}", flush=True)

    try:
        raw = ROOT / "artifacts/base-20261207-r4/krotoa-bookworm-4g.ext4"
        raw_sha = "6d7b71b42fd3fa29b083f82259fa40e409ddebf299a78ac70624c06424a49819"
        boot = ROOT / "artifacts/boot-20261207-r2/boot-b-krotoa-bookworm.img"
        assert raw.stat().st_size == 4294967296 and sha(raw) == raw_sha
        assert boot.stat().st_size == 1478656
        assert sha(boot) == "786fa29dd9d95f251991d956b52ccedd829d7bf4fec5fd0ae261f7fa68bfc21b"
        backup = ROOT / "artifacts/installation/pre-bookworm-20261207"
        manifest = json.loads((backup / "manifest.json").read_text())
        assert manifest["target_serial"] == SERIAL
        for name, info in manifest["files"].items():
            assert (backup / name).stat().st_size == info["bytes"]
            assert sha(backup / name) == info["sha256"]
        validated = json.loads((ROOT / "evidence/pre-bookworm-backup-validation-20261207.json").read_text())
        assert validated["old_root_archive_full_read"] == "pass"
        # Resolve PARTUUIDs through sysfs; no reliance on persistent Linux letters.
        preflight = r'''set -eu
test "$(head -n 1 /etc/krotoa-build-id)" = rescue-20261207-r2
test "$(tr -d '\000' </proc/device-tree/serial-number)" = ZL8324ZNRK
test "$(cat /sys/kernel/reboot/mode)" = warm
if grep -Eq '^/dev/sd|^/dev/disk|^/dev/mapper' /proc/mounts; then exit 2; fi
for spec in ca656aaf-7ddd-7711-dcdd-50735f45bdf1:userdata 4e175751-08ef-3b45-e032-b418170390e3:boot_b; do
  uuid=${spec%:*}; name=${spec#*:}; found=0
  for entry in /sys/class/block/*/uevent; do
    if grep -qx "PARTUUID=$uuid" "$entry"; then
      grep -qx "PARTNAME=$name" "$entry"
      dev=$(sed -n 's/^DEVNAME=//p' "$entry")
      test -b "/dev/$dev"
      echo "$name=/dev/$dev"
      found=$((found+1))
    fi
  done
  test "$found" -eq 1
done'''
        paths = dict(line.split("=", 1) for line in remote(preflight).splitlines())
        for dev in paths.values():
            assert dev.startswith("/dev/sd") and shlex.quote(dev) == dev
        sizes = remote(f"blockdev --getsize64 {paths['userdata']}; blockdev --getsize64 {paths['boot_b']}")
        assert [int(x) for x in sizes.split()] == [0xccc9fb000, 0x6000000]
        padded = ROOT / "artifacts/installation/boot-b-bookworm-r2-padded.img"
        with padded.open("xb") as f:
            f.write(boot.read_bytes()); f.truncate(0x6000000)
        boot_sha = sha(padded)
        record["resolved_partitions"] = paths
        record["status"] = "installing"
        save()
        stream(raw, paths["userdata"], raw_sha)
        remote(f"e2fsck -fn {paths['userdata']}", 120)
        stream(padded, paths["boot_b"], boot_sha)
        record["status"] = "installed_both_images_full_readback_passed_not_yet_booted"
        save()
        print(json.dumps({"status": record["status"], "receipt": str(receipt)}, indent=2))
    except Exception as exc:
        record["status"] = "stopped"
        record["error"] = str(exc)
        save()
        raise


if __name__ == "__main__":
    main()
