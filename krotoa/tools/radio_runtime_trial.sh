#!/bin/sh
# Run on Krotoa only. Temporary modem/WLAN trial, read-only calibration backing.
# Start with systemd-run so cleanup survives loss of the SSH session.
set -eu
test "$(id -u)" = 0
test "$(tr -d '\000' </sys/firmware/devicetree/base/serial-number)" = ZL8324ZNRK
duration=${1:-600}
case "$duration" in ''|*[!0-9]*) exit 2;; esac
test "$duration" -ge 30 && test "$duration" -le 900

modem=
for candidate in /sys/class/remoteproc/remoteproc*; do
    if test "$(cat "$candidate/name")" = modem; then
        test -z "$modem"
        modem=$candidate
    fi
done
test -n "$modem"
test "$(cat "$modem/state")" = offline
test "$(cat "$modem/firmware")" = modem.mdt
test -z "$(cat /sys/module/firmware_class/parameters/path)"
targets=/root/krotoa-rmtfs-targets
test "$(readlink "$targets/fsg")" = /dev/disk/by-partuuid/22f95e2a-ccc8-ebac-0dc1-a027179ac78c
test "$(readlink "$targets/fsc")" = /dev/disk/by-partuuid/3e7f0f50-db6b-ab54-3c80-336996f525a5
test "$(readlink "$targets/modemst1")" = /dev/disk/by-partuuid/964166a1-e257-0cff-88c1-64009dfd7ce2
test "$(readlink "$targets/modemst2")" = /dev/disk/by-partuuid/f472a213-3d44-0eca-7a76-d6116fc8f5a3
printf '%s\n' \
 'ebd5ae3bbec65563825899eab471c05544f6fa30e956ad898c81979f43f64fcf  /root/krotoa-radio-test/modem.mdt' \
 '3e11d066ecee2c6064b44a7765d4e58966575cbf143731c67a29f20e1b374da2  /root/krotoa-radio-test/wlanmdsp.mbn' \
 '86a8dc35440230692893824a2ddc03d203c5a0f945f3fd7960bff528ee408f24  /root/krotoa-tqftpserv-1.1.1' | sha256sum -c -

work=/run/krotoa-wifi-trial
mkdir -m 700 "$work"
sha256sum "$targets/"* >"$work/calibration-before.sha256"
cat "$modem/recovery" >"$work/previous-recovery"
rmtfs_pid=
tftp_pid=
cleanup() {
    trap - EXIT INT TERM
    set +e
    state=$(cat "$modem/state")
    if test "$state" != offline; then
        timeout 25 sh -c 'printf stop >"$1/state"' sh "$modem"
    fi
    test -z "$rmtfs_pid" || kill "$rmtfs_pid"
    test -z "$tftp_pid" || kill "$tftp_pid"
    wait
    cat "$work/previous-recovery" >"$modem/recovery"
    printf '\n' >/sys/module/firmware_class/parameters/path
    sha256sum -c "$work/calibration-before.sha256"
    printf 'Trial cleanup modem_state=%s\n' "$(cat "$modem/state")"
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
export LD_LIBRARY_PATH=/root/krotoa-radio-tools/usr/lib/aarch64-linux-gnu
printf '%s\n' /root/krotoa-radio-test >/sys/module/firmware_class/parameters/path
printf disabled >"$modem/recovery"
/root/krotoa-radio-tools/usr/bin/rmtfs -r -P -o "$targets" >"$work/rmtfs.log" 2>&1 &
rmtfs_pid=$!
/root/krotoa-tqftpserv-1.1.1 -d >"$work/tftp.log" 2>&1 &
tftp_pid=$!
sleep 2
kill -0 "$rmtfs_pid" "$tftp_pid"
printf start >"$modem/state"
printf 'Trial started modem=%s duration=%ss\n' "$modem" "$duration"
elapsed=0
while test "$elapsed" -lt "$duration"; do
    kill -0 "$rmtfs_pid" "$tftp_pid"
    test "$(cat "$modem/state")" = running
    sleep 5 &
    wait $!
    elapsed=$((elapsed + 5))
done
