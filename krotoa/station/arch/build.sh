#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
umask 022
build="$PWD/../../build/station/arch"
keys="$PWD/../../../fleet/minnakht/image/mkosi.sandbox"
mkdir -p "$build"/{overlay,packages/cache/pacman/pkg,incremental/arch~rolling~arm64~main.metadata.cache/cache/pacman/pkg}
args=("--sandbox-tree=$keys")
if [[ ! -d /usr/share/makepkg ]]; then
    tree="$PWD/../../../fleet/minnakht/image/_build/makepkg-tree"
    test -d "$tree/usr/share/makepkg" || { echo "Install makepkg on the build host"; exit 1; }
    args+=("--sandbox-tree=$tree")
fi
out="$build"
if [[ -n "${KROTOA_BOARD:-}" ]]; then
    out="$build/handset"
    mkdir -p -m 0700 "$out"
fi
mkosi --force --output-directory="$out" "${args[@]}" build
chmod 600 "$out/krotoa.tar"
