#!/usr/bin/env python3
"""Build clean Krotoa U-Boot images WITH native CONFIG_FASTBOOT_FLASH=y and zero-autoreboot offcharge support:
  - boot-krotoa-0.0.1.img: silent black-screen disk bootloader for boot_b (boots /boot/vmlinuz.gz from userdata;
    detects Motorola ABL `androidboot.mode=charger` so USB-connected poweroff enters `krotoa-offcharge.target`
    instead of auto-rebooting into the OS, and ends `bootcmd` with `poweroff` instead of `reset`).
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


BOARD_PREVBL_DECL = """enum qcom_boot_source qcom_boot_source __section(".data") = 0;
static char prevbl_bootmode[32] __section(".data") = { 0 };
static char prevbl_bootreason[32] __section(".data") = { 0 };
static char prevbl_serial[32] __section(".data") = { 0 };

static void krotoa_extract_arg(const char *cmd, const char *key, char *out, size_t cap)
{
\tconst char *p = strstr(cmd, key);
\tsize_t len;

\tif (!p || cap < 2)
\t\treturn;
\tp += strlen(key);
\tlen = strcspn(p, " \\t\\r\\n");
\tif (len >= cap)
\t\tlen = cap - 1;
\tmemcpy(out, p, len);
\tout[len] = '\\0';
}"""

BOARD_PREVBL_CAPTURE = """\t/* If we have an external FDT, it can only have come from the Android bootloader. */
\tif (external_valid) {
\t\tint chosen_off = fdt_path_offset(external_fdt, "/chosen");

\t\tqcom_boot_source = QCOM_BOOT_SOURCE_ANDROID;
\t\tif (chosen_off >= 0) {
\t\t\tconst char *ba = fdt_getprop(external_fdt, chosen_off, "bootargs", NULL);

\t\t\tif (ba) {
\t\t\t\tkrotoa_extract_arg(ba, "androidboot.mode=", prevbl_bootmode, sizeof(prevbl_bootmode));
\t\t\t\tkrotoa_extract_arg(ba, "androidboot.bootreason=", prevbl_bootreason, sizeof(prevbl_bootreason));
\t\t\t\tkrotoa_extract_arg(ba, "androidboot.serialno=", prevbl_serial, sizeof(prevbl_serial));
\t\t\t}
\t\t}
\t} else {
\t\tqcom_boot_source = QCOM_BOOT_SOURCE_XBL;
\t}"""

BOARD_PREVBL_EXPORT = """\tqcom_show_boot_source();
\tif (prevbl_serial[0])
\t\tenv_set("serial#", prevbl_serial);
\tif (prevbl_bootmode[0])
\t\tenv_set("prevbl_bootmode", prevbl_bootmode);
\tif (prevbl_bootreason[0])
\t\tenv_set("prevbl_bootreason", prevbl_bootreason);
\tif (!strcmp(prevbl_bootmode, "charger") ||
\t    !strcmp(prevbl_bootmode, "oem-charger") ||
\t    !strcmp(prevbl_bootmode, "charge_only_mode") ||
\t    !strcmp(prevbl_bootreason, "usb_chg"))
\t\tenv_set("krotoa_offcharge", "1");"""


def patch_snapdragon_board_c() -> None:
    rel = "arch/arm/mach-snapdragon/board.c"
    orig = subprocess.check_output(["git", "show", f"HEAD:{rel}"], cwd=SRC, text=True)
    patched = orig.replace(
        'enum qcom_boot_source qcom_boot_source __section(".data") = 0;',
        BOARD_PREVBL_DECL,
        1,
    )
    assert patched != orig, "Failed to patch prevbl declarations in board.c"
    step2 = patched.replace(
        """\t/* If we have an external FDT, it can only have come from the Android bootloader. */
