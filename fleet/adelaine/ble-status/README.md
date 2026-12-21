# BLE status for the replacement Adelaine

New device: Armbian 26.11.3 / Ubuntu resolute, kernel 6.18.65 aarch64.
SSH: root@10.0.0.241, current hostname rpizero2w. Password is not stored here.
BLE public address observed at qualification: B8:27:EB:0B:38:78.

The user approved standard Bluetooth packages. BlueZ 5.85 and Python D-Bus/GLib
bindings were available when deployment completed. An unrelated concurrent apt
operation held the package lock; our apt install returned without changing that
operation. No package lock was removed or process killed.

Deploy only the existing bin/adelaine-ble-agent and the service in this directory.
This does not deploy the legacy DietPi camera, display or network recovery stack.

## Camera extension

The owner requested direct Gadget → Adelaine camera commands and image retrieval
over BLE, without SSH or a shared network. `camera_commands.py` adds that narrow
surface when `ADELAINE_BLE_CAMERA_ONLY=1`; `camera.conf` explicitly opts into it.
The initial status-only service remains the default until that drop-in is installed.

From this directory in a complete repository checkout on Adelaine:

```sh
make help
make test
make install-camera  # root, on the existing Armbian camera installation
make status
```

The installer updates only the BLE agent/module/drop-in. It does not install the
legacy capture stack, alter camera schedules or change Wi-Fi. Its prerequisite
is the working native `/usr/local/sbin/adelaine-device capture` command and
`/var/lib/adelaine/images/`. Keep its existing implementation on this Armbian
image; do not overwrite it with the older DietPi deployment script.

Commands are `status`, `capture`, `image-info [ID]` and
`image-chunk ID OFFSET [SIZE]`. Capture calls the local capture utility once;
failure or failure to publish a new stored image returns an error. Image info
pins a numeric ID, byte count and SHA-256. Chunks are at most 240 bytes, base64
encoded with an exact offset and end marker. Numbered regular files are
exported; arbitrary paths, symlinks, shell commands and network configuration
are rejected. This camera surface uses the existing unauthenticated GATT
service; it is not an authenticated fleet terminal or an access-control change.

The Gadget client verifies the complete image before publishing it to disk and
never replays a timed-out capture. Tests pass for immutable IDs, bounds, symlink
rejection, visible capture failures and preservation of existing files on a
corrupt transfer. The extension is installed on the replacement Adelaine;
`systemctl show adelaine-ble -p Environment` confirms CAMERA_ONLY=1 and
STATUS_ONLY=0. Gadget retrieved image 284 directly over BLE: 20,027 bytes,
SHA-256 `b49b9081e09d75985711ce61d2e7b1fccb764a07e3dbf4bb90b76c04ccc8b1a0`,
in about 27 seconds. The native camera worker prints the exact captured path;
the BLE response uses that ID even if scheduled capture advances latest_id.
The USB bus currently contains no camera, so capture returns an explicit
`UVC capture device absent` error. A real new capture requires a connected UVC
camera and remains unqualified.

The unit sets ADELAINE_BLE_STATUS_ONLY=1. That mode accepts status, device-status,
and ping; other commands receive an explicit rejection. Status reports hostname
and global IPv4 addresses. BLE access is unauthenticated for this limited status
surface; it does not grant SSH, arbitrary execution, or camera control.
The default legacy agent behavior is unchanged for other deployments.

Installed paths:
- /usr/local/sbin/adelaine-ble-agent
- /etc/systemd/system/adelaine-ble.service
- /root/adelaine-ble-source/ (deployed source)

Enable with systemctl daemon-reload and systemctl enable --now bluetooth
adelaine-ble. Service startup powers the radio and registers the GATT service
and advertisement as adelaine. It has no network-online or Wi-Fi dependency.

Gadget client: gadget/kali/gadget-adelaine, using the shared explicit-LE transport
in gadget/handheld/scripts/adelaine_le.py. Its address file is
/etc/gadget/adelaine.address. Gadget menu, Makefile and gadget-utility expose it.

Verified: registered GATT application and advertisement in the server journal;
Gadget performed a BLE command/read exchange and received
`ok status host=rpizero2w ip=10.0.0.241`. Source tests cover the status reply and
rejection of remote control commands in status-only mode. Full power-cycle
qualification of this new service has not been performed.

Diagnostics: systemctl status adelaine-ble; journalctl -u adelaine-ble -b.
Disable: systemctl disable --now adelaine-ble. Existing Wi-Fi, SSH, camera and
other installed components are left managed by their existing setup.

Repeat-test limitation: after the first successful status exchange, Adelaine
became unavailable over both SSH and BLE. A repeat connection timed out and its
advertisement was absent. Cause and power state were not established. The new
Gadget status client now makes one 10-second connection attempt, returning an
error instead of spending over a minute retrying. Existing legacy transport
callers keep their prior defaults. Grafo was disconnected/asleep during the
repeat test, so simultaneous live keyboard and Adelaine links remain unqualified.
