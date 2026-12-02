#!/bin/sh
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
python=${PYTHON:-"$src/../.venv/bin/python"}
if [ ! -x "$python" ]; then python=python3; fi
exec "$python" "$src/pi5/card.py" "$@"
