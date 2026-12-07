#!/bin/bash
# Run ONLY in the pinned, disposable builder with this workspace at /work.
# Creates an ARM64 userspace on disk; never opens or flashes a phone.
set -euo pipefail
test "$(id -u)" = 0
test -f /.dockerenv
test -f /work/config/build.json
ROOT=/work/build/rootfs
HANDLER=krotoa-arm64-build
OWN_HANDLER=0
cleanup() {
    mountpoint -q "$ROOT/dev" && umount -R "$ROOT/dev" || true
    mountpoint -q "$ROOT/proc" && umount "$ROOT/proc" || true
    mountpoint -q "$ROOT/sys" && umount "$ROOT/sys" || true
    if [ "$OWN_HANDLER" = 1 ]; then printf '%s\n' -1 > "/proc/sys/fs/binfmt_misc/$HANDLER"; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
mkdir -p /work/cache/debs /work/evidence/base-build /work/build
if [ "${1:-}" = --finish-existing ]; then
    test -s "$ROOT/var/lib/dpkg/status"
    test -f "$ROOT/var/log/bootstrap.log"
elif [ "${1:-}" = --resume-stage2 ]; then
    test -f "$ROOT/debootstrap/debootstrap"
    grep -qx arm64 "$ROOT/debootstrap/arch"
    grep -qx bookworm "$ROOT/debootstrap/suite"
else
test ! -e "$ROOT" || { echo 'Rootfs already exists; preserve it and use a new build directory.' >&2; exit 1; }
mkdir "$ROOT"
cp /etc/os-release /work/evidence/base-build/builder-os-release
dpkg-query -W debootstrap qemu-user > /work/evidence/base-build/builder-packages.txt
curl --fail --silent --show-error --connect-timeout 10 --max-time 60 \
    https://deb.debian.org/debian/dists/bookworm/InRelease -o /work/evidence/base-build/debian-InRelease
# debootstrap independently verifies Debian archive signatures and package hashes.
packages=$(python3 -c 'import json; print(",".join(json.load(open("/work/config/build.json"))["packages"]))')
debootstrap --arch=arm64 --foreign --variant=minbase --keep-debootstrap-dir \
    --cache-dir=/work/cache/debs --include="$packages" \
    bookworm "$ROOT" https://deb.debian.org/debian
fi
mountpoint -q /proc/sys/fs/binfmt_misc || mount -t binfmt_misc binfmt_misc /proc/sys/fs/binfmt_misc
test ! -e "/proc/sys/fs/binfmt_misc/$HANDLER"
# F keeps the static interpreter open across the target chroot. Remove only our handler.
file /usr/bin/qemu-aarch64 | grep -Eq 'statically linked|static-pie'
# Keep the escape sequences literal: binfmt_misc decodes them. Embedded NULs
# would truncate its pattern and accidentally match native x86-64 binaries.
python3 /work/tools/register_binfmt.py krotoa-arm64-build
OWN_HANDLER=1
cat "/proc/sys/fs/binfmt_misc/$HANDLER" > /work/evidence/base-build/binfmt.txt
grep -qx 'magic 7f454c460201010000000000000000000200b700' /work/evidence/base-build/binfmt.txt
if [ -L "$ROOT/proc" ]; then rm "$ROOT/proc"; mkdir "$ROOT/proc"; fi
mkdir -p "$ROOT/usr/sbin" "$ROOT/dev" "$ROOT/proc" "$ROOT/sys"
printf '#!/bin/sh\nexit 101\n' > "$ROOT/usr/sbin/policy-rc.d"
chmod 755 "$ROOT/usr/sbin/policy-rc.d"
mount -t proc proc "$ROOT/proc"
mount --rbind /dev "$ROOT/dev"
mount --make-rslave "$ROOT/dev"
mount --bind /sys "$ROOT/sys"
mount -o remount,bind,ro "$ROOT/sys"
cp /etc/resolv.conf "$ROOT/etc/resolv.conf"
if [ "${1:-}" != --finish-existing ]; then
    DEBIAN_FRONTEND=noninteractive chroot "$ROOT" /debootstrap/debootstrap --second-stage
fi
test "$(chroot "$ROOT" dpkg --print-architecture)" = arm64
cat > "$ROOT/etc/apt/sources.list" <<'EOF'
deb https://deb.debian.org/debian bookworm main
deb https://deb.debian.org/debian bookworm-updates main
deb https://security.debian.org/debian-security bookworm-security main
EOF
chroot "$ROOT" apt-get update
packages_words=$(python3 -c 'import json; print(" ".join(json.load(open("/work/config/build.json"))["packages"]))')
DEBIAN_FRONTEND=noninteractive chroot "$ROOT" apt-get -y --download-only upgrade
DEBIAN_FRONTEND=noninteractive chroot "$ROOT" apt-get -y --no-install-recommends --download-only install $packages_words
cp -n "$ROOT"/var/cache/apt/archives/*.deb /work/cache/debs/ 2>/dev/null || true
DEBIAN_FRONTEND=noninteractive chroot "$ROOT" apt-get -y upgrade
DEBIAN_FRONTEND=noninteractive chroot "$ROOT" apt-get -y --no-install-recommends install $packages_words
chroot "$ROOT" dpkg-query -W -f='${Package}\t${Version}\t${Architecture}\n' > /work/evidence/base-build/packages.tsv
chroot "$ROOT" /bin/busybox uname -m | grep -x aarch64
cp "$ROOT/var/log/bootstrap.log" /work/evidence/base-build/debootstrap.log
find /work/cache/debs -type f -name '*.deb' -print0 | sort -z | xargs -0 sha256sum > /work/evidence/base-build/deb-sha256.txt
# A base image must not carry build-time machine identity or SSH host keys.
rm -f "$ROOT"/etc/ssh/ssh_host_* "$ROOT/var/lib/dbus/machine-id"
: > "$ROOT/etc/machine-id"
rm -f "$ROOT/usr/sbin/policy-rc.d"
printf 'Krotoa ARM64 Bookworm userspace prepared; not installed or hardware-tested.\n'
