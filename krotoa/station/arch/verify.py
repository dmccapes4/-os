"""Exercise built ARM64 runtime binaries on the host. No network or handset access."""
import os
from pathlib import Path
import subprocess
import tempfile


ARCH = Path(__file__).resolve().parents[2] / "build/station/arch"
HANDSET = bool(os.environ.get("KROTOA_BOARD"))
OUT = ARCH / "handset" if HANDSET else ARCH

CHECK = r"""
set -eu
test "$(uname -m)" = aarch64
test -e /etc/arch-release
test -d /home/krotoa/work
for unit in krotoa-station krotoa-qwen ModemManager; do
    test -f "/etc/systemd/system/multi-user.target.wants/$unit.service"
done
make -s -C /home/krotoa/work check-ui
make -s -C /home/krotoa/work help >/dev/null
whisper-cli --help >/dev/null 2>&1
llama-server --version
w3m -version
neomutt -v >/dev/null
mmcli --version
blessh --version
ssh -V
/lib/ld-linux-aarch64.so.1 --list /usr/bin/sudo >/dev/null
test -s /var/lib/krotoa/models/Qwen3-1.7B-Q4_K_M.gguf
test -s /var/lib/krotoa/models/ggml-base.en-q5_1.bin
if test "$1" = handset; then
    test ! -e /etc/krotoa/BASE-ONLY
    test -s /boot/vmlinuz.gz
    test -s /boot/dtbs/sm6225-motorola-fogona-krotoa.dtb
    test -s /etc/krotoa/modules.json
    test -f /etc/systemd/system/multi-user.target.wants/krotoa-radio.service
    test -f /etc/systemd/system/multi-user.target.wants/krotoa-modules.service
    for file in rmtfs tqftpserv; do
        /lib/ld-linux-aarch64.so.1 --list "/usr/local/libexec/krotoa/$file" >/dev/null
    done
    sha256sum --quiet -c /usr/local/share/krotoa/wifi-files.sha256
else
    test -s /etc/krotoa/BASE-ONLY
fi
echo "$1 runtime checks passed"
"""


def main():
    subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=OUT, check=True)
    subprocess.run(["e2fsck", "-fn", "krotoa-arch.ext4"], cwd=OUT, check=True)
    with tempfile.TemporaryDirectory(dir=OUT, prefix="audit-") as temp:
        root = Path(temp) / "root"
        root.mkdir()
        subprocess.run(["tar", "--no-same-owner", "-xf", str(OUT / "krotoa.tar"),
                        "-C", str(root)], check=True)
        subprocess.run(["bwrap", "--unshare-user", "--unshare-pid", "--unshare-net",
                        "--die-with-parent", "--ro-bind", str(root), "/", "--dev", "/dev",
                        "--proc", "/proc", "--tmpfs", "/run", "--tmpfs", "/tmp", "--clearenv",
                        "--setenv", "LANG", "C.UTF-8", "--setenv", "HOME", "/home/krotoa",
                        "--setenv", "PATH", "/usr/local/bin:/usr/local/sbin:/usr/bin",
                        "--chdir", "/", "/bin/bash", "-c", CHECK, "verify",
                        "handset" if HANDSET else "base"], check=True)


if __name__ == "__main__":
    main()
