# Adelaine, Gadget and Krotoa: recent-change audit

Date: 14 December 2026, Pacific. Prepared after the operator reported that
Krotoa could not start its hotspot, Gadget could not connect to BLE services,
and Adelaine's camera was unusable.

Follow-up: the [field-failure after-action report](2026-12-14-field-failure-after-action.md)
adds the operator's photographs and subsequent successful read-only inspection
of all three devices. The unreachable-device observations below describe the
earlier audit attempt, not their state at the follow-up.

## Scope and evidence limits

This audits the recent device controls, screen sleep, monitor changes, remote
listener activation and photo deletion, plus the preceding on-demand hotspot
implementation needed to understand those changes. It uses the current local
source and recorded tool results. It is not a fresh successful device inspection.

Read-only SSH attempts during this audit failed:

- Adelaine, `10.0.0.241`: connection timed out.
- Gadget, `10.0.0.159`: no route to host.
- Krotoa, `172.16.43.1`: connection timed out.

Those results do not establish why the devices became unreachable. The previous
successful checks are historical, not proof that the devices currently work.
No device configuration was changed during this audit.

Git is not a clean deployment ledger here. The checkout has many modified and
untracked files from accumulated work. No commit or push was made for the recent
controls. A full `git diff HEAD` mixes older work with these changes, and omits
untracked new files unless explicitly included. Device backup comparison could
not be completed while the devices were unreachable.

## 1. Krotoa: hotspot startup was coupled to BLE

Relevant source:

- [On-demand installer](../../krotoa/tools/install_adelaine_on_demand.py:111)
- [Retrieval and AP startup](../../krotoa/network-rootfs/usr/local/sbin/krotoa-adelaine:189)
- [Remote listener](../../krotoa/network-rootfs/usr/local/sbin/krotoa-photo-remote:74)

The on-demand installer replaces the persistent-hotspot policy with:

```sh
systemctl disable --now krotoa-hotspot.service
nmcli connection modify krotoa-hotspot connection.autoconnect no
nmcli --wait 10 connection down krotoa-hotspot
```

Disabling a service prevents automatic startup; it does not by itself prevent
an explicit manual start. I cannot attribute a failed manual start solely to
these commands without its journal/error.

The photo-request path introduces a separate, concrete dependency:

```python
ble.open()  # runs before any AP startup
# ...
run('nmcli', 'radio', 'wifi', 'on')
# ...
run('nmcli', '--wait', '25', 'connection', 'up', AP, 'ifname', 'wlan0', ...)
```

If BLE connection or characteristic discovery fails, this path never reaches
hotspot startup. The phone's basic AP function is therefore dependent on the
camera's BLE control service when invoked through photo retrieval. Cleanup
also switches Wi-Fi back off when it was off before the request. An independent
manual AP recovery path was not requalified after these changes.

The last Krotoa deployment added a log line to `krotoa-photo-remote` and ran:

```sh
systemctl enable --now krotoa-photo-remote.service
```

The queue and phone pending file were checked first. The listener authenticated
over cellular; the AP and retrieval service were inactive. That proved the
remote control connection only. It did not test a public request starting the
AP, reaching Adelaine, obtaining a fresh image, uploading it and cleaning up.

The earlier 19-second local transfer happened before the last capture/display
changes. It is not an integration test of the final deployed combination.

## 2. Gadget: BLE failure was observed and left unresolved

Relevant source:

- [BLE helper](../../gadget/handheld/scripts/adelaine_ble_cmd.py:137)
- [Graphical transport/fallback](../../gadget/handheld/pad/radio_deck.py:256)
- [Synchronous menu actions](../../gadget/handheld/pad/radio_deck.py:459)
- [SSH helper/retry](../../gadget/handheld/scripts/.adelaine_lib.sh:3)
- [Monitor and retrieval](../../gadget/handheld/scripts/adelaine.sh:7)

I added Whisplay, Grafo, camera start/stop and interval actions to `/scripts`
and the checkout's `radio_deck.py`, and appended Makefile targets while
preserving the live button assignments. The existing graphical implementation
still uses Pygame. Root-owned `/opt/gpi-pad/radio_deck.py` was not updated;
different entry points can therefore load different versions.

The first live BLE check failed with `br-connection-profile-unavailable`.
I copied the repository BLE helper over Gadget's older installed helper. The
next test failed because the command characteristic
`a1e10002-ade1-4000-8000-00000000ade1` was not found. This failure was known,
recorded, and not fixed before the later "all green" exchange.

Additional source defects found during this audit:

1. `radio_deck.adelaine_ctl()` retries any failed SSH action except disconnect
   over BLE. This includes `screen-toggle`. If SSH executed the toggle but its
   response was lost, BLE can toggle it back. A mocked test during this audit
   confirmed the same toggle is sent to both transports after an SSH timeout;
   no real device was contacted by that test.
2. `_ble_control()` returns stdout's last line before checking a nonzero exit
   code. Scan/connection chatter can therefore replace the actual error.
3. The BLE helper returns exit code 0 when a command was written but its final
   status could not be read. That is not confirmation the operation succeeded.
4. The graphical action runs synchronously in the input handler. Network waits
   block that handler; controls can appear hung while an operation times out.

