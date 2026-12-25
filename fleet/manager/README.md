# Fleet Workshop

One pygame-ce application for Lightbringer and Minnakht, with the same recovery
backend available as a CLI on Gadget. This manages application installers, not
disk formatting, OS flashing or modem firmware.

Install on the destination as its normal desktop user:

```sh
sh fleet/manager/install.sh lightbringer
# or: sh fleet/manager/install.sh minnakht
# or: sh fleet/manager/install.sh gadget
~/.local/bin/fleet-manager
```

The portable archive also has `install-gadget-recovery.sh`. Gadget installs only
the standard-library CLI and stock dialog menu, with no pygame download. Run
`make recover-adelaine` or `make recover-pouch` from its home directory afterward.
Set the operator key paths in its config; an existing key such as
`~/.ssh/id_adelaine_menu` may differ from the example. The phone's operator key
must be supplied separately if it is absent. Installation alone does not grant
SSH access to either target.

The installer creates an isolated per-user venv and desktop launcher. Python
3.11+, venv/pip, OpenSSH and a working SDL display are required. It installs
pygame-ce from the pinned requirements; it does not invoke host sudo or replace
system Python. Minnakht uses a 1024×600 landscape touch layout; add `--fullscreen`
when launching. Keyboard arrows select, Tab changes transport, Enter runs,
Escape cancels. Writes require a second Run/Enter confirmation in the GUI.

Configuration: `~/.config/fleet-manager/devices.json`. Set each maintenance
address, existing operator key file and verified known-hosts file for the
machine running the manager. Defaults are examples from this workstation,
not claims that those addresses or key files exist on Lightbringer/Minnakht.
No keys are learned automatically and no password is requested by the backend.
`BLE / blessh` uses the enrolled `/etc/fleet` registry and upstream blessh;
`USB / LAN SSH` uses the explicitly configured maintenance connection.
There is no automatic fallback between them.

Place the private per-device archives built by [fleet/blessh](../blessh/README.md)
in `~/.local/share/fleet-manager/bundles`, or pass `--bundles PATH`. The supplied
portable distribution includes the current staged archives in its `bundles`
directory. They contain credentials: keep the distribution private. The app
installer copies them into its owner-only bundle directory. Operator SSH keys
are separate and must already authorize maintenance access to the device.

Recovery sequence, selecting each device explicitly:

1. Maintenance connection → Status → Deliver → Preflight → Prepare on Adelaine
   and Pouch. Deliver verifies the bundle and copies it to the login account;
   it does not activate it. Prepare requires root or existing noninteractive
   sudo authority on the target. Its architecture/host-key checks fail closed.
2. Select Pouch → Probe. Then select Adelaine → Thumbnail/Latest and inspect
   the image, using maintenance or blessh as actually available.
3. Activate on each target. Test Pouch's LTE catalog/photo request path.
4. Retire on each target only after the new connection works. Rollback is a
   separate operation using the target's saved migration state.

The app exposes relay status/restart, camera catalog, JPEG preview/download,
single capture and stock terminal windows (`xterm` or `x-terminal-emulator`).
Camera actions target Adelaine. Selecting Capture requests one capture, not a
capture-and-download loop. Select Latest afterwards to retrieve it. Download
cancellation may take up to the bounded SSH transfer deadline (180 seconds).
Do not close the manager during a target write unless accepting an interrupted
migration; reconnect, inspect status and use Rollback rather than repeating it
blindly. Target-side prepare/activate/rollback remain under hardware qualification.

Gadget can use the maintenance recovery CLI **on its current 32-bit OS**:

```sh
fleet-manager --cli deliver --device adelaine --transport maintenance --execute
fleet-manager --cli prepare --device adelaine --transport maintenance --execute
fleet-manager --cli rollback --device kangaroo-pouch --transport maintenance --execute
```

Omit `--execute` to print a plan. A usable authenticated maintenance connection
is required to bootstrap blessh; the old camera GATT characteristic cannot
install software. Gadget itself still needs a 64-bit OS before installing the
upstream blessh server/client. Recovery over existing USB/LAN SSH does not.

Tests and headless rendering:

```sh
make -C fleet/manager test PYTHON="$PWD/.venv/bin/python"
SDL_VIDEODRIVER=dummy .venv/bin/python fleet/manager/app.py \
  --profile minnakht --smoke /tmp/fleet-workshop-minnakht.png
```

No device connection occurs during the screenshot smoke test. Packaging and
software tests do not establish live device connectivity or successful migration.
