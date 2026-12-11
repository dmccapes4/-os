#!/usr/bin/env python3
"""Build clean Krotoa U-Boot images WITH native CONFIG_FASTBOOT_FLASH=y enabled (no RAM rescue needed):
  - boot-krotoa-0.0.1.img: silent black-screen disk bootloader for boot_b (boots /boot/vmlinuz.gz from userdata)
  - u-boot-flasher-0.0.1.img: temporary RAM fastboot flasher (`fastboot boot`) to flash userdata via standard `fastboot flash userdata`
"""
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess

assert Path("/.dockerenv").exists(), "Run inside krotoa-builder:v0.0.1"

WORK = Path("/work")
SRC = WORK / "build/u-boot"
OUT = WORK / "artifacts/krotoa-0.0.1"
ROOT_UUID = "ca656aaf-7ddd-7711-dcdd-50735f45bdf1"
PIN = "99097812a028c5fd47cf76326b091e0123f603c1"

subprocess.run(["git", "config", "--global", "--add", "safe.directory", str(SRC)], check=True)
assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=SRC, text=True).strip() == PIN
OUT.mkdir(parents=True, exist_ok=True)


def pad4k(blob: bytes) -> bytes:
    rem = len(blob) % 4096
    return blob if rem == 0 else blob + bytes(4096 - rem)


def pack_bootimg_v4(kernel: bytes, ramdisk: bytes, cmdline: str) -> bytes:
    cmd = cmdline.encode("ascii")
    assert len(cmd) < 1536
    hdr = struct.pack(
        "<8s9I1536sI",
        b"ANDROID!",
        len(kernel),
        len(ramdisk),
        0,
        1584,
        0, 0, 0, 0,
        4,
        cmd,
        0,
    )
    assert len(hdr) == 1584
    return pad4k(hdr) + pad4k(kernel) + pad4k(ramdisk)


def build_variant(name: str, env_text: str, cmdline_tag: str, out_img: Path) -> None:
    bdir = WORK / "build" / f"uboot-{name}"
    if bdir.exists():
        shutil.rmtree(bdir)
    bdir.mkdir(parents=True)

    # Restore clean upstream fogona DTS + USB fastboot peripheral patch
    board_dts = "dts/upstream/src/arm64/qcom/sm6225-motorola-fogona.dts"
    orig_dts = subprocess.check_output(["git", "show", f"HEAD:{board_dts}"], cwd=SRC, text=True)
    (SRC / board_dts).write_text(orig_dts + (WORK / "config/uboot-usb.dtsi").read_text())

    env_rel = f"board/qualcomm/{name}.env"
    (SRC / env_rel).write_text(env_text)

    shutil.copyfile(WORK / "artifacts/reference/uboot.config", bdir / ".config")
    subprocess.run(
        [
            str(SRC / "scripts/config"),
            "--file", str(bdir / ".config"),
            "--set-str", "ENV_DEFAULT_ENV_TEXT_FILE", env_rel,
            "--set-str", "LOCALVERSION", "-krotoa-0.0.1",
            "--disable", "LOCALVERSION_AUTO",
            "--disable", "TOOLS_MKEFICAPSULE",
            "--disable", "AUTOBOOT_MENU_SHOW",
            "--enable", "FASTBOOT",
            "--enable", "USB_FUNCTION_FASTBOOT",
            "--enable", "FASTBOOT_FLASH",
            "--enable", "FASTBOOT_FLASH_BLOCK",
            "--set-str", "FASTBOOT_FLASH_BLOCK_INTERFACE_NAME", "scsi",
            "--set-val", "FASTBOOT_FLASH_BLOCK_DEVICE_ID", "4",
            "--enable", "CMD_EXT4",
            "--enable", "CMD_PART",
            "--enable", "CMD_UNZIP",
            "--enable", "CMD_BOOTI",
        ],
        check=True,
    )

    env = dict(
        os.environ,
        ARCH="arm64",
        CROSS_COMPILE="aarch64-linux-gnu-",
        KBUILD_BUILD_USER="krotoa",
        KBUILD_BUILD_HOST="krotoa-builder",
        KBUILD_BUILD_VERSION="1",
        SOURCE_DATE_EPOCH="1796601600",
    )
    subprocess.run(["make", f"O={bdir}", "olddefconfig"], cwd=SRC, env=env, check=True)
    cfg = (bdir / ".config").read_text()
    for req in (
        "CONFIG_FASTBOOT_FLASH=y",
        "CONFIG_FASTBOOT_FLASH_BLOCK=y",
        'CONFIG_FASTBOOT_FLASH_BLOCK_INTERFACE_NAME="scsi"',
        "CONFIG_FASTBOOT_FLASH_BLOCK_DEVICE_ID=4",
    ):
        assert req in cfg, f"Missing {req}"

    nproc = str(os.cpu_count() or 8)
    subprocess.run(["make", f"O={bdir}", f"-j{nproc}"], cwd=SRC, env=env, check=True)

    control_dtb = (bdir / "dts/upstream/src/arm64/qcom/sm6225-motorola-fogona.dtb").read_bytes()
    payload = bytearray((bdir / "u-boot-nodtb.bin").read_bytes())
    assert payload[0x38:0x3C] == b"ARM\x64"
    payload[8:16] = bytes(8)
    payload.extend(control_dtb)
    assert b"kangaroo" not in payload
    out_img.write_bytes(pack_bootimg_v4(bytes(payload), bytes(4096), cmdline_tag))


