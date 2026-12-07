#!/usr/bin/env bash
set -euo pipefail

# Clean-room build & SWD flash helper for pico2w-meter.
# Compiles against unmodified official raspberrypi/pico-sdk 2.2.0 + signed Kali
# gcc-arm-none-eabi / picolibc-arm-none-eabi, then flashes via unmodified
# official raspberrypi/openocd sdk-2.2.0.

SRC_DIR=$(cd "$(dirname "$0")" && pwd)
KALI_HOST=${KALI_HOST:-kali@10.0.0.120}
SSH_OPTS=(-o BatchMode=yes -o ConnectTimeout=8 -o BindInterface=wlxe84e06724684)

tar -C "$SRC_DIR" --exclude=build_on_kali.sh -cf - . | \
ssh "${SSH_OPTS[@]}" "$KALI_HOST" '
  set -euo pipefail
  mkdir -p /home/kali/clean-pico2w/firmware /home/kali/clean-pico2w/specs
  : > /home/kali/clean-pico2w/specs/nosys.specs
  : > /home/kali/clean-pico2w/specs/picolibc.ld
  tar -C /home/kali/clean-pico2w/firmware -xf -
  export PICO_SDK_PATH=/home/kali/clean-pico2w/pico-sdk
  if [ ! -f /home/kali/clean-pico2w/build/CMakeCache.txt ]; then
    CFLAGS="-B/home/kali/clean-pico2w/specs --specs=picolibc.specs" \
    CXXFLAGS="-B/home/kali/clean-pico2w/specs --specs=picolibc.specs" \
    ASMFLAGS="-B/home/kali/clean-pico2w/specs" \
    cmake -S /home/kali/clean-pico2w/firmware -B /home/kali/clean-pico2w/build \
      -DCMAKE_BUILD_TYPE=Release \
      -DPICO_NO_PICOTOOL=1 \
      -DPICO_CLIB=picolibc
  fi
  cmake --build /home/kali/clean-pico2w/build --parallel 4
  arm-none-eabi-size /home/kali/clean-pico2w/build/pico2w_meter.elf
  sha256sum /home/kali/clean-pico2w/build/pico2w_meter.elf
'
