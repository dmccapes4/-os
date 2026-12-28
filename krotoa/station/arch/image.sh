#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../../build/station/arch"
if [[ -n "${KROTOA_BOARD:-}" ]]; then cd handset; fi
tmp=$(mktemp ./krotoa.XXXXXX)
trap 'unlink "$tmp"' EXIT
truncate -s 6G "$tmp"
mke2fs -q -F -t ext4 -L krotoa-arch -d krotoa.tar "$tmp"
e2fsck -fn "$tmp"
mv "$tmp" krotoa-arch.ext4
trap - EXIT
sha256sum krotoa.tar krotoa-arch.ext4 > SHA256SUMS
cat SHA256SUMS
