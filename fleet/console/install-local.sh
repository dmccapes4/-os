#!/bin/bash
# Install the localhost console for the current desktop user. No sudo or packages.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
mkdir -p "$HOME/.config/systemd/user" "$HOME/.local/bin" "$HOME/.local/share/applications"
# Quote paths for systemd and the generated launcher independently.
python3 - "$repo" <<'PY'
from pathlib import Path
import json,shlex,sys
root=Path(sys.argv[1]);home=Path.home()
unit='''[Unit]
Description=Local fleet radio and utility console
[Service]
WorkingDirectory={working}
EnvironmentFile=-%h/.config/fleet-console.env
ExecStart=/usr/bin/python3 {script}
Restart=on-failure
RestartSec=5
[Install]
WantedBy=default.target
'''.format(working=str(root).replace('%','%%'),script=json.dumps(str(root/'fleet/console/server.py')))
(home/'.config/systemd/user/fleet-console.service').write_text(unit)
launcher=home/'.local/bin/fleet-console'
launcher.write_text('#!/bin/sh\nsystemctl --user start fleet-console.service\nexec xdg-open http://127.0.0.1:8769/\n')
launcher.chmod(0o755)
(home/'.local/share/applications/fleet-console.desktop').write_text('[Desktop Entry]\nType=Application\nName=Fleet Controls\nComment=Device radios and utilities\nExec='+json.dumps(str(launcher))+'\nIcon=network-wireless\nTerminal=false\nCategories=System;Network;\n')
PY
systemd-analyze --user verify "$HOME/.config/systemd/user/fleet-console.service"
systemctl --user daemon-reload
systemctl --user enable --now fleet-console.service
systemctl --user restart fleet-console.service
printf 'Open Fleet Controls from the application menu, or http://127.0.0.1:8769/\n'
