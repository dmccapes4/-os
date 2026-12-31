#!/usr/bin/env bash
# install-apps.sh — run on Minnakht once it has internet to install the apps
# that the launcher tiles expect. Idempotent.
#
# Usage (on the tablet):
#   sudo bash /usr/lib/minnakht/host/install-apps.sh
#
# Or push from the host:
#   scp fleet/minnakht/host/install-apps.sh minnakht:/tmp/
#   ssh minnakht sudo bash /tmp/install-apps.sh
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
    echo "run as root (sudo)" >&2
    exit 1
fi

# Verify we can reach a mirror. No point running pacman if DNS is down.
if ! getent hosts mirror.archlinuxarm.org >/dev/null; then
    echo "mirror.archlinuxarm.org does not resolve — fix Wi-Fi or USB NAT first." >&2
    exit 1
fi

# The tablet's MediaTek kernel does not implement Landlock, so pacman 7's
# sandbox has to be disabled. This is the same flag as noted in tablet-wifi.md.
PAC=(pacman --disable-sandbox)

# Keyring bootstrap: fresh images have an empty pacman keyring. --init creates
# the machine's own key, --populate imports ArchLinuxARM master keys (shipped
# in /usr/share/pacman/keyrings/archlinuxarm.gpg from the archlinuxarm-keyring
# package). If the keyring is already populated these are no-ops.
if ! pacman-key --list-keys 2>/dev/null | grep -q '^pub '; then
    pacman-key --init
fi
if ! pacman-key --list-keys 2>/dev/null | grep -q 'archlinuxarm.org'; then
    # Fetch the master signing key by fingerprint and locally sign it so the
    # archlinuxarm-keyring package itself verifies.
    pacman-key --recv-keys 68B3537F39A313B3E574D06777193F152BDBE6A6
    pacman-key --lsign-key 68B3537F39A313B3E574D06777193F152BDBE6A6
fi

"${PAC[@]}" -Sy --noconfirm
# Install the keyring first so later package sigs verify without a prompt.
"${PAC[@]}" -S --needed --noconfirm archlinuxarm-keyring

# Launcher tile apps + `make` (console fires every button as `make <target>`).
# Keep in sync with the tile definitions in /usr/lib/minnakht/console.py and
# the recipes in /usr/lib/minnakht/Makefile.
PKGS=(
    make
    firefox
    mpv
    yt-dlp
    helix
    ranger
    btop
)

"${PAC[@]}" -S --needed --noconfirm "${PKGS[@]}"

echo
echo "Installed:"
for p in "${PKGS[@]}"; do
    if pacman -Qi "$p" >/dev/null 2>&1; then
        printf '  %-10s %s\n' "$p" "$(pacman -Q "$p" | awk '{print $2}')"
    else
        printf '  %-10s MISSING\n' "$p"
    fi
done

echo
echo "Restart the console to refresh the launcher tile states:"
echo "  systemctl restart minnakht-console.service"
