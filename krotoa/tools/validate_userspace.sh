#!/bin/bash
# ARM64 SSH round trip under emulation, entirely inside an isolated container.
# This validates userspace, not the phone kernel, USB, charging, or boot chain.
set -euo pipefail
test -f /.dockerenv
BASE=/work/build/rootfs
RESCUE=/work/build/$(python3 -c 'import json; print(json.load(open("/work/config/build.json"))["rescue_release"])')
RECORD=/work/evidence/validation/userspace-$(date -u +%Y%m%dT%H%M%S%NZ)
HANDLER=krotoa-arm64-validate
OWN_HANDLER=0
SERVER=
mkdir "$RECORD"
mkdir -p "$RESCUE/run/sshd" "$BASE/tmp/krotoa-ssh-validation"
cp "$RESCUE/root/.ssh/authorized_keys" "$RECORD/operator-authorized-keys.saved"
cleanup() {
    if [ -n "$SERVER" ]; then kill "$SERVER" 2>/dev/null || true; wait "$SERVER" 2>/dev/null || true; fi
    cp "$RECORD/operator-authorized-keys.saved" "$RESCUE/root/.ssh/authorized_keys"
    rm -f "$RECORD/operator-authorized-keys.saved" "$RESCUE"/etc/ssh/ssh_host_*
    rm -rf "$BASE/tmp/krotoa-ssh-validation"
    for target in "$BASE" "$RESCUE"; do
        mountpoint -q "$target/dev" && umount -R "$target/dev" || true
        mountpoint -q "$target/proc" && umount "$target/proc" || true
    done
    if [ "$OWN_HANDLER" = 1 ]; then printf '%s\n' -1 > "/proc/sys/fs/binfmt_misc/$HANDLER"; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
mountpoint -q /proc/sys/fs/binfmt_misc || mount -t binfmt_misc binfmt_misc /proc/sys/fs/binfmt_misc
test ! -e "/proc/sys/fs/binfmt_misc/$HANDLER"
# Preserve argv[0] for BusyBox's exec(/proc/self/exe, [applet, ...]) path.
python3 /work/tools/register_binfmt.py krotoa-arm64-validate
OWN_HANDLER=1
for target in "$BASE" "$RESCUE"; do
    mount --rbind /dev "$target/dev"
    mount --make-rslave "$target/dev"
    mount -t proc proc "$target/proc"
done
chroot "$BASE" /usr/bin/ssh-keygen -q -t ed25519 -N '' -f /tmp/krotoa-ssh-validation/client
cp "$BASE/tmp/krotoa-ssh-validation/client.pub" "$RESCUE/root/.ssh/authorized_keys"
chroot "$RESCUE" /usr/bin/ssh-keygen -q -t ed25519 -N '' -f /etc/ssh/ssh_host_ed25519_key
chroot "$RESCUE" /usr/sbin/sshd -t -f /etc/ssh/sshd_config
{
    printf '[127.0.0.1]:2222 '
    cat "$RESCUE/etc/ssh/ssh_host_ed25519_key.pub"
} > "$BASE/tmp/krotoa-ssh-validation/known_hosts"
# Use a test-specific listen address; do not enable any external interface.
sed 's/ListenAddress 172.16.43.1/ListenAddress 127.0.0.1/' "$RESCUE/etc/ssh/sshd_config" > "$RESCUE/tmp/sshd-test.conf"
chroot "$RESCUE" /usr/sbin/sshd -D -e -f /tmp/sshd-test.conf -p 2222 > "$RECORD/sshd-test.log" 2>&1 &
SERVER=$!
for attempt in $(seq 1 20); do
    grep -q 'Server listening on 127.0.0.1 port 2222' "$RECORD/sshd-test.log" && break
    kill -0 "$SERVER"
    sleep 0.25
done
timeout 25 chroot "$BASE" /usr/bin/ssh -T -p 2222 \
    -i /tmp/krotoa-ssh-validation/client -o IdentitiesOnly=yes -o BatchMode=yes \
    -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/tmp/krotoa-ssh-validation/known_hosts \
    root@127.0.0.1 'uname -m; id -u; cat /etc/krotoa-build-id' > "$RECORD/ssh-roundtrip.txt"
grep -qx aarch64 "$RECORD/ssh-roundtrip.txt"
grep -qx 0 "$RECORD/ssh-roundtrip.txt"
grep -qx RAM_ONLY_NO_STORAGE_MOUNTS "$RECORD/ssh-roundtrip.txt"
chroot "$BASE" /usr/bin/dpkg --audit > "$RECORD/dpkg-audit.txt"
test ! -s "$RECORD/dpkg-audit.txt"
chroot "$BASE" /usr/bin/systemd-analyze --man=no verify \
    krotoa-usb.service krotoa-ssh-keys.service ssh.service systemd-logind.service \
    > "$RECORD/service-validation.txt" 2>&1
rm -f "$RESCUE/tmp/sshd-test.conf"
printf 'PASS: ARM64 SSH round trip, package audit, and startup service validation. No phone tested.\n'
