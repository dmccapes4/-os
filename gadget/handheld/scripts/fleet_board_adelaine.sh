#!/bin/bash
# Board Adelaine over BLESSH. Falls back to Wi-Fi if blessh is not available.
set -u
if command -v blessh >/dev/null 2>&1; then
    exec blessh \
        -o HostKeyAlias=fleet-adelaine \
        -o StrictHostKeyChecking=ask \
        -o ObscureKeystrokeTiming=no \
        -t root@wifi-extender-a17
fi
exec ssh -o StrictHostKeyChecking=ask root@10.0.0.240
