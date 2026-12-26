#!/bin/bash
# Runs inside the VM: real blessh from adapter hci0 to a server on hci1.
set -euo pipefail
modprobe hci_uart
for n in 0 1; do systemd-run -q --unit="air$n" btattach -B "/dev/hvc$n" -P h4; done
for _ in $(seq 20); do [ -d /sys/class/bluetooth/hci1 ] && break; sleep 1; done
sleep 3
systemctl is-active --quiet bluetooth || { echo "bluetoothd did not start with the adapter"; exit 1; }
for i in 0 1; do timeout 5 btmgmt --index "$i" power on </dev/null >/dev/null; done
ssh-keygen -q -t ed25519 -N '' -f /root/.ssh/id_ed25519
cat /root/.ssh/id_ed25519.pub >> /root/.ssh/authorized_keys
systemctl start blessh-session.socket
systemd-run -q --unit=air-server blessh server run --adapter hci1 --name vm-gadget
sleep 4
head -c 200000 /dev/urandom > /tmp/blob
for mode in l2cap gatt; do
    export BLESSH_PROXY_ARGS='--adapter hci0'
    [ $mode = l2cap ] || BLESSH_PROXY_ARGS+=' --gatt'
    timeout 100 blessh -o StrictHostKeyChecking=accept-new -o BatchMode=yes root@vm-gadget \
        'cat > /tmp/up; cat /tmp/up' < /tmp/blob > /tmp/down
    [ "$(sha256sum < /tmp/blob)" = "$(sha256sum < /tmp/down)" ]
    echo "blessh over $mode: 200 KB there and back, identical"
done
