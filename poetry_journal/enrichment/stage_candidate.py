"""Stage a verified tool-port candidate alongside the active kyrios SD kernel."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def put(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"An existing candidate file differs: {path}")
    else:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        try:
            os.replace(out.name, path)
        finally:
            Path(out.name).unlink(missing_ok=True)
    if path.read_bytes() != data:
        raise OSError(f"Candidate readback differs: {path}")


def stage(mount, folder, image):
    fs = subprocess.check_output(["findmnt", "--mountpoint", str(mount), "-no", "FSTYPE"], text=True).strip()
    if fs != "vfat" or not (mount / "bcm2712-rpi-5-b.dtb").is_file():
        raise ValueError("Select the mounted Pi 5 FAT boot partition")
    active = (mount / "config.txt").read_bytes()
    if len(re.findall(rb"(?m)^kernel=kyrios-standalone\.img\r?$", active)) != 1:
        raise ValueError("The selected partition does not select the standalone kyrios kernel")
    active_image = sha((mount / "kyrios-standalone.img").read_bytes())
    b = json.loads((folder / "benchmark-results.json").read_bytes())
    ports = json.loads((folder / "port-run-host.json").read_bytes())
    replay = json.loads((folder / "port-replay-host.json").read_bytes())
    if (
        b["passed"] != b["total"]
        or b["graph_schema"] != "passed"
        or any(not x["passed"] for x in b.get("journal_spot_checks", []))
        or replay["second_replay_added_documents"] != 0
        or ports["calls"] != replay["calls"]
        or len(ports["calls"]) != sum(b["journal_calls"].values())
    ):
        raise ValueError("Benchmark, native dispatch or replay verification is incomplete")
    raw = image.read_bytes()
    filename = "kyrios-tools-" + sha(raw)[:12] + ".img"
    config = active.replace(b"kernel=kyrios-standalone.img", b"kernel=" + filename.encode("ascii"))
    dest = mount / "kyrios-tools" / b["run"]
    dest.mkdir(parents=True, exist_ok=True)
    details = {
        "run": b["run"],
        "kernel_file": filename,
        "kernel_sha256": sha(raw),
        "active_kernel": "kyrios-standalone.img",
        "active_kernel_sha256": active_image,
        "active_config_sha256": sha(active),
        "candidate_config_sha256": sha(config),
        "overlay_sha256": sha((folder / "enrichment.json").read_bytes()),
        "benchmark_passed": b["passed"],
        "benchmark_total": b["total"],
        "host_calls": len(ports["calls"]),
        "host_ports": ports["ports"],
    }
    put(mount / filename, raw)
    put(dest / "candidate-config.txt", config)
    put(dest / "manifest.json", (json.dumps(details, indent=2) + "\n").encode())
    os.sync()
    if (
        (mount / filename).read_bytes() != raw
        or (mount / "config.txt").read_bytes() != active
        or sha((mount / "kyrios-standalone.img").read_bytes()) != active_image
    ):
        raise OSError("Final boot selector and kernel verification failed")
    put(
        folder / "sd-staging.json",
        (json.dumps(dict(details, card_directory=str(dest)), indent=2) + "\n").encode(),
    )
    print(f"Verified candidate {mount/filename} and {dest/'candidate-config.txt'}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mount", type=Path)
    p.add_argument("run", type=Path)
    p.add_argument("image", type=Path)
    a = p.parse_args()
    stage(a.mount.resolve(), a.run, a.image)
