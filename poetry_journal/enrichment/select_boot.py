"""Select the tested sequential-ingestion image on the mounted kyrios boot partition."""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from boot_ingest import SNAPSHOT
from ports import KERNEL, digest
from run import require, save
from stage_candidate import put

sys.path.insert(0, str(KERNEL / "pi5"))
from card import atomic_write


def select(mount, folder, image, rebuild):
    fs = subprocess.check_output(["findmnt", "--mountpoint", str(mount), "-no", "FSTYPE,UUID"],
                                 text=True).split()
    require(len(fs) == 2 and fs[0] == "vfat" and (mount / "bcm2712-rpi-5-b.dtb").is_file(),
            "Expected a mounted Pi 5 FAT boot partition")
    expected_key = json.loads(SNAPSHOT.read_bytes())["host_key_ed25519"]
    fingerprint = subprocess.check_output(["ssh-keygen", "-lf", mount / "kyrios-ssh/host.pub"], text=True).split()[1]
    require(fingerprint == expected_key, "The card's SSH identity differs from kyrios")
    proof = json.loads((folder / "boot-receipt.json").read_bytes())
    restart = json.loads((folder / "restart-check.json").read_bytes())
    require(proof["run"] == restart["run"] and proof["rho_clock"] == "off" and proof["rho_events"] == 0
            and proof["journal_spot_checks"] and all(i["passed"] for i in proof["journal_spot_checks"])
            and restart["pages"] == len(proof["pages"]) and restart["calls"] == len(proof["calls"])
            and restart["repeat_added_documents"] == 0 and restart["repeated_inferences"] == 0
            and restart["stale_admission_refused"] and restart["preload_refused"], "Incomplete boot rehearsal")
    require(restart["native_library_sha256"] == digest((KERNEL / "_build/host/libkyrios-tools.so").read_bytes()),
            "The native library changed after the restart check")
    raw = image.read_bytes()
    require(raw and rebuild.read_bytes() == raw, "The two Pi builds differ")
    version = digest(raw)
    name = "kyrios-seq-" + version[:12] + ".img"
    dest = mount / "kyrios-tools" / ("sequential-" + version[:12])
    active_path = mount / "config.txt"
    active = active_path.read_bytes()
    backup = dest / "previous-config.txt"
    previous = backup.read_bytes() if backup.exists() else active
    kernels = re.findall(rb"(?m)^kernel=([^\r\n]+)", previous)
    require(kernels == [b"kyrios-standalone.img"], "Unrecognized rollback boot selector")
    config = previous.replace(b"kernel=kyrios-standalone.img", b"kernel=" + name.encode())
    require(active in (previous, config), "Active boot selector changed since the backup")
    old_image = mount / kernels[0].decode()
    rollback_sha = digest(old_image.read_bytes())
    dest.mkdir(parents=True, exist_ok=True)
    put(backup, previous)
    put(folder / "previous-config.txt", previous)
    put(mount / name, raw)
    put(dest / "selected-config.txt", config)
    os.sync()
    require((mount / name).read_bytes() == raw and backup.read_bytes() == previous and
            active_path.read_bytes() == active, "Card changed during staging")
    atomic_write(active_path, config)
    os.sync()
    require(active_path.read_bytes() == config and (mount / name).read_bytes() == raw and
            digest(old_image.read_bytes()) == rollback_sha, "Boot selector or image failed final readback")
    receipt = dict(card_uuid=fs[1], host_key=fingerprint, kernel=name, kernel_sha256=version,
                   config_sha256=digest(config), rollback_kernel=old_image.name, rollback_kernel_sha256=rollback_sha,
                   rollback_config=str(backup.relative_to(mount)), rollback_config_sha256=digest(previous),
                   bench_run=proof["run"], bench_boot=proof["boot"], physical_boot_verified=False)
    save(folder / "sd-activation.json", receipt)
    print(f"Selected and read back {name} on {fs[1]}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("mount", "run_folder", "image", "rebuild"):
        parser.add_argument(arg, type=Path)
    a = parser.parse_args()
    select(a.mount.resolve(), a.run_folder, a.image, a.rebuild)
