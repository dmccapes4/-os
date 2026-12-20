#!/bin/bash
set -euo pipefail
exec "$(dirname "$0")/adelaine.sh" screen toggle
