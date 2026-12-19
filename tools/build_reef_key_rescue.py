#!/usr/bin/env python3
"""Build a RAM-only Reef rescue that accepts one explicitly supplied SSH key.

This only creates a host artifact. It does not access, flash, or reboot a phone.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT.parent / "star_learning/kangaroo_park/device_build/power/"
          "recovery-20261211")
MKIMAGE = ROOT / "krotoa/build/uboot-maintenance/tools/mkimage"
DTC = ROOT / "krotoa/build/uboot-maintenance/scripts/dtc/dtc"
DEFAULT_OUTPUT = ROOT / "krotoa/artifacts/reef-key-rescue-current.itb"
EXPECTED = {
    "kernel.gz": "d5493030ca05cb7e0da0cfb5f4b5e72baae64f17d3e584900193ee726c54ed0e",
    "fogona.dtb": "8704ac29db2a33c2abc548e233f35888cb380f4e325b2558aa1b06a23c5bc7c4",
    "rescue-initramfs.cpio.gz":
        "e4bfff9c98d64005e86bfc761baec0b503c198528ee34e7483353c185e52a60d",
    "rescue.its": "b04d9375abeffde6c84c59661b2f5a82b6562567b9f6b789a137cc97bcd51ad4",
}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def checked_source(name):
    path = SOURCE / name
    if not path.is_file():
        raise RuntimeError("missing recovery source: " + str(path))
    actual = sha256(path)
    if actual != EXPECTED[name]:
        raise RuntimeError(f"recovery source changed: {name} ({actual})")
    return path


def public_key(path):
    raw = path.read_text().strip()
    if "\n" in raw or not re.fullmatch(r"ssh-ed25519 [A-Za-z0-9+/=]+(?: .*)?", raw):
        raise RuntimeError("public key must be one OpenSSH ED25519 key")
    result = subprocess.run(["ssh-keygen", "-lf", str(path)], capture_output=True,
                            text=True, check=True)
    match = re.search(r"SHA256:[A-Za-z0-9+/]+", result.stdout)
    if not match:
        raise RuntimeError("could not read public-key fingerprint")
    return (raw + "\n").encode(), match.group(0)


def extract_initramfs(source, destination):
    # unmkinitramfs handles the source's concatenated cpio members. A plain
    # `cpio -i` stops at the first TRAILER!!! and would omit the pinned SSH
    # host key appended in the second member.
    result = subprocess.run(
        ["unmkinitramfs", str(source), str(destination)],
        capture_output=True, text=True, check=False,
    )
    if result.returncode:
        raise RuntimeError("failed to extract source rescue initramfs: " +
                           (result.stderr or result.stdout).strip())


def pack_initramfs(source, output):
    find = subprocess.Popen(["find", ".", "-print0"], cwd=source,
                            stdout=subprocess.PIPE)
    sort = subprocess.Popen(["sort", "-z"], cwd=source, stdin=find.stdout,
                            stdout=subprocess.PIPE, env={"LC_ALL": "C"})
    if find.stdout:
        find.stdout.close()
    cpio = subprocess.Popen(
        ["cpio", "--null", "-o", "--format=newc", "--owner=0:0", "--reproducible"],
        cwd=source, stdin=sort.stdout, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    if sort.stdout:
        sort.stdout.close()
    with output.open("wb") as stream:
        gzip = subprocess.Popen(["gzip", "-9n"], stdin=cpio.stdout, stdout=stream)
        if cpio.stdout:
            cpio.stdout.close()
        gzip_status = gzip.wait()
    cpio_error = cpio.stderr.read().decode(errors="replace") if cpio.stderr else ""
    cpio_status = cpio.wait()
    sort_status = sort.wait()
    find_status = find.wait()
    if any((find_status, sort_status, cpio_status, gzip_status)):
        raise RuntimeError("failed to pack rescue initramfs: " + cpio_error.strip())


def build(key_path, output):
    sources = {name: checked_source(name) for name in EXPECTED}
    key, fingerprint = public_key(key_path)
    for tool in (MKIMAGE, DTC):
        if not tool.is_file():
            raise RuntimeError("missing reviewed U-Boot build tool: " + str(tool))
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="reef-key-rescue-") as temporary:
        work = Path(temporary)
        root = work / "rootfs"
        root.mkdir()
        extract_initramfs(sources["rescue-initramfs.cpio.gz"], root)
        authorized = root / "root/.ssh/authorized_keys"
        if not authorized.is_file():
            raise RuntimeError("source rescue has no authorized_keys")
        host_key = root / "etc/ssh/ssh_host_ed25519_key"
        if not host_key.is_file() or sha256(host_key) != \
                "0cd876f7480533e1fc63946e6f012dcdefdeae0beb23c4d9fe3e99569c8d4663":
            raise RuntimeError("source rescue SSH host key missing or changed")
        authorized.write_bytes(key)
        authorized.chmod(0o600)
        repacked = work / "rescue-initramfs.cpio.gz"
        pack_initramfs(root, repacked)
        for name in ("kernel.gz", "fogona.dtb", "rescue.its"):
            shutil.copy2(sources[name], work / name)
        its = work / "rescue.its"
        its_text = its.read_text()
        old_description = "Krotoa RAM-only rescue; pending hardware validation"
        if its_text.count(old_description) != 1:
            raise RuntimeError("unexpected source FIT description")
        its.write_text(its_text.replace(
            old_description, "Reef RAM-only key rescue; storage not mounted"
        ))
        candidate = work / "reef-key-rescue.itb"
        environment = os.environ.copy()
        environment["PATH"] = str(DTC.parent) + os.pathsep + environment.get("PATH", "")
        subprocess.run([str(MKIMAGE), "-f", "rescue.its", str(candidate)],
                       cwd=work, check=True, env=environment)
        subprocess.run([str(MKIMAGE), "-l", str(candidate)], check=True,
                       stdout=subprocess.DEVNULL)
        shutil.copy2(candidate, output)
        manifest = {
            "status": "RAM-only rescue; not flashed",
            "target_serial": "ZL8326FWKM",
            "authorized_public_key": fingerprint,
            "source_directory": str(SOURCE),
            "source_hashes": EXPECTED,
            "fit_description_relabelled_for_reef": True,
            "image": {
                "file": output.name,
                "bytes": output.stat().st_size,
                "sha256": sha256(output),
            },
            "phone_write_performed": False,
        }
        manifest_path = output.with_suffix(output.suffix + ".json")
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    print(f"Built {output}")
    print(f"Authorized key: {fingerprint}")
    print(f"SHA-256: {manifest['image']['sha256']}")
    print(f"Manifest: {manifest_path}")
    print("No phone access or write was performed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-key", type=Path, required=True,
                        help="new dedicated OpenSSH ED25519 public key")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    build(args.public_key.expanduser().resolve(), args.output.expanduser().resolve())


if __name__ == "__main__":
    main()

