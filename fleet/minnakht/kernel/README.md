# Minnakht kernel rebuild — enable VT/FB so X11 runs

## Why

The tablet currently boots a Google ACK (Android Common Kernel) build ONN
flashed at the factory:

```
Linux 6.6.102-android15-8-g06bc416365ef-ab14559830-4k #1 SMP PREEMPT
aarch64, built with kleaf, Google's Bazel kernel toolchain.
```

Google turns off `CONFIG_VT` and `CONFIG_FB` in ACK because Android uses
SurfaceFlinger (DRM master directly) and has no kernel console, login
prompt, or `Alt+F2`. We are not Android. We need:

| Option                                | Why                                      |
|---------------------------------------|------------------------------------------|
| `CONFIG_VT=y`                         | `/dev/tty0..tty63` so agetty + X run     |
| `CONFIG_VT_CONSOLE=y`                 | kernel console + login attach to VTs     |
| `CONFIG_HW_CONSOLE=y`                 | legacy pathway Xorg still touches        |
| `CONFIG_FB=y`                         | framebuffer subsystem (DRM uses it too)  |
| `CONFIG_FRAMEBUFFER_CONSOLE=y`        | text on the panel before X starts        |
| `CONFIG_FRAMEBUFFER_CONSOLE_DETECT_PRIMARY=y` | pick the right card              |

Keep (already on in ACK):

- `CONFIG_DRM=y`, `CONFIG_DRM_KMS_HELPER=y`, `CONFIG_DRM_MIPI_DSI=y`
- `CONFIG_DRM_MEDIATEK=y` (built-in; the display driver)
- `CONFIG_TTY=y`, `CONFIG_SERIAL_EARLYCON=y`
- Every Mediatek vendor module (`wmt_drv`, `wlan_drv_gen4m`, `bt_drv_connac1x`,
  `jadard-touchscreen`, `mtk_pmic`, `mtk-kpd`)

## Known-good facts

- **Bootloader is unlockable on this ONN tablet.** Established earlier.
  `fastboot flashing unlock` + accepting the on-device prompt is the path.
- **Kernel source is public.** Google ACK is at
  `https://android.googlesource.com/kernel/common` branch `android15-6.6`.
  MediaTek BSP patches that are not yet upstream live at
  `https://github.com/MediaTek-Labs/` and `https://github.com/mediatek-sm/`.
- **DTB is extractable** from the current `boot.img` (via `abootimg -x` or
  `unpack_bootimg.py` from AOSP), and the live device tree is readable at
  `/sys/firmware/devicetree/base/` for cross-checking.
- **Vendor modules** are signed under `CONFIG_MODULE_SIG_PROTECT`. A
  rebuilt kernel with the SIG_PROTECT allowlist updated (or the enforcement
  dropped) loads them cleanly — we proved the `wmt_drv` failure mode.

## Build host

Classic `make ARCH=arm64` approach — fewer moving parts than kleaf, and we
only need the kernel image, not Google's whole Bazel ecosystem:

- `gcc-aarch64-linux-gnu` (or clang 18 to match ACK's compiler ABI exactly)
- `make`, `bc`, `cpio`, `flex`, `bison`, `libssl-dev`, `kmod`, `dtc`
- `abootimg` or `unpack_bootimg.py` for boot.img surgery
- ~5 GB for the tree

If classic kbuild fights the ACK-specific Make rules, we fall back to kleaf:

- `repo` tool (<https://source.android.com/setup/develop/repo>)
- `bazel` (via `bazelisk`)
- ~15 GB for the Bazel repo cache
- The aarch64 toolchain is bundled inside the ACK tree

## Flashing

1. `adb reboot bootloader`
2. `fastboot flashing unlock` (once; already done on this unit)
3. `fastboot flash boot minnakht-boot.img`
4. `fastboot reboot`

Recovery if the new boot.img fails to bring up DRM/input: hold power +
volume-down to re-enter fastboot, flash the stock boot.img back
(`_snapshots/<date>/boot.img.stock`).

## Work log

- 2026-12-31: file created. Nothing built yet.
