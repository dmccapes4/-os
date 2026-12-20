# Reef LTE setup

Target: Motorola fogona ZL8326FWKM, hostname kangaroo-pouch, Debian testing,
kernel 7.3.0-rc4-kangaroo-fogona+. Reef is a different device from Krotoa.

## Current verified state

Normal USB SSH works with ~/.ssh/kangaroo-reef at root@172.16.42.1.
The pinned host key is in the private workstation evidence directory.

- The modem runs and reports operating mode online.
- ModemManager recognizes the Qualcomm SoC modem.
- The SIM is present, USIM ready, with PIN1 disabled.
- Registration subsequently succeeded on Verizon LTE (home network); voice reports
  emergency-only=no and SMS storage is supported. Calls, SMS delivery and audio
  have not been tested with a recipient.
- The IMEI was read from the modem and given to the owner for activation; device
  identifiers and SIM details are not stored in this repository.
- Service stop/start and a subsequent full normal reboot passed. The corrected
  late-IPA startup returned to registered LTE without a modem crash.
- On 2026-12-19, NetworkManager's on-demand `reef-cellular` profile established
  a data bearer with APN `TRACFONE.VZWENTP`. DNS and HTTPS over the cellular
  route succeeded, including after disconnect/reconnect. Reconnection took
  around 75 seconds in one test; the command waits up to 90 seconds and shows
  errors. No SIM PIN/PUK attempt, carrier purchase or PDC selection was made.
- `make hotspot` and `make hotspot-off` control the AP and data connection from
  the regular console. See [console commands](../console/README.md) for the
  Wi-Fi setup, battery policy and remaining client qualification.

## Why startup order matters

At first, modem startup preceded IPA initialization. The modem repeatedly crashed
with `ipa_hwp_init.c:421 ... didnt rx any ind frm HWP`. Installing IPA firmware in
its default early-boot location was followed by a black, unreachable boot; cause
was not established by logs. The root filesystem also required safe journal
recovery, which completed successfully with a saved undo file. A subsequent
read-only filesystem check passed, and normal boot/SSH recovered.

The working sequence is now:

1. Boot normal Linux with no ipa_fws files in the default firmware root.
2. Wait for udev; start qrtr-ns, private-file rmtfs and TQFTP helpers.
3. Check Reef's hardware-record hash and publish its recorded RET radio variant.
4. Set the temporary firmware search path to /usr/lib/firmware/reef/ipa, bind IPA,
   then restore the previous firmware search path.
5. Start modem remoteproc using reef/modem.mdt, wait briefly, request online.
6. Start ModemManager after the radio service.

Automatic remoteproc recovery remains disabled so a failure does not create an
unbounded crash loop. Inspect errors before manually restarting a failed modem.

## Installed packages and files

Installed modemmanager, libqmi-utils, qrtr-tools, rmtfs, tqftpserv and required
Debian dependencies. Current dependency resolution upgraded 11 existing runtime
packages, including systemd/udev. This was not a general apt upgrade.

The initial package fetch failed because Reef's clock was wrong and its cached
indexes were stale. Clock corrected against workstation time cross-checked with
a live HTTPS Date header; normal signature verification was retained. Permanent
clock synchronization remains to be configured; the clock was corrected again
after the recovery boot.

- /usr/local/sbin/reef-radio and reef-lte-status
- /etc/reef/radio.conf: own hardware-record hash and recorded RET variant
- /etc/systemd/system/reef-radio.service: enabled for next boot
- reef-rmtfs.service and reef-tqftp.service: dependencies of reef-radio
- /var/lib/reef/modem-storage/modem_fs1, modem_fs2, modem_fsc: private runtime files
- modemst1, modemst2, fsc, fsg in that directory: initial raw private backups
- /var/lib/tqftpserv: own factory support files plus modem-generated working data
- /usr/lib/firmware/reef/: own modem.mdt, modem.b* and wlanmdsp.mbn
- /usr/lib/firmware/reef/ipa/: own IPA firmware, intentionally loaded late
- /root/lte/Makefile: low-level radio utilities; GNU Make is now installed

Default rmtfs.service/tqftpserv.service remain masked. Custom rmtfs is explicitly
started with `-o /var/lib/reef/modem-storage`; its open descriptors were checked
and point to regular private files, not factory block devices. ModemManager is
unmasked and running. Original calibration partitions were never opened for
writing by these setup commands. Stock modem_b/persist/fsg inspection mounts
used read-only options with journal replay disabled.

## Use

```sh
# Root console or SSH:
reef-lte-status
systemctl start reef-radio ModemManager
systemctl stop ModemManager reef-radio  # conserve power when LTE is unnecessary
qmicli -p -d qrtr://0 --dms-get-ids
qmicli -p -d qrtr://0 --uim-get-card-status
```

Errors remain visible. Do not repeatedly retry PINs or change carrier profiles
in response to registration denial. Activation/eligibility is a separate carrier
step from detecting a working SIM and modem.

## Access, diagnostics and recovery

Root authorized_keys was backed up before adding the dedicated operator key to
/var/backups/reef-lte-20261218/authorized_keys.before.

Host profile reef-usb-maintenance provides 172.16.42.2/24 on enx024b50000002 and
USB internet sharing for package installation. The phone's temporary USB default
route has metric 900; the LTE default route has metric 50 and takes precedence
when connected. USB's connected management subnet remains reachable either way.

```sh
journalctl -b -u reef-radio -u reef-rmtfs -u reef-tqftp -u ModemManager
dmesg | grep -E 'ipa |modem|fatal|crash'
```

If a future boot fails, enter Motorola fastboot and use the RAM rescue documented
in docs/handoffs/2026-12-18-reef-ram-rescue.md. Disable reef-radio startup from the
mounted Linux filesystem and retain IPA firmware in its late-load directory.
Do not flash modem, calibration or boot partitions as a recovery shortcut.

Private workstation evidence:
/home/dylanmccapes/dev/device-backups/reef-lte-20261218/
Includes runtime status, filesystem-repair log and userdata.e2undo. The filesystem
undo file is for that specific repair; never apply it after further filesystem
changes without assessing compatibility. It is not a complete filesystem backup.
