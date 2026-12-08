#!/bin/sh
# Native RP2040-only picotool build for the older home-system host.
# Same three compilation units as upstream picotool 1.1.2's CMake target.
set -eu
cd "$(dirname "$0")"
test "$(uname -m)" = armv6l
mkdir -p native-build
gcc -O1 -std=gnu11 -Iinclude -Ipicotool/picoboot_connection \
    -c picotool/picoboot_connection/picoboot_connection.c -o native-build/connection.o
nice -n 10 g++ -O0 -std=c++14 -Iinclude -Ipicotool/picoboot_connection \
    '-DPICOTOOL_VERSION="1.1.2"' '-DSYSTEM_VERSION="Raspbian Bookworm ARMv6"' \
    '-DCOMPILER_INFO="native GCC 12; O0"' \
    picotool/main.cpp picotool/picoboot_connection/picoboot_connection_cxx.cpp \
    native-build/connection.o /usr/lib/arm-linux-gnueabihf/libusb-1.0.so.0 \
    -o native-build/picotool
native-build/picotool version