LINUX_ARGS = (
    f"quiet loglevel=3 vt.global_cursor_default=0 clk_ignore_unused reboot=warm "
    f"root=PARTUUID={ROOT_UUID} rootfstype=ext4 rootwait rw androidboot.slot_suffix=_b"
)

COMMON_ENV = f"""bootdelay=0
bootretry=-1
stdin=serial,button-kbd
stdout=serial
stderr=serial
rootdev=scsi 4
rootuuid={ROOT_UUID}
bootdtb=/boot/dtbs/sm6225-motorola-fogona-krotoa.dtb
linux_args={LINUX_ARGS}
root_probe=setenv rootpart; setenv found_uuid; scsi scan && part number ${{rootdev}} userdata rootpart && part uuid ${{rootdev}}:${{rootpart}} found_uuid && test "${{found_uuid}}" = "${{rootuuid}}"
linux_boot=run root_probe && load ${{rootdev}}:${{rootpart}} ${{loadaddr}} /boot/vmlinuz.gz && unzip ${{loadaddr}} ${{kernel_addr_r}} && load ${{rootdev}}:${{rootpart}} ${{fdt_addr_r}} ${{bootdtb}} && setenv bootargs ${{linux_args}} && booti ${{kernel_addr_r}} - ${{fdt_addr_r}}
fastboot_usb=scsi scan && fastboot -l ${{fastboot_addr_r}} usb 0
"""

DISK_ENV = COMMON_ENV + """button_cmd_0_name=Volume Down
button_cmd_0=run fastboot_usb
bootcmd=if button 'Volume Down'; then run fastboot_usb; fi; run linux_boot; run fastboot_usb; run linux_boot; reset
"""

FLASHER_ENV = COMMON_ENV + """bootcmd=run fastboot_usb; run linux_boot; reset
"""


def main() -> None:
    disk_img = OUT / "boot-krotoa-0.0.1.img"
    flasher_img = OUT / "u-boot-flasher-0.0.1.img"
    build_variant("krotoa-disk-0.0.1", DISK_ENV, "krotoa.mode=disk", disk_img)
    build_variant("krotoa-flasher-0.0.1", FLASHER_ENV, "krotoa.mode=flasher", flasher_img)

    uid = int(os.environ.get("HOST_UID", "1000"))
    gid = int(os.environ.get("HOST_GID", "1000"))
    for p in (OUT, disk_img, flasher_img):
        os.chown(p, uid, gid)

    for p in (disk_img, flasher_img):
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        print(f"Built {p.name}: {p.stat().st_size} bytes (sha256={h})")


if __name__ == "__main__":
    main()
