#!/bin/bash
# Boot the image and check it over SSH. Fails if any unit failed.
set -euo pipefail
cd "$(dirname "$0")"
[ -x _build/air ] || ./build-air.sh
rm -f /tmp/bt-server-*
_build/air -s >_build/air.log 2>&1 &
air=$!
sleep 1
AIR=2 ./run.sh "$@" </dev/null >_build/boot.log 2>&1 &
vm=$!
trap 'pkill -P $vm qemu-system || :; wait $vm || :; kill $air' EXIT
vssh() {
    ssh -F /dev/null -i _build/key -p 2222 -o IdentitiesOnly=yes -o BatchMode=yes \
        -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR \
        -o ConnectTimeout=5 root@127.0.0.1 "$@"
}
start=$SECONDS
until vssh true 2>/dev/null; do
    kill -0 $vm || { echo 'VM exited early; see _build/boot.log'; exit 1; }
    [ $((SECONDS - start)) -lt 240 ] || { echo 'No SSH after 240 s; see _build/boot.log'; exit 1; }
    sleep 2
done
echo "SSH after $((SECONDS - start)) s"
vssh 'systemctl is-system-running --wait || :
uname -r; systemctl --failed --no-pager --no-legend --plain; ip -br a
zcat /proc/config.gz | grep -E "CONFIG_(VT|DEVTMPFS|USER_NS|PID_NS|IPC_NS|SYSVIPC|SECCOMP_FILTER|DRM_VIRTIO_GPU|DRM_BOCHS|DRM_SIMPLEDRM|DRM_VKMS|WIREGUARD|UHID)[ =]"
ls /dev/dri /sys/class/drm /sys/class/bluetooth 2>&1
ls -ld /home/minnakht; free -m | head -2; systemctl list-jobs --no-pager'
vssh 'ip -br a show usb0; systemctl is-active minnakht-devices systemd-networkd; networkctl --no-pager | head -30 | grep -E "usb0|enp"; nmcli -t device | grep -E "usb0|enp"; tail -1 /var/log/onn-sd-hook.log; systemctl is-enabled systemd-networkd-wait-online || :'
sleep 12
python3 ./screenshot.py _build/screen.png
vssh 'systemctl is-active minnakht-console seatd; journalctl -b -u minnakht-console --no-pager | tail -20; ps -o rss,comm -C sway,foot,python'
vssh 'bash -s' < ./ble-check.sh
failed=$(vssh 'systemctl --failed --no-legend --plain' | wc -l)
vssh systemctl poweroff || :
[ "$failed" = 0 ] || { echo "$failed failed unit(s)"; exit 1; }
echo PASS