\tif (external_valid)
\t\tqcom_boot_source = QCOM_BOOT_SOURCE_ANDROID;
\telse
\t\tqcom_boot_source = QCOM_BOOT_SOURCE_XBL;""",
        BOARD_PREVBL_CAPTURE,
        1,
    )
    assert step2 != patched, "Failed to patch external_fdt capture in board.c"
    step3 = step2.replace("\tqcom_show_boot_source();", BOARD_PREVBL_EXPORT, 1)
    assert step3 != step2, "Failed to patch env export in board.c"
    (SRC / rel).write_text(step3)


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

    # Restore clean upstream fogona DTS + USB fastboot peripheral patch + ABL bootmode capture
    board_dts = "dts/upstream/src/arm64/qcom/sm6225-motorola-fogona.dts"
    orig_dts = subprocess.check_output(["git", "show", f"HEAD:{board_dts}"], cwd=SRC, text=True)
    (SRC / board_dts).write_text(orig_dts + (WORK / "config/uboot-usb.dtsi").read_text())
    patch_snapdragon_board_c()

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
            "--enable", "CMD_POWEROFF",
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
        "CONFIG_CMD_POWEROFF=y",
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
    f"console=tty0 loglevel=4 panic=0 fbcon=map:0,font:8x16 consoleblank=0 "
    f"clk_ignore_unused reboot=warm "
    f"root=PARTUUID={ROOT_UUID} rootfstype=ext4 rootwait rw androidboot.slot_suffix=_b"
)

COMMON_ENV = f"""bootdelay=0
bootretry=-1
stdin=serial,button-kbd
stdout=serial,vidconsole
stderr=serial,vidconsole
rootdev=scsi 4
rootuuid={ROOT_UUID}
bootdtb=/boot/dtbs/sm6225-motorola-fogona-krotoa.dtb
linux_args={LINUX_ARGS}
root_probe=setenv rootpart; setenv found_uuid; scsi scan && part number ${{rootdev}} userdata rootpart && part uuid ${{rootdev}}:${{rootpart}} found_uuid && test "${{found_uuid}}" = "${{rootuuid}}"
set_bootargs=if test "${{krotoa_offcharge}}" = "1"; then setenv bootargs "${{linux_args}} krotoa.bootmode=charger systemd.unit=krotoa-offcharge.target"; else setenv bootargs "${{linux_args}}"; fi
linux_boot=run root_probe && load ${{rootdev}}:${{rootpart}} ${{loadaddr}} /boot/vmlinuz.gz && unzip ${{loadaddr}} ${{kernel_addr_r}} && load ${{rootdev}}:${{rootpart}} ${{fdt_addr_r}} ${{bootdtb}} && run set_bootargs && booti ${{kernel_addr_r}} - ${{fdt_addr_r}}
fastboot_usb=scsi scan && fastboot -l ${{fastboot_addr_r}} usb 0
"""

DISK_ENV = COMMON_ENV + """button_cmd_0_name=Volume Down
button_cmd_0=run fastboot_usb
bootcmd=if button 'Volume Down'; then run fastboot_usb; fi; run linux_boot; run fastboot_usb; poweroff
"""

FLASHER_ENV = COMMON_ENV + """bootcmd=run fastboot_usb; run linux_boot; poweroff
"""


def main() -> None:
    disk_img = OUT / "boot-krotoa-0.0.1.img"
    flasher_img = OUT / "u-boot-flasher-0.0.1.img"
    build_variant("krotoa-disk-0.0.1", DISK_ENV, "krotoa.mode=disk", disk_img)
    build_variant("krotoa-flasher-0.0.1", FLASHER_ENV, "krotoa.mode=flasher", flasher_img)

    # Restore git working tree in build/u-boot after build
    subprocess.run(["git", "checkout", "--", "arch/arm/mach-snapdragon/board.c"], cwd=SRC, check=True)

    uid = int(os.environ.get("HOST_UID", "1000"))
    gid = int(os.environ.get("HOST_GID", "1000"))
    for p in (OUT, disk_img, flasher_img):
        os.chown(p, uid, gid)

    for p in (disk_img, flasher_img):
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        print(f"Built {p.name}: {p.stat().st_size} bytes (sha256={h})")


if __name__ == "__main__":
    main()
