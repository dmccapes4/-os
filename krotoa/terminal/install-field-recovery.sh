#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
test "$(id -u)" = 0
install -D -m 755 ../../fleet/common/make_targets.py /usr/local/lib/fleet/make_targets.py
backup=$(mktemp -d /var/backups/krotoa-field-recovery-20261214.XXXXXX)
put() {
    local src=$1 dest=$2 mode=$3
    if [[ -e "$dest" ]]; then
        mkdir -p "$backup$(dirname "$dest")"
        cp -a "$dest" "$backup$dest"
    fi
    install -D -m "$mode" "$src" "$dest"
    sha256sum "$dest" >> "$backup/installed.sha256"
}
put krotoa-hotspot-ctl /usr/local/sbin/krotoa-hotspot-ctl 755
put ../network-rootfs/usr/local/sbin/krotoa-hotspot-watch /usr/local/sbin/krotoa-hotspot-watch 755
put krotoa_keyboard.py /opt/krotoa-terminal/krotoa_keyboard.py 755
put Makefile /scripts/krotoa.mk 644
[[ -e /scripts/Makefile ]] || printf 'include /scripts/krotoa.mk\n' >/scripts/Makefile
echo "Installed; backups: $backup"
