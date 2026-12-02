#!/bin/sh
# Pin the Pi BSP, SSH libraries, Arm toolchain and boot device trees.
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
deps=$src/_build/deps
mkdir -p "$deps"

checkout() {
    name=$1 tag=$2 revision=$3 url=$4
    if [ ! -d "$deps/$name/.git" ]; then
        git clone --quiet --depth 1 --branch "$tag" "$url" "$deps/$name"
    fi
    if [ "$(git -C "$deps/$name" rev-parse HEAD)" != "$revision" ]; then
        echo "Unexpected $name revision in $deps/$name" >&2
        exit 1
    fi
}

checkout wolfssl v5.9.4-stable 3c5eead44904df64e6a5a1f4ebdce377d35a849a https://github.com/wolfSSL/wolfssl.git
checkout wolfssh v1.6.0-stable 8221e4ee48c93da6cea3325a91de2ecc00ae5f56 https://github.com/wolfSSL/wolfssh.git
if [ "${1:-}" = --ssh-deps ]; then exit 0; fi
checkout circle Step51.1.1 7a81e1b480fe7d19fc1fc695b89bff0a0848f44b https://github.com/rsta2/circle.git

download() {
    url=$1 file=$2 digest=$3
    if [ ! -f "$file" ]; then
        mkdir -p "$(dirname "$file")"
        tmp=$(mktemp "${file}.XXXXXX")
        if curl -fLsS --retry 3 "$url" -o "$tmp" &&
           printf '%s  %s\n' "$digest" "$tmp" | sha256sum -c --status; then
            mv "$tmp" "$file"
        else
            rm -f "$tmp"
            echo "Download failed for $file" >&2
            exit 1
        fi
    else
        printf '%s  %s\n' "$digest" "$file" | sha256sum -c --status || {
            echo "Checksum mismatch for $file" >&2; exit 1;
        }
    fi
}

name=arm-gnu-toolchain-14.3.rel1-x86_64-aarch64-none-elf
prefix=${ARM_PREFIX:-$deps/$name/bin/aarch64-none-elf-}
if [ -z "${ARM_PREFIX:-}" ] && [ ! -x "${prefix}g++" ]; then
    if [ "$(uname -sm)" != 'Linux x86_64' ]; then
        echo 'Set ARM_PREFIX to an installed aarch64-none-elf toolchain prefix.' >&2
        exit 1
    fi
    download "https://developer.arm.com/-/media/Files/downloads/gnu/14.3.rel1/binrel/$name.tar.xz" \
        "$deps/$name.tar.xz" ebaf2d47f2e7f7b645864c5c8cf839e526daed83a2e675a3525d03f5ba3d2be9
    tar -xf "$deps/$name.tar.xz" -C "$deps"
fi

firmware=https://raw.githubusercontent.com/raspberrypi/firmware/0641c5bf25d185d5bf25d8dcafd1da6dc8fdbf68/boot
while read -r digest file; do
    download "$firmware/$file" "$deps/pi5-boot/$file" "$digest"
done < "$src/pi5/firmware.sha256"

circle=$deps/circle
if [ ! -f "$circle/Config.mk" ]; then
    "$circle/configure" -r 5 -p "$prefix" --keymap US --kernel-max-size 4
fi
grep -Fxq "PREFIX64 = $prefix" "$circle/Config.mk" &&
grep -Fxq 'RASPPI = 5' "$circle/Config.mk" &&
grep -Fxq 'DEFINE += -DKERNEL_MAX_SIZE=0x400000' "$circle/Config.mk" || {
    echo "Circle configuration in $circle/Config.mk does not match the Pi 5 build" >&2; exit 1;
}
jobs=${JOBS:-4}
for dir in lib lib/usb lib/input lib/fs lib/sched lib/net addon/SDCard addon/fatfs addon/nvme; do
    make --no-print-directory -s -j"$jobs" -C "$circle/$dir" GC_SECTIONS=1 CHECK_DEPS=0
done
if [ "${KYRIOS_WIFI:-0}" = 1 ]; then
    git -C "$circle" submodule update --init addon/wlan/hostap
    (cd "$circle/addon/wlan" && ./makeall --nosample -j"$jobs")
fi
exec make --no-print-directory -s -j"$jobs" -C "$src" -f pi5/Makefile
