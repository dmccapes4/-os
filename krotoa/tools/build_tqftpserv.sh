#!/bin/sh
# Unmodified upstream helper with Motorola firmware path aliases.
set -eu
test -f /.dockerenv
src=/work/build/tqftpserv
test "$(git -C "$src" rev-parse HEAD)" = eb4b9a04ff92d2753ededf32cc3b6ed287f6e29b
test -z "$(git -C "$src" status --porcelain)"
out=/work/build/tqftpserv-krotoa
mkdir -p "$out"
# C11 avoids GCC 16's C23 libc entry points that Bookworm does not provide.
# Compression support is optional upstream and unnecessary for the stock files.
aarch64-linux-gnu-gcc -std=gnu11 -O2 -Wall -Wextra \
    -I/work/build/radio-packages/usr/include \
    "$src/translate.c" "$src/tqftpserv.c" \
    -L/work/build/radio-packages/usr/lib/aarch64-linux-gnu -lqrtr \
    -o "$out/tqftpserv"
aarch64-linux-gnu-readelf --version-info "$out/tqftpserv"
