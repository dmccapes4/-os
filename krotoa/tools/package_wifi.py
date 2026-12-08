"""Historical WPA addon builder; existing immutable outputs remain retained."""
raise SystemExit("Retired WPA addon builder. Current NetworkManager/iwd sources are in network-rootfs; see README. Preserve artifacts/wifi-20261208-r3 as historical recovery evidence.")
from pathlib import Path
import hashlib
import json
import shutil

w = Path(__file__).resolve().parents[1]
out = w / "artifacts/wifi-20261208-r3"
out.mkdir()
shutil.copytree(w / "wifi-rootfs", out / "rootfs")
for name in ("prepare_wifi_board.sh", "install_wifi.py", "package_wifi.py"):
    shutil.copy2(w / "tools" / name, out / name)
shutil.copy2(w / "build/radio-packages/usr/bin/rmtfs", out / "rmtfs")
shutil.copy2(w / "artifacts/tqftpserv-20261208-r1/tqftpserv", out / "tqftpserv")
shutil.copy2(w / "artifacts/os-packages-20261208/libqrtr1_1.0-2_arm64.deb", out)
fw = w / "artifacts/wifi-debian-firmware-20261208/extracted"
shutil.copy2(fw / "lib/firmware/ath10k/WCN3990/hw1.0/firmware-5.bin", out)
shutil.copytree(fw / "usr/share/doc/firmware-atheros", out / "firmware-atheros-doc")
shutil.copy2(w / "artifacts/wifi-debian-firmware-20261208/manifest.json", out / "debian-firmware-provenance.json")
manifest = {
    "status": "candidate_runtime_wifi_connected_pending_persistent_install",
    "serial": "ZL8324ZNRK",
    "kernel": "7.3.0-rc4-kangaroo-fogona+",
    "carrier": "retus",
    "selected_board": "bdwlan_fogona_epa.bin",
    "board_source": "https://github.com/W-Floyd/pmaports/blob/3893b684538f28fa85656dda38a412f4b31fb774/device/testing/device-motorola-fogona/fogona-wlan-bdf.sh",
    "tqftpserv_commit": "eb4b9a04ff92d2753ededf32cc3b6ed287f6e29b",
    "calibration_backing": "rmtfs -r (RAM shadow, no backing-partition writes)",
    "credentials_included": False,
    "handset_firmware_included": False,
    "stock_files": {},
    "files": {},
}
for line in (w / "evidence/stock-radio-files-staged-20261208.log").read_text().splitlines():
    fields = line.split()
    if len(fields) != 2 or len(fields[0]) != 64 or any(c not in "0123456789abcdef" for c in fields[0]):
        continue
    digest, name = fields
    assert len(digest) == 64 and "/" not in name and ".." not in name
    manifest["stock_files"][name] = digest
assert {"modem.mdt", "wlanmdsp.mbn", "bdwlan_fogona_epa.bin", "bdwlan_fogona_ipa.bin"} <= manifest["stock_files"].keys()
assert sum(name.startswith("modem.b") for name in manifest["stock_files"]) >= 20
for p in sorted(out.rglob("*")):
    if p.is_file():
        manifest["files"][str(p.relative_to(out))] = {
            "bytes": p.stat().st_size,
            "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        }
(out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
print(out)
