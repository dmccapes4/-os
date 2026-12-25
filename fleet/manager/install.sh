#!/bin/sh
# Per-user app install for Kali/Lightbringer, Arch/Minnakht or Gadget. No host sudo.
set -eu
profile=${1:-lightbringer}
case "$profile" in lightbringer|minnakht|gadget) ;; *) echo 'Choose lightbringer, minnakht or gadget' >&2; exit 2;; esac
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
dest="$HOME/.local/share/fleet-manager"
mkdir -p "$dest/fleet/manager" "$dest/fleet/blessh" "$HOME/.local/bin" "$HOME/.config/fleet-manager" "$HOME/.local/share/applications"
for name in app.py backend.py devices.example.json requirements.txt; do
    install -m 644 "$src/$name" "$dest/fleet/manager/$name"
done
install -m 644 "$src/../blessh/fleet_ssh.py" "$dest/fleet/blessh/"
if [ -d "$src/../../bundles" ]; then
    mkdir -p "$dest/bundles"
    chmod 700 "$dest/bundles"
    for bundle in "$src/../../bundles/"*.tar.gz; do
        test -f "$bundle" && install -m 600 "$bundle" "$dest/bundles/"
    done
fi
test -f "$HOME/.config/fleet-manager/devices.json" || install -m 600 "$src/devices.example.json" "$HOME/.config/fleet-manager/devices.json"
if [ "$profile" != gadget ]; then
    python3 -m venv "$dest/.venv"
    "$dest/.venv/bin/python" -m pip install -r "$dest/fleet/manager/requirements.txt"
else
    python3 -m venv --without-pip "$dest/.venv"
    install -m 700 "$src/gadget-recover" "$HOME/.local/bin/gadget-recover"
    install -m 600 "$src/recovery.mk" "$dest/recovery.mk"
    if ! grep -Fq '.local/share/fleet-manager/recovery.mk' "$HOME/Makefile" 2>/dev/null; then
        printf '\ninclude %s/.local/share/fleet-manager/recovery.mk\n' "$HOME" >> "$HOME/Makefile"
    fi
fi
cat > "$HOME/.local/bin/fleet-manager" <<EOF
#!/bin/sh
exec "$dest/.venv/bin/python" "$dest/fleet/manager/app.py" --profile "$profile" "\$@"
EOF
chmod 755 "$HOME/.local/bin/fleet-manager"
if [ "$profile" = gadget ]; then
    # No pygame import or graphical session is needed for the handheld CLI.
    printf '#!/bin/sh\nif [ "$#" -eq 0 ]; then exec "$HOME/.local/bin/gadget-recover"; fi\nexec "%s/.venv/bin/python" "%s/fleet/manager/app.py" --profile gadget "$@"\n' "$dest" "$dest" > "$HOME/.local/bin/fleet-manager"
fi
cat > "$HOME/.local/share/applications/fleet-manager.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Fleet Workshop
Comment=Install, recover and operate fleet devices over blessh or maintenance SSH
Exec=$HOME/.local/bin/fleet-manager
Terminal=false
Categories=System;Utility;
EOF
echo "Installed. Launch: $HOME/.local/bin/fleet-manager"
echo 'Gadget terminal recovery: fleet-manager --cli deliver --device adelaine --transport maintenance --execute'
