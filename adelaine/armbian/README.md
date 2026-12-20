# Adelaine on Armbian

This profile uses a Pi Zero 2 W and a UVC USB webcam. It saves JPEGs to
`/var/lib/adelaine/images` once per minute during the day and takes one still per
ten-minute slot from 10 p.m. until 6 a.m. Pacific time. The schedule follows
`America/Los_Angeles`, including daylight saving time. FFmpeg closes the
webcam between night shots. The Pi stays powered and the webcam may still
draw USB power while idle. The first shot after a start can occur partway
through a slot.

The single data port hosts the
webcam through a micro-USB OTG adapter. For retrieval, unplug the webcam
adapter and connect the workstation to the port marked **USB** with a data
cable. Keep the Pi powered independently during the swap using a suitable
power and cable setup. Capture resumes after the webcam returns. A normal
USB hub cannot keep the port in host and gadget mode simultaneously.

## Install

1. Boot Armbian and finish its first-login setup. Copy the checkout to
   the Pi. With package repositories reachable, run
   `sudo adelaine/armbian/install.sh` from the repository root to install and start capture
   using the Pi's current USB host configuration.
2. After checking camera capture, copy the workstation SSH **public** key
   to the Pi and run
   `sudo adelaine/armbian/install.sh /path/to/workstation-key.pub`.
   Keep the printed SSH host key fingerprint.
3. Reboot and connect the USB data cable. Run the commands below on a Linux
   workstation. Compare the displayed host key fingerprint with the one
   from the installer before accepting it.

```sh
cd adelaine/armbian
./adelaine.sh --usb-up
./adelaine.sh --ssh
./adelaine.sh --retrieve
./adelaine.sh --sleep-radios --all
```

Once wired login works, `make -C /opt/adelaine radios-off-at-boot` can
enable Wi-Fi and Bluetooth blocking on subsequent boots. The workstation
needs OpenSSH, iproute2 and rsync. Set `ADELAINE_KEY` to use a specific
private key. The defaults are `~/.ssh/id_adelaine` if present and
`~/.ssh/id_ed25519` otherwise.
On workstations with NetworkManager, `--usb-up` saves a profile keyed to
Adelaine's USB MAC address for later reconnections. On other Linux hosts,
repeat `--usb-up` if the static IP is lost after unplugging.
`--retrieve [DIRECTORY]` incrementally copies completed JPEGs and preserves
the Pi's copies. The default destination is `~/adelaine-images`. At the
default schedule the Pi can produce about 1,008 JPEGs per day, so monitor
free space during extended deployments. The install adds a USB-only SSH
listener on port 2222. The distro SSH service retains its existing settings.

The schedule needs an accurate clock. After a long power loss with no
battery-backed RTC, check `date` via USB before capture. Sync with a trusted
time source when Wi-Fi is available or set the time from the local or USB
console.

## Device commands

Run `make help` from the Whisplay shell or the root SSH login directory to see
the available targets. From another directory, use `make -C /opt/adelaine help`.

- `make capture` takes one JPEG, prints its path, and resumes scheduled capture
  if it was active.
- `make interval INTERVAL=60` sets the daytime interval in seconds and enables
  the schedule. `make interval` defaults to one second (1 Hz). The older
  `make capture-interval` spelling defaults to 60 seconds.
- With `day_capture_mode=still`, the camera is released between minute-spaced
  shots. Short intervals use a continuous stream. Edit `/etc/adelaine.conf`
  and restart `adelaine-camera.service` to change the overnight schedule.
- `make wifi-scan`, `make wifi-connect [WIFI_PROFILE=NAME]`,
  `make wifi-start` and `make wifi-stop` use the installed network stack.
  Save a Wi-Fi profile before connecting. `WIFI_PROFILE` is a connection
  name with NetworkManager or an SSID with wpa_supplicant.
- `make ble-scan`, `make ble-connect [BLE_PEER=MAC]`, `make ble-start`
  and `make ble-stop` use BlueZ. With one paired device, connect selects it
  automatically.
- `make ble-advertise-interval BLE_INTERVAL_MS=1000` broadcasts Adelaine
  until interrupted on BlueZ versions that support advertisement interval
  properties. `make ble-stop` blocks the controller.
- `make ssh-status`, `make ssh-start` and `make ssh-stop` manage the USB
  listener once installed. Run `ssh-stop` from a local console to retain a
  way to start it.
- `make ssh-addresses` shows the current Wi-Fi and USB SSH addresses.

The worker defaults to 640×480, MJPEG input at 30 fps and JPEG output.
If discovery is ambiguous, set `video_device` to a stable
`/dev/v4l/by-id/…` path in the config. Use
`journalctl -u adelaine-camera.service -b` for camera errors.

## Grafo and BLE status

Adelaine uses `adelaine-grafo.timer` to reconnect the saved trusted keyboard
on boot and retry 20 seconds after each attempt. Save the address as
`GRAFO_MAC=...` in `/etc/adelaine/grafo.conf`. To set up the same services on
a system with an existing Grafo bond, install these files from the Adelaine
project directory on the Pi.

```sh
sudo install -m 755 bin/adelaine-bluetooth-ready bin/adelaine-grafo-connect bin/adelaine-ble-agent /usr/local/sbin/
sudo install -m 644 systemd/adelaine-bluetooth-ready.service systemd/adelaine-grafo.service \
    systemd/adelaine-grafo.timer armbian/adelaine-ble.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now adelaine-grafo.timer adelaine-ble.service
```

The BLE status service advertises once every 10 seconds. Grafo’s keyboard
connection runs separately. See the [Whisplay viewer](../whisplay/README.md)
for the photo display and local shell.

## Rainbow screen followed by blank HDMI

The display can go dark at the Linux KMS handoff even when the board
continues to boot. Use a dedicated supply on **PWR IN**, boot with the webcam
unplugged, and allow up to two minutes. To test the HDMI handoff, back up
`config.txt` on the FAT partition labeled `RPICFG` and temporarily comment
out the `dtoverlay=vc4-kms-v3d` line. If the display remains blank, removing
`quiet`, `splash` and any `loglevel=…` token from `cmdline.txt`, then adding
`loglevel=7`, can make the next failure visible. Keep the command line on
one line and preserve its root filesystem parameter. The serial console
is the next source of boot logs if HDMI remains dark.

See [Raspberry Pi KMS HDMI troubleshooting](https://pip.raspberrypi.com/categories/685-app-notes-guides-whitepapers/documents/RP-004341-WP/Troubleshooting-KMS-HDMI-output.pdf)
and [Armbian first boot and login](https://docs.armbian.com/getting-started/first-boot-and-login/).
