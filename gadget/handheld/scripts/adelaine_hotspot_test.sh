#!/bin/bash
# Thin wrapper so `make adelaine_hotspot_test` survives sync_makefile rewrites.
set -u
exec "$(dirname "$0")/adelaine.sh" hotspot-test
