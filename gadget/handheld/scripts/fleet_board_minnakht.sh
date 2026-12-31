#!/bin/bash
# Board Minnakht over BLESSH. Falls back to USB CDC-NCM at 172.16.44.1.
set -u
if command -v blessh >/dev/null 2>&1; then
    exec blessh \
        -o HostKeyAlias=fleet-minnakht \
        -o StrictHostKeyChecking=ask \
        -o ObscureKeystrokeTiming=no \
        -t minnakht@minnakht-radio
fi
exec ssh -o StrictHostKeyChecking=ask minnakht@172.16.44.1
