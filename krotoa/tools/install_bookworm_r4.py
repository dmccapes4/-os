#!/usr/bin/env python3
"""Install the reviewed Bookworm R4 pair on Krotoa only; no automatic reboot.

Default is a read-only preflight. Motorola refused the userdata write on the
recorded installation attempt. --install is now disabled before any device
operation; use install_bookworm_rescue.py through the verified RAM rescue.
The original command implementation remains here for the historical receipt.
"""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SERIAL = "ZL8324ZNRK"
IMAGES = {
    "userdata": ("artifacts/base-20261207-r4/krotoa-bookworm-4g.sparse.img",
                 488670984,
                 "d80b32294f33da17d83a015143ce8aebfe268b49988ced38e3bd2a5b71311fb7"),
    "boot_b": ("artifacts/boot-20261207-r1/boot-b-krotoa-bookworm.img",
               1478656,
               "4a8cfd6d6e865a1015ea1a1d208b2c0e398278fe922fe1ad25d525fd83b4c3c9"),
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true")
    args = parser.parse_args()
    if args.install:
        parser.error("Motorola refused userdata flashing; this route is disabled. Use the verified RAM-rescue installer.")
    if not (ROOT / IMAGES['userdata'][0]).is_file():
        parser.error('Historical R4 image was retired during cleanup. See config/retained-backups.json for the retained Krotoa baseline.')
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    receipt = ROOT / "evidence" / f"bookworm-install-{stamp}.json"
    record = {"target_serial": SERIAL, "install_requested": args.install,
              "started_utc": stamp, "commands": [], "status": "preflight"}

    def save():
        receipt.write_text(json.dumps(record, indent=2) + "\n")

    def run(command, timeout=15):
        proc = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
        row = {"argv": command, "returncode": proc.returncode,
               "stdout": proc.stdout, "stderr": proc.stderr}
        record["commands"].append(row)
        save()
        if proc.returncode or re.search(r"\bFAILED\b", proc.stdout + proc.stderr):
            raise RuntimeError(f"Command failed: {command}; see {receipt}")
        return proc.stdout + proc.stderr

    try:
        for partition, (name, size, sha) in IMAGES.items():
            path = ROOT / name
            if path.stat().st_size != size or digest(path) != sha:
                raise RuntimeError(f"Candidate integrity failure: {partition}")
        backup = ROOT / "artifacts/installation/pre-bookworm-20261207"
        manifest = json.loads((backup / "manifest.json").read_text())
        if manifest["target_serial"] != SERIAL:
            raise RuntimeError("Wrong rollback target")
        for name, metadata in manifest["files"].items():
            path = backup / name
            if path.stat().st_size != metadata["bytes"] or digest(path) != metadata["sha256"]:
                raise RuntimeError(f"Rollback integrity failure: {name}")
        checked = json.loads((ROOT / "evidence/pre-bookworm-backup-validation-20261207.json").read_text())
        if checked["old_root_archive_full_read"] != "pass":
            raise RuntimeError("Rollback archive was not fully validated")
        listing = run(["fastboot", "devices", "-l"])
        devices = [line.split()[0] for line in listing.splitlines()
                   if len(line.split()) >= 2 and line.split()[1] == "fastboot"]
        if devices.count(SERIAL) != 1:
            raise RuntimeError("Exact Motorola serial is absent or ambiguous")

        def getvar(key):
            output = run(["fastboot", "-s", SERIAL, "getvar", key])
            found = re.search(r"(?:\(bootloader\)\s*)?" + re.escape(key) + r":\s*(\S+)", output)
            if not found:
                raise RuntimeError(f"Missing fastboot response: {key}")
            return found.group(1)

        expected = {"serialno": SERIAL, "product": "fogona", "current-slot": "b",
                    "securestate": "flashing_unlocked"}
        for key, value in expected.items():
            if getvar(key) != value:
                raise RuntimeError(f"Device preflight failed: {key}")
        if int(getvar("partition-size:boot_b"), 16) != 0x6000000:
            raise RuntimeError("Unexpected boot_b size")
        if int(getvar("partition-size:userdata"), 16) != 0xccc9fb000:
            raise RuntimeError("Unexpected userdata size")
        voltage = int(getvar("battery-voltage"))
        if not 3700 <= voltage <= 4500:
            raise RuntimeError("Battery voltage outside installation preflight range")
        record["battery_millivolts"] = voltage
        record["images"] = IMAGES
        record["backup_manifest_sha256"] = digest(backup / "manifest.json")
        record["status"] = "preflight_passed"
        save()
        if args.install:
            run(["fastboot", "-s", SERIAL, "erase", "userdata"], timeout=120)
            for partition, (name, _, _) in IMAGES.items():
                print(f"Writing {partition} on {SERIAL}", flush=True)
                run(["fastboot", "-s", SERIAL, "flash", partition, str(ROOT / name)], timeout=240)
            record["status"] = "images_flashed_not_yet_boot_verified"
            save()
        print(json.dumps({"status": record["status"], "receipt": str(receipt)}, indent=2))
    except Exception as exc:
        record["status"] = "stopped"
        record["error"] = str(exc)
        save()
        raise


if __name__ == "__main__":
    main()
