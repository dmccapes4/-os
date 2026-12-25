# Gadget stays on Kali

An image-file customisation path is also available in
`customize-gadget-image.py` with `gadget-image-firstboot.sh`. This keeps the
official Raspberry Pi ARM64 image's installed Kali tool packages and adds
the GPi settings and private fleet enrollment. It accepts only a regular
disk-image file, never a physical disk. Injected files are read back and
compared, and the ext4 filesystem is checked before packaging.

The delivered `gadget-kali64-gpi.img.xz` is this customised image, not the
output of the separate source-build recipe below. First boot creates the
Kali user through cloud-init, builds controller programs natively, installs
blessh and the recovery menu, and selects the console. Its dependencies are
already present in the downloaded image. First-boot execution and physical
Zero 2 W qualification remain pending. The delivered README and build report
describe the exact image, identity, flashing instructions and remaining tests.

The Zero 2 W hardware is ARM64-capable. Kali's dedicated Zero 2 W and Pi-Tail
downloads are ARMHF, while its generic Raspberry Pi ARM64 recipe uses the
`linux-image-rpi-v8` kernel. A custom Zero 2 W build must change the actual
kernel packages as well as the userspace architecture.

`build-gadget-kali64.sh` pins upstream Kali ARM build scripts, adapts the
dedicated Zero 2 W recipe to ARM64/v8, explicitly includes
`kali-linux-headless`, and carries forward the GPi display/audio/power settings.
Upstream's `desktop=none` otherwise selects a minimal package list, which is
why the headless tool metapackage is added explicitly.

Run the preparation on Lightbringer or another Kali build machine:

```sh
bash build-gadget-kali64.sh /absolute/path/to/new-build
```

Review the resulting Git diff before running upstream dependency/image build
steps as root. The script's `--build` option performs those steps on Kali; it
does not accept or flash an SD device. Upstream image builds need substantial
disk, memory and time. This recipe has been syntax-checked, not built or booted.
It is a custom candidate, not an official or verified Zero 2 W ARM64 release.

Physical qualification must cover the kernel/DTB, Wi-Fi and Bluetooth firmware,
GPi display/audio/gamepad, safe power-off, native controller/keyboard binaries,
and blessh login/file transfer. Fresh host keys must be verified and enrolled;
do not disable host-key checking to make the migration connect.

The working ARMHF card remains unchanged. Its selected GPi settings and existing
Adelaine access key were preserved privately on the Portable SSD. The manager's
maintenance recovery CLI also works on the current 32-bit Kali, independently
of whether a 64-bit migration is ready.

Sources: [Zero 2 W recipe](https://gitlab.com/kalilinux/build-scripts/kali-arm/-/blob/af5bfb63f242348e577492b16aa9816e7dc8a766/raspberry-pi-zero-2-w.sh),
[generic Raspberry Pi recipe](https://gitlab.com/kalilinux/build-scripts/kali-arm/-/blob/af5bfb63f242348e577492b16aa9816e7dc8a766/raspberry-pi.sh),
[package selection](https://gitlab.com/kalilinux/build-scripts/kali-arm/-/blob/af5bfb63f242348e577492b16aa9816e7dc8a766/common.d/packages.sh).
