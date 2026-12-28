"""Optional integration of one verified Krotoa backup. No live partition access."""
import gzip
import hashlib
import json
from pathlib import Path
import re


SERIAL = "ZL8324ZNRK"
PHONE = Path(__file__).resolve().parents[2]


def add_board(root, put, enable):
    root = root.resolve(strict=True)
    if root == Path("/"):
        raise ValueError("Expected an extracted Krotoa backup, not /")

    def source(name):
        path = (root / name).resolve(strict=True)
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f"Not in the backup: {name}")
        return path

    manifest = json.loads(source("etc/krotoa/modules.json").read_text())
    if manifest["serial"] != SERIAL:
        raise ValueError("Backup serial does not match Krotoa")
    release = manifest["kernel"]
    if not re.fullmatch(r"[A-Za-z0-9_.+-]+", release) or release.startswith("."):
        raise ValueError("Invalid module directory")
    kernel = source("boot/vmlinuz.gz")
    with gzip.open(kernel, "rb") as stream:
        image = stream.read(128 * 1024 * 1024)
    if image[56:60] != b"ARM\x64" or release.encode() not in image:
        raise ValueError("Kernel and module release mismatch")
    dtb = "boot/dtbs/sm6225-motorola-fogona-krotoa.dtb"
    if source(dtb).read_bytes()[:4] != bytes.fromhex("d00dfeed"):
        raise ValueError("Invalid Krotoa DTB")
    modules = "usr/lib/modules/" + release
    for profile in ("boot", "crypto", "wifi"):
        for entry in manifest["profiles"][profile]:
            path = source(modules + "/" + entry["path"])
            if not path.is_relative_to(root / modules) or hashlib.sha256(
                    path.read_bytes()).hexdigest() != entry["sha256"]:
                raise ValueError("Module did not match manifest")
    radio = source("usr/local/sbin/krotoa-radio").read_text()
    if SERIAL not in radio or release not in radio:
        raise ValueError("Unmatched radio launcher")
    for entry in source("usr/local/share/krotoa/wifi-files.sha256").read_text().splitlines():
        digest, name = entry.split(maxsplit=1)
        if name.startswith("/lib/firmware/"):
            name = "/usr" + name
        if not name.startswith(("/usr/lib/firmware/", "/usr/local/libexec/krotoa/")):
            raise ValueError("Unexpected radio input")
        if hashlib.sha256(source(name[1:]).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Radio checksum mismatch for {name}")
    for name in (dtb, "boot/vmlinuz.gz", "etc/krotoa/modules.json",
                 "usr/local/share/krotoa/wifi-files.sha256"):
        put(name, source(name))
    for tree in (modules, "usr/lib/firmware", "var/lib/tqftpserv"):
        if not (root / tree).is_dir():
            raise ValueError("Missing hardware assets: " + tree)
        for path in (root / tree).rglob("*"):
            if path.is_file() and not path.is_symlink():
                name = str(path.relative_to(root))
                put(name, source(name))
    # Debian's /etc/alternatives links are absent from the hardware backup.
    # Keep the upstream regulatory database together with its matching signature.
    for file in ("regulatory.db", "regulatory.db.p7s"):
        name = "usr/lib/firmware/" + file
        put(name, source(name + "-upstream"))
    # rmtfs and tqftpserv link libqrtr.so.1, distinct from Arch's libqrtr-glib.
    put("usr/lib/libqrtr.so.1", source("usr/lib/aarch64-linux-gnu/libqrtr.so.1"))
    for file in ("rmtfs", "tqftpserv"):
        name = "usr/local/libexec/krotoa/" + file
        put(name, source(name), 0o755)
    put("usr/local/sbin/krotoa-radio", radio, 0o755)
    for file in ("modem_fs1", "modem_fs2", "modem_fsc", "modem_fsg"):
        name = "var/lib/krotoa/modem-storage/" + file
        path = source(name)
        if not 0 < path.stat().st_size <= 16 * 1024 * 1024:
            raise ValueError("Invalid modem state")
        if file == "modem_fsg" and hashlib.sha256(path.read_bytes()).hexdigest() != (
                "b8d4c7eef11c18b484ab4b266af8bb97ceebf6d50aa760c5f8008139c4616165"):
            raise ValueError("Unrecognized Krotoa factory FSG")
        put(name, path, 0o600)
    put("etc/tmpfiles.d/krotoa-modem.conf", "d /var/lib/krotoa/modem-storage 0700 root root -\n")
    for name in ("usr/local/sbin/krotoa-load-modules",
                 "usr/local/libexec/krotoa/validate_modem_storage.py",
                 "usr/local/libexec/krotoa/publish_radio_variant.py",
                 "etc/sysctl.d/60-krotoa-explicit-modules.conf", "etc/iwd/main.conf"):
        put(name, PHONE / "network-rootfs" / name, 0o755 if name.startswith("usr/") else 0o644)
    for tree, unit in (("network-rootfs", "krotoa-modules.service"),
                       ("wifi-rootfs", "krotoa-radio.service")):
        name = "etc/systemd/system/" + unit
        put(name, PHONE / tree / name)
        enable(unit)
    put("etc/systemd/system/krotoa-radio.service.d/10-arch.conf",
        "[Unit]\nBefore=ModemManager.service iwd.service\nAfter=systemd-tmpfiles-setup.service\n")
    enable("iwd.service")
