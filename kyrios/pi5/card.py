"""Stage and verify the standalone Pi 5 boot files on an already mounted FAT partition."""
import argparse
import hashlib
import os
import subprocess
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

ROOT = Path(__file__).resolve().parents[1]
KERNEL = "kyrios-standalone.img"
KEYDIR = Path("kyrios-ssh")


def public_line(key):
    return key.public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH)


def atomic_write(path, data):
    if path.is_file() and path.read_bytes() == data:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix=".kyrios-", delete=False, dir=path.parent) as tmp:
        scratch = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.replace(scratch, path)
        finally:
            scratch.unlink(missing_ok=True)


def inputs():
    files = {KERNEL: (ROOT / "_build/standalone" / KERNEL).read_bytes(),
             "kyrios-cmdline.txt": (ROOT / "boot/kyrios-cmdline.txt").read_bytes()}
    for line in (ROOT / "pi5/firmware.sha256").read_text().splitlines():
        digest, name = line.split()
        data = (ROOT / "_build/deps/pi5-boot" / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Device tree bundle checksum mismatch for {name}")
        files[name] = data
    return files


def stage(mount, client_pub, verify_only):
    boot = (ROOT / "boot/config.txt").read_bytes()
    files = inputs()
    bench = client_pub.read_bytes()
    if not isinstance(serialization.load_ssh_public_key(bench), Ed25519PublicKey):
        raise ValueError("An OpenSSH Ed25519 public key is required")
    files[KEYDIR / "bench.pub"] = bench
    host_path = mount / KEYDIR / "host.der"
    if host_path.is_file() or verify_only:
        host = serialization.load_der_private_key(host_path.read_bytes(), password=None)
        if not isinstance(host, Ed25519PrivateKey):
            raise ValueError("The card's SSH host identity must be Ed25519")
    else:
        host = Ed25519PrivateKey.generate()
        files[KEYDIR / "host.der"] = host.private_bytes(
            serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    files[KEYDIR / "host.pub"] = public_line(host.public_key()) + b" kyrios\n"

    config = mount / "config.txt"
    if not verify_only:
        previous = config.read_bytes()
        if previous != boot and not (mount / "config.txt.before-standalone").exists():
            atomic_write(mount / "config.txt.before-standalone", previous)
        for name, data in files.items():
            dest = mount / name
            if isinstance(name, str) and dest.is_file() and dest.read_bytes() != data:
                backup = mount / "kyrios-backup" / name
                if not backup.exists():
                    atomic_write(backup, dest.read_bytes())
            atomic_write(dest, data)
        os.sync()
        for name, expected in files.items():
            if (mount / name).read_bytes() != expected:
                raise OSError(f"Card verification failed for {name}")
        atomic_write(config, boot)
        os.sync()
    files["config.txt"] = boot
    for name, expected in files.items():
        if (mount / name).read_bytes() != expected:
            raise OSError(f"Card verification failed for {name}")
    print(f"{KERNEL}  {len(files[KERNEL])} bytes  SHA256 {hashlib.sha256(files[KERNEL]).hexdigest()}")
    print("SSH host identity", flush=True)
    subprocess.run(["ssh-keygen", "-lf", mount / KEYDIR / "host.pub"], check=True)
    print("Installed client public key", flush=True)
    subprocess.run(["ssh-keygen", "-lf", mount / KEYDIR / "bench.pub"], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="read back the already staged boot files")
    parser.add_argument("mount", type=Path)
    parser.add_argument("public_key", type=Path, nargs="?", default=Path.home() / ".ssh/id_ed25519.pub")
    args = parser.parse_args()
    mount = args.mount.resolve()
    fs = subprocess.run(["findmnt", "--mountpoint", str(mount), "--noheadings", "--output", "FSTYPE"],
                        capture_output=True, text=True).stdout.strip()
    if fs != "vfat" or not (mount / "bcm2712-rpi-5-b.dtb").is_file() or not (mount / "config.txt").is_file():
        parser.exit(1, f"{mount} must be a mounted Pi 5 FAT boot partition\n")
    try:
        stage(mount, args.public_key, args.verify)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"SD verification or staging failed: {exc}\n")
