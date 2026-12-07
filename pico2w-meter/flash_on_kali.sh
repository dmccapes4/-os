#!/usr/bin/env bash
set -euo pipefail

# Clean-room SWD flasher using unmodified official raspberrypi/openocd sdk-2.2.0.
KALI_HOST=${KALI_HOST:-kali@10.0.0.120}
SSH_OPTS=(-o BatchMode=yes -o ConnectTimeout=8 -o BindInterface=wlxe84e06724684)

ssh "${SSH_OPTS[@]}" "$KALI_HOST" '
  set -euo pipefail
  OOCD=/home/kali/clean-pico2w/openocd-install/bin/openocd
  SCRIPTS=/home/kali/clean-pico2w/openocd-install/share/openocd/scripts
  ELF=/home/kali/clean-pico2w/build/pico2w_meter.elf

  echo "=== Program & Verify Clean-Room pico2w_meter.elf + Wipe Legacy Wi-Fi Sector ==="
  sudo -n "$OOCD" -s "$SCRIPTS" \
    -c "adapter driver bcm2835gpio" \
    -c "bcm2835gpio peripheral_mem_dev /dev/mem" \
    -c "bcm2835gpio peripheral_base 0xFE000000" \
    -c "bcm2835gpio speed_coeffs 236181 60" \
    -c "adapter gpio swdio -chip 0 24" \
    -c "adapter gpio swclk -chip 0 25" \
    -c "transport select swd" \
    -c "adapter speed 100" \
    -c "set SWD_MULTIDROP 1" \
    -c "set FLASHSIZE 0x400000" \
    -c "set USE_CORE cm0" \
    -f target/rp2350.cfg \
    -c "init" \
    -c "rescue_reset" \
    -c "sleep 50" \
    -c "halt" \
    -c "flash erase_address 0x103ff000 0x1000" \
    -c "flash write_image erase $ELF" \
    -c "verify_image $ELF" \
    -c "reset run" \
    -c "shutdown"
'
