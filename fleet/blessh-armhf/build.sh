#!/bin/bash
# Build an unmodified upstream blessh .deb for 32-bit ARM (Gadget on Pi Tail).
# Upstream ships arm64 and amd64 only. No sudo; everything goes in WORK.
set -euo pipefail

TAG=blessh-v0.3.2
TARGET=armv7-unknown-linux-gnueabihf
GLIBC=2.36
WORK=${WORK:-/tmp/blessh-armhf}
OUT=$(cd "$(dirname "$0")" && pwd)/_build

mkdir -p "$WORK" "$OUT"
export RUSTUP_HOME=$WORK/rustup CARGO_HOME=$WORK/cargo CARGO_TARGET_DIR=$WORK/target
export XDG_CACHE_HOME=$WORK/cache ZIG_GLOBAL_CACHE_DIR=$WORK/zig ZIG_LOCAL_CACHE_DIR=$WORK/zig-local
export PATH=$WORK/cargo/bin:$WORK/venv/bin:$PATH

if [ ! -x "$WORK/venv/bin/cargo-zigbuild" ]; then
    python3 -m venv --without-pip "$WORK/venv"
    wheel=$(curl -fsS https://pypi.org/simple/pip/ |
        grep -oE 'https://files[^"#]*pip-[0-9.]+-py3-none-any.whl' | tail -1)
    curl -fsS -o "$WORK/${wheel##*/}" "$wheel"
    "$WORK/venv/bin/python" "$WORK/${wheel##*/}/pip" install -q --no-cache-dir ziglang cargo-zigbuild
fi
if [ ! -x "$WORK/cargo/bin/cargo" ]; then
    curl -fsS -o "$WORK/rustup-init" \
        https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init
    chmod +x "$WORK/rustup-init"
    "$WORK/rustup-init" -y -q --no-modify-path --profile minimal -t "$TARGET"
fi
[ -x "$WORK/cargo/bin/cargo-deb" ] || cargo install -q --locked cargo-deb
[ -d "$WORK/src" ] || git clone -q --depth 1 --branch "$TAG" https://github.com/lomalkin/blessh.git "$WORK/src"

cd "$WORK/src"
# Build only a clean checkout of the pinned tag.
test "$(git describe --tags --exact-match)" = "$TAG"
test -z "$(git status --porcelain)"
cargo zigbuild --release --locked --target "$TARGET.$GLIBC"
cargo deb -p blessh-client --no-build --no-strip --target "$TARGET" --output "$OUT/blessh_0.3.2_armhf.deb"

test "$(dpkg-deb -f "$OUT/blessh_0.3.2_armhf.deb" Architecture)" = armhf
(cd "$OUT" && sha256sum blessh_0.3.2_armhf.deb | tee SHA256SUMS)
