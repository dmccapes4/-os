# Fleet communications through blessh

The fleet uses upstream **blessh 0.3.2**, unmodified, and the system OpenSSH
client/server. `upstream.json` pins its release, commit and package checksums.
There is no fleet GATT command characteristic, chunk protocol, pairing,
Wi-Fi lookup, hotspot startup or network fallback in the replacement clients.

```
Pouch outbound HTTPS over LTE → durable photo job
                             → SSH → blessh → BLE → blessh → sshd
                                                          → fleet-camera
                             ← JSON or raw JPEG over SSH ←
                             → verified HTTPS photo upload / acknowledgement
```

Terminals use the same SSH connection mechanism. Stock SSH commands, SFTP and
port forwarding remain available to authenticated fleet users. Photo operations
use a small local CLI on Adelaine; blessh handles the BLE transport. No HTTP
request ID, log output or image metadata is interpreted as an update command.
The remote delivery/bootstrap channel is a separate next step.

## Identity and radio names

`/etc/fleet/peers.json` maps logical names to generic radio names, for example
`adelaine → wifi-extender-a17`, `kangaroo-pouch → pihole-b42`. The hostname is
not changed. The fleet scan UI filters to that registry. Discovery results are
unverified candidates until SSH validates the pinned host key.

The server omits blessh's `--discoverable` flag. Its name and advertisement are
still visible to a BLE scanner; the generic name is obfuscation, not access
control. See [upstream visibility documentation](https://github.com/lomalkin/blessh/blob/blessh-v0.3.2/docs/linux.md#visibility).

Each enrolled device has a distinct SSH identity. The staging directory is
private, and each device archive contains **only that device's private key**,
the enrolled public keys, and the pinned host keys. Deliver archives through an
authenticated protected channel. Checksums detect changes; a checksum stored
beside a bundle does not authenticate an untrusted delivery channel.

BLE sessions use a separate `/etc/blessh/sshd_config`: only the enrolled local
account and `/etc/fleet/authorized_keys/%u` are accepted, with public-key
authentication required. Existing network SSH configuration, passwords, Grafo
bonds, LTE, APN, camera scheduling and OS/boot images are not edited. The legacy
Adelaine startup/radio helpers are switched to blessh during activation so they
cannot revive GATT after reboot. Fleet keys
authorize normal access to the selected account; on Adelaine that is `root`.
Treat a lost enrolled device's private key as an account credential to revoke.

## Commands after activation

```sh
fleet scan
fleet ssh adelaine
fleet exec adelaine -- uptime
fleet ssh gadget -- tmux new-session -A -s gadget
fleet-photos list
fleet-photos thumbnail --id 7
fleet-photos latest
fleet-photos capture --thumbnail
make -C /opt/fleet-blessh/current/fleet/blessh terminal DEVICE=adelaine
```

`gadget-adelaine`, `pouch-adelaine`, Minnakht's BLE terminal, the local fleet
console, and the older Krotoa photo entrypoint use this common implementation.
The historical handheld Script Deck adapter also delegates to fleet SSH.
Hardware peripherals such as Grafo and the Pico voltmeter retain their own
keyboard/measurement protocols; they are not Linux SSH servers.

`fleet-camera status|list|capture|info|export` is the on-device interface.
`info` returns an immutable image ID, size and checksum. `export ID` writes only
JPEG bytes to stdout. Transfers are bounded at 16 MiB and 180 seconds, verified
before atomic publication, and remove partial temporary files on failure.
Capture runs once with a cross-process lock; a lost capture response is reported
as unknown and never automatically recaptured. A full file transfer restarts
from the same ID on a later attempt; byte-offset resume is not implemented.

## Build deployment bundles on the workstation

Use the repository venv:

```sh
.venv/bin/python -m unittest discover -s fleet/blessh/tests
make -C fleet/blessh stage PYTHON="$PWD/.venv/bin/python" \
    INVENTORY=/private/path/inventory.json OUTPUT=/private/path/new-stage
```

Inventory schema:

```json
{"peers": {
  "adelaine": {"architecture":"arm64", "host_key":"ssh-ed25519 BASE64_PUBLIC_HOST_KEY"},
  "kangaroo-pouch": {"architecture":"arm64", "host_key":"ssh-ed25519 BASE64_PUBLIC_HOST_KEY"}
}}
```

Obtain full public host keys through existing verified trust or a physically
verified connection. Never learn them from an unauthenticated advertisement.
`stage.host_key()` can extract an unambiguous Ed25519 entry from a known-hosts
file. The target preflight compares the bundle's expected key with its own
installed host key and refuses a mismatch before changing files.

The output includes `STAGING.json`, private per-device archives, extracted
bundles, and private originating identities. Archives contain the source,
verified upstream package files, enrollment and a manifest. Nothing is deployed
by `stage`. Keep the entire output outside Git with owner-only permissions.
After reviewing source changes, `stage.py --refresh` rebuilds that same stage
with its existing device identities; it does not create a second fleet of keys.

Upstream currently supports **64-bit arm64 and amd64**, BlueZ ≥5.55, systemd
and OpenSSH. These application helpers require Python ≥3.11. The staged target
preflight checks architecture, host identity, account, executable dependencies
and that the upstream binary runs. It does not install distro dependencies.
Gadget's current 32-bit Kali is explicitly blocked; migrate it to a 64-bit OS
before installing this release. The Zero 2 W hardware supports that migration.
See [upstream Linux requirements](https://github.com/lomalkin/blessh/blob/blessh-v0.3.2/docs/linux.md#requirements).

## Two-phase migration on the targets

After trusted delivery and extraction, run these commands as root **on the
target**, in its extracted `source/fleet/blessh` directory:

1. `make prepare` on Adelaine, then Pouch. It installs the upstream binary,
   units and BLE-only SSH policy alongside the old transport, preserving the
   current relay and creating an explicit rollback backup.
2. On Pouch: `make probe`. This authenticates Adelaine and reads status/catalog
   over blessh. It does not capture a photo.
3. Test `fleet-photos thumbnail --output /tmp/blessh-preview.jpg` on Pouch,
   then an original JPEG. Check the visible image and confirm the LTE relay
   remains connected. Test a separate unauthorized client is rejected.
4. `make activate` on Adelaine, then Pouch. Pouch activation requires a probe
   receipt less than ten minutes old and refuses to interrupt a pending relay
   job. The new relay retains the existing queue URL, token, durable job phases
   and no-repeat capture policy. Verify one LTE catalog and thumbnail request.
5. Only after both ends work: `make retire` on both. This stops/disables the
   retired custom GATT services, masks them against accidental restart, and turns ordinary discoverability/pairing off.
   It also changes the controller's public alias to its generic radio name.
   Existing keyboard bonds are retained.
6. If needed: `make rollback` from the delivered directory. This restores saved
   applications, enrollment, config, ownership, and prior service/radio states.
   It preserves source and backup evidence. The created `_blessh` system account
   may remain unused after rollback; no firmware/OS image is replaced.

Prepare deliberately leaves the old advertisements available until the new
path is validated. Do not call the field devices migrated or hidden before
retirement. The supplied bundle is an initial-migration tool; it refuses to
overwrite an outstanding prepared migration. Subsequent upgrades need an
explicit backup lifecycle rather than silently erasing rollback state.

The old `fleet/ble-terminal/install.sh`, Adelaine DietPi deployment, and camera
GATT install target refuse installation. Historical GATT source/tests remain
for rollback diagnosis, but no replacement client or bundle installs them.

## Validation limits

Automated checks cover strict peer enrollment, host pinning, anonymous-key
rejection through real OpenSSH, binary integrity, size/deadline enforcement,
partial-file cleanup, capture ambiguity and durable upload retry. Real OpenSSH
tests replace BLE with a stdio link; they do not qualify a physical radio.
Live BlueZ/blessh interoperability, supported BlueZ/kernel versions, reconnects,
camera/scheduled-capture contention and the two-device rollback still require
hardware testing before retiring the field channel.
