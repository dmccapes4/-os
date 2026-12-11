#!/usr/bin/env python3
"""Direct fastboot installer for Krotoa 0.0.1 (minimal black-screen hotspot).
No RAM rescue Linux, no SSH dd:
  1. Verifies Motorola ABL fastboot (serial ZL8324ZNRK, slot b, battery >= 3650 mV)
  2. Flashes boot_b with silent disk U-Boot (boot-krotoa-0.0.1.img)
  3. Boots U-Boot fastboot in RAM (u-boot-flasher-0.0.1.img, CONFIG_FASTBOOT_FLASH=y)
  4. Runs native `fastboot flash userdata krotoa-0.0.1.sparse.img` directly to UFS scsi 4
  5. Runs `fastboot continue` -> U-Boot boots straight into 0.0.1-krotoakernel from disk
"""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts/krotoa-0.0.1"
BOOT_IMG = ART / "boot-krotoa-0.0.1.img"
FLASHER_IMG = ART / "u-boot-flasher-0.0.1.img"
SPARSE_IMG = ART / "krotoa-0.0.1.sparse.img"
SERIAL = "ZL8324ZNRK"


def run(cmd: list[str], timeout: int = 30, check: bool = True) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    out = (p.stdout or "") + (p.stderr or "")
    if check and (p.returncode != 0 or re.search(r"\bFAILED\b", out)):
        raise RuntimeError(f"Command failed ({p.returncode}): {' '.join(cmd)}\n{out}")
    return p


def fastboot_serials() -> list[str]:
    p = run(["fastboot", "devices", "-l"], timeout=10, check=False)
    out = []
    lines = p.stdout.splitlines()
    for i, line in enumerate(lines):
        if "fastboot" in line.lower():
            parts = line.split()
            if not parts:
                continue
            ident = parts[0]
            if ident.startswith("?"):
                # Use usb:... transport selector when U-Boot leaves iSerialNumber blank
                for cand_tok in parts[1:] + (lines[i + 1].split() if i + 1 < len(lines) else []):
                    if cand_tok.startswith("usb:"):
                        ident = cand_tok
                        break
            out.append(ident)
    return out


def getvar(dev: str, key: str) -> str:
    p = run(["fastboot", "-s", dev, "getvar", key], timeout=10, check=False)
    txt = (p.stdout or "") + (p.stderr or "")
    m = re.search(r"(?:\(bootloader\)\s*)?" + re.escape(key) + r":\s*(\S*)", txt)
    return m.group(1).strip() if m else ""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--flash", action="store_true", help="Execute flash (omit for preflight check only)")
    ap.add_argument("--no-adelaine", action="store_true", help="Skip automatic Adelaine hotspot handoff after boot")
    args = ap.parse_args()

    for f in (BOOT_IMG, FLASHER_IMG, SPARSE_IMG):
        if not f.is_file():
            raise SystemExit(f"Missing artifact: {f}")
        h = hashlib.file_digest(f.open("rb"), "sha256").hexdigest()
        print(f"Artifact OK: {f.name} ({f.stat().st_size / (1024*1024):.1f} MiB, sha256={h[:16]}...)")

    devs = fastboot_serials()
    if SERIAL not in devs:
        raise SystemExit(
            f"Krotoa ({SERIAL}) not detected in fastboot (found: {devs}). "
            "Hold Volume Down + Power to enter Motorola fastboot, then re-run."
        )

    prod = getvar(SERIAL, "product")
    slot = getvar(SERIAL, "current-slot")
    sec = getvar(SERIAL, "securestate")
    batt = int(getvar(SERIAL, "battery-voltage") or "0")
    print(f"Detected {SERIAL}: product={prod} slot={slot} securestate={sec} battery={batt}mV")
    assert prod == "fogona", f"Unexpected product: {prod}"
    assert slot == "b", f"Expected current-slot=b, got {slot}"
    assert sec == "flashing_unlocked", f"Expected flashing_unlocked, got {sec}"
    assert 3650 <= batt <= 4550, f"Battery voltage {batt}mV out of range"

    if not args.flash:
        print("Preflight passed (re-run with --flash to install).")
        return

    print("1/4 Flashing boot_b with silent black-screen disk U-Boot...")
    run(["fastboot", "-s", SERIAL, "flash", "boot_b", str(BOOT_IMG)], timeout=30)

    print("2/4 Booting U-Boot fastboot flasher in RAM...")
    run(["fastboot", "-s", SERIAL, "boot", str(FLASHER_IMG)], timeout=30)

    print("    Waiting for U-Boot USB fastboot to enumerate...")
    uboot_dev = None
    deadline = time.monotonic() + 25
    time.sleep(2.0)
    while time.monotonic() < deadline:
        for cand in fastboot_serials():
            ver = getvar(cand, "version")
            maxdl = getvar(cand, "max-download-size")
            if "0x07000000" in maxdl.lower() or "117440512" in maxdl or ver == "0.4":
                uboot_dev = cand
                break
        if uboot_dev:
            break
        time.sleep(0.5)

    if not uboot_dev:
        raise RuntimeError(f"U-Boot fastboot did not enumerate within 25s (visible: {fastboot_serials()})")
    print(f"    U-Boot fastboot ready on device '{uboot_dev}'")

    print("3/4 Flashing krotoa-0.0.1.sparse.img directly to userdata (UFS scsi 4)...")
    run(["fastboot", "-s", uboot_dev, "flash", "userdata", str(SPARSE_IMG)], timeout=180)

    print("4/4 Continuing U-Boot directly into Krotoa 0.0.1 Linux...")
    run(["fastboot", "-s", uboot_dev, "continue"], timeout=15)
    print("Krotoa flashed and booting headless hotspot OS (USB 172.16.43.1, Wi-Fi SSID 'Krotoa' 10.42.0.1/24).")

    if not args.no_adelaine:
        # Remove stale USB SSH host key before connecting to fresh installation
        subprocess.run(["ssh-keygen", "-R", "172.16.43.1"], capture_output=True, check=False)
        subprocess.run(["python3", str(ROOT / "tools/connect_adelaine_hotspot.py")], check=True)


if __name__ == "__main__":
    main()
