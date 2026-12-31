#!/usr/bin/env bash
# push_tablet_key.sh — authorize the Minnakht tablet to SSH into every fleet
# device. Run from the workstation; uses our existing SSH access to each
# device, so it works even though the tablet has no Wi-Fi yet (only USB CDC).
#
# Idempotent. Re-run as devices come online. Prints OK / SKIP / FAIL per host.
#
#   Usage:
#     fleet/common/scripts/push_tablet_key.sh                 # all fleet hosts
#     fleet/common/scripts/push_tablet_key.sh hf 2nd lucifer  # just these
#
#   Options via env:
#     TABLET_PUB   explicit pub-key line (overrides the SSH-read default)
#     DRY_RUN=1    print what would be done, change nothing
#     TIMEOUT      ssh ConnectTimeout, default 5

set -euo pipefail
cd "$(dirname "$0")"

TIMEOUT=${TIMEOUT:-5}
SSH_OPTS=(-o "ConnectTimeout=${TIMEOUT}" -o BatchMode=yes)

# The tablet's outbound identity. Read it live by default so a rotated key is
# picked up automatically.
if [ -z "${TABLET_PUB:-}" ]; then
    TABLET_PUB=$(ssh "${SSH_OPTS[@]}" minnakht cat /home/minnakht/.ssh/id_ed25519.pub) \
        || { echo "cannot reach tablet over ssh minnakht (USB CDC 172.16.44.1)" >&2; exit 1; }
fi
printf 'tablet pub: %s\n\n' "$TABLET_PUB"

# All fleet hosts we try by default. Add or remove as the fleet changes.
HOSTS_ALL=(hf 2nd lucifer gadget adelaine onyx)
HOSTS=("${@:-${HOSTS_ALL[@]}}")

# Resolve this host's own IPs so we can handle the self case without SSH-to-self.
SELF_IPS=$(hostname -I 2>/dev/null || ip -4 -o addr | awk '{print $4}' | cut -d/ -f1)

ok=0; skip=0; fail=0
for host in "${HOSTS[@]}"; do
    printf '%-14s ' "$host"
    if [ "${DRY_RUN:-}" = 1 ]; then
        echo DRY_RUN
        continue
    fi
    # Detect self: compare resolved host IP with our own interfaces.
    host_ip=$(ssh -G "$host" 2>/dev/null | awk '$1=="hostname"{print $2}')
    if printf '%s\n' $SELF_IPS | grep -qxF "$host_ip"; then
        install -d -m 700 "$HOME/.ssh"
        touch "$HOME/.ssh/authorized_keys"
        chmod 600 "$HOME/.ssh/authorized_keys"
        if grep -qF "$TABLET_PUB" "$HOME/.ssh/authorized_keys"; then
            echo "already-present (self)"
        else
            echo "$TABLET_PUB" >> "$HOME/.ssh/authorized_keys"
            echo "appended (self)"
        fi
        ok=$((ok+1))
        continue
    fi
    if ! ssh "${SSH_OPTS[@]}" -o StrictHostKeyChecking=accept-new "$host" true 2>/dev/null; then
        echo SKIP "(unreachable)"
        skip=$((skip+1))
        continue
    fi
    # `ssh -T` with stdin here-string avoids tty allocation; the remote shell
    # is bash or dash. mkdir / touch / grep / echo are POSIX.
    if ssh "${SSH_OPTS[@]}" "$host" "
        install -d -m 700 \"\$HOME/.ssh\"
        touch \"\$HOME/.ssh/authorized_keys\"
        chmod 600 \"\$HOME/.ssh/authorized_keys\"
        if grep -qF \"$TABLET_PUB\" \"\$HOME/.ssh/authorized_keys\"; then
            echo already-present
        else
            echo \"$TABLET_PUB\" >> \"\$HOME/.ssh/authorized_keys\"
            echo appended
        fi
    " 2>&1 | tail -1; then
        ok=$((ok+1))
    else
        echo FAIL
        fail=$((fail+1))
    fi
done

echo
printf 'done: %d ok, %d skipped, %d failed\n' "$ok" "$skip" "$fail"
test "$fail" = 0
