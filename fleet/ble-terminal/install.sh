#!/bin/sh
# The custom GATT transport is retired. Provision upstream blessh instead.
set -eu
echo 'Use fleet/blessh: make stage INVENTORY=... OUTPUT=..., then prepare/probe/activate on the enrolled targets.' >&2
exit 64
