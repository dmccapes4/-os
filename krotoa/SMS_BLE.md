# Temporary SMS and BLE appliance profile

Krotoa's installed Debian system already has the handset-specific kernel,
firmware, ModemManager cellular setup and BlueZ controller setup. The temporary
profile adds one system service; it does not flash or replace `userdata`.

The service:

- records existing SMS as a baseline on first start;
- replies `sup` once when a later received SMS is exactly `hey`, ignoring case
  and surrounding whitespace;
- maintains a connection to one explicitly configured BLE address;
- never changes SIM, PIN, APN, modem calibration, modem partitions or pairing;
- retains a small receipt in `/var/lib/krotoa-sms-ble/state.json` and logs to
  `journalctl -u krotoa-sms-ble.service`.

From the repository root, first perform the read-only identity, modem and
Bluetooth preflight:

```sh
python3 krotoa/tools/install_sms_ble.py --ble-address XX:XX:XX:XX:XX:XX
```

Only after the output identifies hostname `krotoa`, serial `ZL8324ZNRK`,
Debian 12, a ModemManager modem and a BlueZ controller, install it:

```sh
python3 krotoa/tools/install_sms_ble.py \
  --ble-address XX:XX:XX:XX:XX:XX --install
```

Send `hey` from another phone after the service reports its initial baseline.
The reply should be `sup`. Watch both functions without changing state:

```sh
ssh -F /dev/null -i ~/.ssh/id_ed25519 \
  -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes \
  -o UserKnownHostsFile="$PWD/krotoa/config/krotoa-known-hosts-20261212" \
  root@172.16.43.1 \
  'systemctl is-active krotoa-sms-ble.service; journalctl -u krotoa-sms-ble.service -n 40 --no-pager'
```

Rollback is non-destructive:

```sh
ssh -F /dev/null -i ~/.ssh/id_ed25519 \
  -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes \
  -o UserKnownHostsFile="$PWD/krotoa/config/krotoa-known-hosts-20261212" \
  root@172.16.43.1 \
  'systemctl disable --now krotoa-sms-ble.service'
```

Disabling leaves the receipt and installed files in place for inspection. It
does not disturb Krotoa's photo service, cellular configuration or saved data.

