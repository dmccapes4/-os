# Laptop fleet console

A local HTML control panel for Gadget, Adelaine and Krotoa. Uses Python's standard
library, existing OpenSSH and your existing keys. No Pygame, cloud service, Python
package installation or device image is required.

From the repository on the Victus laptop (or this workstation):

```sh
python3 fleet/console/server.py --open
```

Open <http://127.0.0.1:8769/>. Stop with Ctrl+C in the launching terminal.
The server binds **only localhost**. Its action API requires a session token and
rejects other Host headers. Do not expose this development console on a public
interface or forward its port.

Each card shows SSH/connection status, Wi-Fi addresses, Bluetooth state and
service status. Buttons run real Makefile utilities and retain their output,
including errors. Bluetooth scans are explicit actions, never background loops.
Status refreshes every 30 seconds while the page is visible. USB inventory lists
actual USB data devices attached to the machine running the server; power-only
connections cannot be inferred.

Defaults:

| Device | Access | Key |
| --- | --- | --- |
| Gadget | `dylan@10.0.0.159` | `~/.ssh/id_gadget` |
| Adelaine | `root@10.0.0.241`, or `10.42.0.199` through Krotoa USB | `~/.ssh/id_adelaine` |
| Krotoa | `root@172.16.43.1` | `~/.ssh/id_ed25519` |

Override with `GADGET_HOST`, `ADELAINE_HOST`, `KROTOA_HOST` and corresponding
`GADGET_KEY`, `ADELAINE_KEY`, `KROTOA_KEY` environment variables. Authorize the
laptop's own public keys on the devices; do not copy private keys from another
machine. Known host verification remains enabled. Krotoa uses the repository's
verified known-host file; the other two use the laptop's SSH known_hosts.

The HTML, JavaScript and Python server all run on the laptop. No CDN, hosted
website, internet connection or running workstation is needed. SSH controls
need a local route to the device; Adelaine BLE fallback uses a reachable Gadget.
The laptop does not yet speak Adelaine GATT directly through its own Bluetooth
adapter.

If the remembered SSH paths fail, the console asks Adelaine for its current
DHCP address over BLE through Gadget and retries SSH using the saved host key.
If direct SSH is unavailable, Gadget can also relay SSH to that discovered
address. This handles address changes without tying the Pi to one Wi-Fi network.

If Adelaine has no IP connection, camera, screen, Grafo and hotspot-join controls
can use its BLE service through Gadget. Gadget itself must be reachable by SSH
for that relay. Pair/connect takes a Bluetooth address from a scan. Keyboards
that request interactive pairing codes may require `bluetoothctl` on the device;
errors and pairing output are shown, not suppressed.

Wi-Fi credential editing remains in the native device tools (`nmtui` on Gadget/
Krotoa, DietPi config on Adelaine). The console currently scans/lists Wi-Fi and
can request Adelaine's existing Krotoa connection; it does not edit passwords.

The dashboard does not turn Krotoa's AP on automatically. Use Hotspot on/off
explicitly. Saving Adelaine's Krotoa profile does not require the AP to run.


## Desktop installation

Run `bash fleet/console/install-local.sh` from a checked-out copy. This adds a
**Fleet Controls** application shortcut and a user service. No sudo or new package
is required. Stop it with `systemctl --user stop fleet-console`; disable automatic
startup with `systemctl --user disable --now fleet-console`.

Optional SSH host/key overrides belong in `~/.config/fleet-console.env` as
`NAME=value` lines. On Lightbringer, `GADGET_KEY`, `ADELAINE_KEY`, and `KROTOA_KEY`
point to `/home/dylan/.ssh/id_ed25519`. Public-key authorization is separate from
installing this app. The phone's USB network must be connected and configured
on the laptop to use `172.16.43.1`; power-only USB does not provide SSH.

Lightbringer's checkout is `/home/dylan/dev/kyrios-os`. It was copied using a Git
bundle because HTTPS cloning requested GitHub authentication. Its origin remains
`git@github.com:dmccapes4/-os.git`; future pulls require that laptop's GitHub access.
Private SSH keys were not copied between machines.
