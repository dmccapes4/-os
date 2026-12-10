#!/bin/bash
# Incrementally sync completed Matthew GGSD decodings from ggsd.fullmetalpacket.app
set -euo pipefail
python3 - <<'PY'
import sys
sys.path.insert(0, "/opt/gpi-reader")
from sync_client import ReaderStore
store = ReaderStore()
print(store.sync_live_ggsd())
PY