The shell helper has a different policy: it selects BLE only when SSH host
resolution fails. Its new retry is limited to read-only transfers. My broad
statement that toggles were not replayed was not true of the graphical path.

For monitor error 255, I increased SSH connection timeout from 3 to 15 seconds,
added one read retry, discarded partial transfer bytes, and saved error details
to `~/.local/state/adelaine/last-ssh-error.log`. Both original and updated
monitor succeeded during my checks; the original reported failure was not
reproduced or given a proven root cause. The Makefile monitor is one status
check plus one image retrieval, not a continuous monitoring application.

## 3. Adelaine: camera ownership and local controls changed

Relevant source:

- [Continuous capture worker](../../fleet/adelaine/bin/adelaine-camera-worker:60)
- [Camera service](../../fleet/adelaine/systemd/adelaine-camera.service)
- [Old capture helper's lock handling](../../fleet/adelaine/bin/adelaine-capture:40)
- [Device controls](../../fleet/adelaine/bin/adelaine-device:48)
- [Display startup](../../fleet/adelaine/bin/adelaine-display-prepare:17)

I disabled the old minute-based capture timer and changed `adelaine-camera.service`
to run a persistent FFmpeg worker. `/etc/adelaine.conf` was set to
`capture_interval=1`, matching the requested 1 Hz output.

The implementation reads a 30 fps MJPEG camera stream continuously and selects
one output JPEG per second. It holds `/var/lib/adelaine/capture.lock` for its
entire lifetime and leaves `/dev/video0` open. This is not a camera that wakes
briefly once per second, and increasing the save interval does not release it.

That has a concrete compatibility consequence: the old `adelaine-capture`
command cannot acquire the lock while the worker runs. It logs "capture already
running" and exits 0 without taking another image. Another camera client may
also find the device busy. I did not validate the operator's camera-use path
against that changed ownership model. Fresh numbered JPEGs did pass short live
tests, but that does not establish what happened during the later failed test.

`camera-stop` disables the camera path unit as well as stopping the worker;
it remains stopped across reboot until explicitly started. Camera-start
re-enables it. This is a persistent setting, not merely a pause.

Screen-off sends SIGSTOP to **all processes in the display service**, including
its local shell, switches BCM22 high to disable the backlight, and sends panel
commands 0x28/0x10 (display off/sleep). Screen-on sends 0x11, waits 120 ms, sends
0x29, restores the backlight and resumes the service. There is no implemented
keyboard/button wake path. If networking is unavailable while the screen is
off, the paused local shell is not a usable recovery interface.

Display startup now depends on the specific debugfs command path
`/sys/kernel/debug/dri/spi0.0/command`. Startup waits for it and then fails if
wake cannot succeed. That adds a boot-time failure dependency. The final
combination was not cold-boot tested. The user did confirm complete darkness;
that is not a cold-boot or local recovery test.

I also re-paired Grafo at `D1:E0:4C:41:A2:6D` and updated
`/etc/adelaine/grafo.conf` from `C7:46:29:5F:A2:6D`. The previous bond was retained.
The kernel registered keyboard and mouse devices and Gadget's reconnect
command succeeded. Physical Ctrl+C/local-shell input remained unverified.

### Most recent destructive action: photo deletion

On the explicit request to clear Adelaine photos, I temporarily stopped the
camera path and worker, acquired the capture lock, deleted 4,037 numbered JPEGs
(56,738,131 bytes), cleared staging files and latest-image pointers, preserved
`next_id=4038`, and restarted capture. The recorded next fresh image was 4038.

No photo backup was made by that deletion operation. Capture was deliberately
resumed, so the directory immediately began filling again. This did not clear
copies already retrieved to Gadget, Krotoa or the workstation.

## Recorded backup locations

These locations were used during earlier deployment commands. They could not
be re-read in this audit; presence/completeness must be checked before rollback.

| Device | Recorded backup location |
| --- | --- |
| Adelaine | `/var/backups/adelaine-on-demand/` |
| Adelaine screen helper update | `/var/backups/adelaine-screen-sleep-20261214/` |
| Adelaine Grafo address | `/etc/adelaine/grafo.conf.pre-repair-20261214` |
| Gadget controls | `/scripts/.backups/device-controls-20261214/` |
| Gadget monitor | `/scripts/.backups/monitor-20261214/` |
| Krotoa listener | `/var/backups/adelaine-on-demand/usr/local/sbin/krotoa-photo-remote` |

These are file backups, not complete device snapshots or a guaranteed atomic
rollback. Earlier token/host-key configuration is not printed in this report.

## Accountability and next recovery criteria

The "all green" response was too broad. At that point I knew Gadget BLE was
failing, had not tested a full public retrieval, and had not tested the final
system from a cold boot. HTTP 200, an authenticated socket, and a short camera
counter test were insufficient evidence for the three devices' actual jobs.

The code establishes specific failure mechanisms, but it does not establish
the complete cause of the operator's three failures while devices remain
unreachable. Recovery must qualify the functions independently: Krotoa's AP
without a BLE prerequisite; Gadget's actual BLE service discovery and command
acknowledgement; Adelaine's camera through the operator's intended interface,
with usable local recovery. Then qualify the combined request path and reboot.

No remediation was silently deployed during this audit. This report preserves
the current evidence before further changes.
