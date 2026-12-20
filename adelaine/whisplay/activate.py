#!/usr/bin/env python3
"""Back up and select the Whisplay SPI overlay. Does not reboot."""
import datetime
from pathlib import Path
import shutil
from make_panel import firmware

base = Path(__file__).resolve().parent
boot = Path('/boot/firmware')
config = boot / 'config.txt'
stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
backup = boot / f'config.txt.pre-whisplay-{stamp}'
assert (boot / 'overlays/mipi-dbi-spi.dtbo').is_file()
panel = Path('/lib/firmware/panel.bin')
if panel.exists() and panel.read_bytes() != firmware():
    raise SystemExit('Existing panel.bin differs; inspect before replacing it')
text = config.read_text()
lines = []
skip = False
for line in text.splitlines():
    if line == '# BEGIN ADELAINE OSOYOO SPI DISPLAY':
        skip = True
    elif line == '# END ADELAINE OSOYOO SPI DISPLAY':
        skip = False
    elif not skip:
        lines.append(line)
if skip:
    raise SystemExit('Unterminated OSOYOO config block; refusing to edit')
shutil.copy2(config, backup)
if '# BEGIN ADELAINE WHISPLAY' not in text:
    lines += ['', '# BEGIN ADELAINE WHISPLAY',
              (base / 'config.txt').read_text().strip(),
              '# END ADELAINE WHISPLAY']
panel.write_bytes(firmware())
config.write_text('\n'.join(lines) + '\n')
print(f'Whisplay staged; backup: {backup}')
