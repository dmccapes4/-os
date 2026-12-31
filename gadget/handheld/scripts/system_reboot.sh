#!/bin/bash
set -u
read -r -p 'Reboot the device now? [y/N] ' ans
case "${ans,,}" in
    y|yes) sudo systemctl reboot ;;
    *)     echo 'Cancelled.' ;;
esac
