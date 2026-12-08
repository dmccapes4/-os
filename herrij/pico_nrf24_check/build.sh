#!/bin/sh
set -eu
export PICO_SDK_PATH=/work/cache/pico-sdk
cmake -S /work -B /work/build/firmware -G Ninja \
    -DPICO_BOARD=pico -DPICO_NO_PICOTOOL=1 -DCMAKE_BUILD_TYPE=Release
cmake --build /work/build/firmware -j4
cmake -S /work/cache/picotool -B /work/build/picotool-arm64 -G Ninja \
    -DPICO_SDK_PATH="$PICO_SDK_PATH" -DUSE_PRECOMPILED=1 \
    -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64 \
    -DCMAKE_C_COMPILER=aarch64-linux-gnu-gcc \
    -DCMAKE_CXX_COMPILER=aarch64-linux-gnu-g++ \
    -DLIBUSB_INCLUDE_DIR=/usr/include/libusb-1.0 \
    -DLIBUSB_LIBRARIES=/usr/lib/aarch64-linux-gnu/libusb-1.0.so
cmake --build /work/build/picotool-arm64 -j4
mkdir -p /work/artifacts
cp /work/build/firmware/nrf24_wiring_check.elf /work/artifacts/
cp /work/build/picotool-arm64/picotool /work/artifacts/picotool-arm64
python3 /work/check_elf.py
