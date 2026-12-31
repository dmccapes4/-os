#!/bin/bash
# Immediate power-off, confirmed.
set -u
read -r -p 'Shut down the device now? [y/N] ' ans
case "${ans,,}" in
    y|yes) sudo systemctl poweroff ;;
    *)     echo 'Cancelled.' ;;
esac
