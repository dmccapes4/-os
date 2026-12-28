#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p artifacts/offline-ai build/station/src
if [[ -x build/station/tools/usr/bin/cmake ]]; then
    export PATH="$PWD/build/station/tools/usr/bin:$PATH"
    export LD_LIBRARY_PATH="$PWD/build/station/tools/usr/lib/x86_64-linux-gnu:${LD_LIBRARY_PATH:-/usr/lib}"
    if [[ -x build/station/tools/usr/bin/aarch64-linux-gnu-g++-15 ]]; then
        CROSS_CXX=${CROSS_CXX:-aarch64-linux-gnu-g++-15}
    fi
fi
fetch() {
    local out="$1" hash="$2" url="$3"
    if [[ ! -f "$out" ]]; then
        curl -fLSs --retry 2 --proto '=https' --proto-redir '=https' "$url" -o "$out.part"
        echo "$hash  $out.part" | sha256sum -c -
        mv "$out.part" "$out"
    fi
    echo "$hash  $out" | sha256sum -c -
}
if [[ "$1" == assets ]]; then
    cd artifacts/offline-ai
    fetch Qwen3-1.7B-Q4_K_M.gguf b139949c5bd74937ad8ed8c8cf3d9ffb1e99c866c823204dc42c0d91fa181897 \
        https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/resolve/d7f544eead698dbd1f15126ef60b45a1e1933222/Qwen3-1.7B-Q4_K_M.gguf
    fetch ggml-base.en-q5_1.bin 4baf70dd0d7c4247ba2b81fafd9c01005ac77c2f9ef064e00dcf195d0e2fdd2f \
        https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-base.en-q5_1.bin
    exit
fi
cd build/station
cross=(-DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64
       -DCMAKE_C_COMPILER=aarch64-linux-gnu-gcc -DCMAKE_CXX_COMPILER="${CROSS_CXX:-aarch64-linux-gnu-g++}"
       -DCMAKE_EXE_LINKER_FLAGS=-static -DGGML_CPU_ARM_ARCH=armv8-a)
arch=arm
if [[ "$1" == host ]]; then
    cross=()
    arch=host
fi
build() {
    local name="$1" pin="$2" target="$3" dir="src/$1"
    if [[ ! -d "$dir/.git" ]]; then
        git init -q "$dir"
        git -C "$dir" fetch --depth 1 "https://github.com/ggml-org/$name.cpp.git" "$pin"
        git -C "$dir" checkout -q --detach FETCH_HEAD
    fi
    test "$(git -C "$dir" rev-parse HEAD)" = "$pin"
    test -z "$(git -C "$dir" status --porcelain --untracked-files=no)"
    cmake -S "$dir" -B "$name-$arch" -DCMAKE_BUILD_TYPE=Release \
        "${cross[@]}" -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF -DGGML_CPU_KLEIDIAI=OFF \
        -DGGML_OPENMP=OFF -DGGML_LLAMAFILE=OFF -DLLAMA_OPENSSL=OFF -DLLAMA_CURL=OFF \
        -DWHISPER_BUILD_TESTS=OFF -DLLAMA_BUILD_TESTS=OFF
    cmake --build "$name-$arch" -j "${JOBS:-4}" --target "$target"
}
build whisper 9386f239401074690479731c1e41683fbbeac557 whisper-cli
build llama 39e0748777b8a47d1cf513f5f094fe7fc27f62df llama-server
