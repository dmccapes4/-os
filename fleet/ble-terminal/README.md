# Fleet terminals over BLE

The tablet initiates a BLE connection; the provider forwards an ordered byte
stream to **only `127.0.0.1:22`** on its own device. Normal OpenSSH handles
host verification, keys, encryption, login and PTYs. Nothing implements its
own login or terminal emulator. Attach the device's existing tmux session to
mirror its physical terminal. Gadget's session is `gadget`.

BLE is independent of Wi-Fi, camera capture and hotspot availability. Saved
devices are connection hints, not an allowlist. Names and MAC addresses are
not authentication: SSH host keys remain required. The provider accepts one
central at a time; OpenSSH ControlMaster multiplexes terminals over that link.
The tablet may hold separate links to several providers and its keyboard.

On a Linux peer with BlueZ, SSH, Python D-Bus/GLib bindings and Python venv:

```sh
sh install.sh gadget # run as root on the target; use its short fleet name
journalctl -u fleet-ble-terminal -n 40 --no-pager
```

Install the distribution's `python-bleak` / `python3-bleak` for the client.
The venv uses distribution bindings; `requirements.txt` documents dependencies.
No package installation, key authorization, radio power change or network
configuration is hidden in this installer. Explicitly enable Bluetooth first.

```sh
.venv/bin/python client.py --scan
ssh -o StrictHostKeyChecking=yes -o HostKeyAlias=fleet-gadget \
  -o 'ProxyCommand=/opt/fleet-ble/.venv/bin/python /opt/fleet-ble/client.py gadget' \
  -t kali@gadget tmux new-session -A -s gadget
```

Pin each peer's host key under `fleet-NAME` through an already authenticated
connection or a locally verified fingerprint. Authorize the tablet's **public**
key on that peer. Private keys stay on their originating device. Disconnect
cleans up the local SSH socket; there is no background scan or render clock.

The client handles SIGTERM/SIGHUP by cancelling its async operation, allowing
Bleak to disconnect BlueZ before exit. Killing a ProxyCommand without cleanup
had left an orphan radio connection after its process exited, preventing a new
advertisement scan from finding Gadget. A live test opened Gadget's GATT stream,
sent SIGTERM, observed exit status 143 and verified `Connected: no`. Only that
peer link was disconnected; the adapter and other peripherals were not reset.

The UUIDs are in `protocol.py`; RX uses acknowledged 20-byte writes and TX
uses paced 20-byte notifications, including controllers with ATT MTU 23.
Throughput is for interactive shells, not media transfer. No hardware claim
follows from seeing an advertisement: SSH login, stream integrity and
disconnect/reconnect still need qualification on each radio combination.
