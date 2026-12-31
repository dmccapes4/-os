"""Modal screens for Minnakht.

Each screen dismisses with either a dict describing the new peer, or None.
The dict uses the same schema as fleet.json:
    {name, user, ssh_user, ssh_host, radio_name, role, links, status}
"""
import asyncio
import json
import re
import subprocess
from pathlib import Path

from rich.text import Text
from textual import work
from textual.app import ComposeResult
from textual.containers import Grid, Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Input, Static


AMBER = '#ffb000'
DIM = '#8a5f00'
DARK = '#0a0700'
RED = '#ff5533'
GREEN = '#55ff88'
BLUE = '#5fa3ff'


# ---- shared helpers ---------------------------------------------------------


def _is_ipv4(s):
    parts = s.split('.')
    if len(parts) != 4:
        return False
    try:
        return all(0 <= int(p) <= 255 and str(int(p)) == p for p in parts)
    except ValueError:
        return False


def parse_ssh_config(path=None):
    """Return [(host, hostname, user), ...] from ~/.ssh/config and its Includes.

    Multi-alias lines like `Host hf heuristic-friction` expand to one tuple per
    alias. Wildcards (`Host *`) are skipped. `Include` lines are followed.
    """
    if path is None:
        path = Path.home() / '.ssh' / 'config'
    hosts = []
    seen_files = set()

    def _load(p):
        p = Path(p).expanduser()
        try:
            key = p.resolve()
        except OSError:
            return
        if key in seen_files or not p.is_file():
            return
        seen_files.add(key)
        current = []
        hostname, user = None, None
        for line in p.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            kw, _, val = line.partition(' ')
            kw = kw.lower()
            val = val.strip()
            if kw == 'include':
                for inc in Path(val).expanduser().parent.glob(Path(val).expanduser().name) \
                        if '*' in val else [Path(val).expanduser()]:
                    _load(inc)
                continue
            if kw == 'host':
                # Flush previous Host block.
                for a in current:
                    if '*' not in a and '?' not in a:
                        hosts.append((a, hostname, user))
                current = val.split()
                hostname, user = None, None
            elif kw == 'hostname':
                hostname = val
            elif kw == 'user':
                user = val
        for a in current:
            if '*' not in a and '?' not in a:
                hosts.append((a, hostname, user))

    _load(path)
    # Stable dedupe by alias.
    out, seen = [], set()
    for alias, hn, u in hosts:
        if alias in seen:
            continue
        seen.add(alias)
        out.append((alias, hn or '', u or ''))
    return out


# ---- Name/user prompt -------------------------------------------------------


class NamePromptScreen(ModalScreen[dict]):
    """Second step of pair/add: ask for a fleet alias and ssh user."""

    CSS = f'''
    NamePromptScreen {{ align: center middle; background: $boost; }}
    #dialog {{ width: 60; height: auto; padding: 1 2;
               background: {DARK}; color: {AMBER};
               border: heavy {AMBER}; border-title-color: {AMBER}; }}
    #title {{ text-style: bold; width: 100%; content-align: center middle; }}
    Input {{ background: {DARK}; color: {AMBER}; border: heavy {DIM}; }}
    Input:focus {{ border: heavy {AMBER}; }}
    #row {{ height: auto; align: right middle; }}
    Button {{ margin-left: 2; }}
    '''

    def __init__(self, suggest_name='', suggest_user='root',
                 radio_name='', ssh_host='', title='NAME NEW PEER'):
        super().__init__()
        self._sn, self._su = suggest_name, suggest_user
        self._radio, self._host, self._title = radio_name, ssh_host, title

    def compose(self) -> ComposeResult:
        with Vertical(id='dialog') as d:
            d.border_title = self._title
            yield Static(f'radio: {self._radio or "-"}   ssh: {self._host or "-"}')
            yield Input(value=self._sn, placeholder='fleet alias', id='alias')
            yield Input(value=self._su, placeholder='ssh user',   id='user')
            with Horizontal(id='row'):
                yield Button('cancel', variant='warning', id='cancel')
                yield Button('save',   variant='primary', id='save')

    def on_mount(self):
        self.query_one('#alias', Input).focus()

    def on_input_submitted(self):
        self._save()

    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == 'save':
            self._save()
        else:
            self.dismiss(None)

    def _save(self):
        alias = self.query_one('#alias', Input).value.strip()
        user = self.query_one('#user', Input).value.strip() or 'root'
        if not alias:
            self.query_one('#alias', Input).focus()
            return
        self.dismiss({'name': alias, 'user': user,
                      'radio_name': self._radio, 'ssh_host': self._host})


# ---- BLE pair --------------------------------------------------------------
# Uses two scanners:
#   - blessh scan      (narrow: finds blessh servers only; identity-proving path)
#   - bluetoothctl     (broad: every advertising BT device incl. phones, keyboards)
# Both populate the same table, tagged so you can tell them apart.


class BlePairScreen(ModalScreen[dict]):
    """Scan BLE, present a table of found peers, name the chosen one."""

    CSS = f'''
    BlePairScreen {{ align: center middle; background: $boost; }}
    #dialog {{ width: 100; height: 28; padding: 1 2;
               background: {DARK}; color: {AMBER};
               border: heavy {AMBER}; border-title-color: {AMBER}; }}
    #status {{ color: {DIM}; height: 1; }}
    DataTable {{ background: {DARK}; color: {AMBER}; }}
    DataTable > .datatable--header {{ background: {DARK}; color: {DIM}; }}
    DataTable > .datatable--cursor {{ background: #3a2700; color: {AMBER}; text-style: bold; }}
    #row {{ height: auto; align: right middle; }}
    Button {{ margin-left: 2; }}
    '''

    def compose(self) -> ComposeResult:
        with Vertical(id='dialog') as d:
            d.border_title = '+ BLE PEER (blessh + generic BT scan)'
            yield Static('scanning…', id='status')
            yield DataTable(cursor_type='row', id='found')
            with Horizontal(id='row'):
                yield Button('cancel',  variant='warning', id='cancel')
                yield Button('rescan',                     id='rescan')

    def on_mount(self):
        t = self.query_one(DataTable)
        t.add_columns('kind', 'name', 'id / mac', 'rssi')
        self._scan()

    @work(group='ble-pair', exclusive=True)
    async def _scan(self):
        status = self.query_one('#status', Static)
        table = self.query_one(DataTable)
        table.clear()
        status.update('scanning blessh…')
        rows = []

        # 1. blessh scan — identity-proving peers (if blessh is installed).
        try:
            proc = await asyncio.create_subprocess_exec(
                'blessh', 'scan', '--format', 'json', '--timeout', '8',
                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            out, err = await proc.communicate()
            if proc.returncode == 0:
                for line in out.splitlines():
                    if not line.strip():
                        continue
                    r = json.loads(line)
                    rows.append(('BLE', r.get('name') or '(no name)',
                                 r.get('id', ''), r.get('rssi'),
                                 r.get('name') or r.get('id', '')))
        except FileNotFoundError:
            status.update(Text('blessh missing — generic scan only', DIM))
            await asyncio.sleep(0.3)

        # 2. bluetoothctl scan — generic BT devices (phones, keyboards, …).
        status.update('scanning generic BT…')
        try:
            proc = await asyncio.create_subprocess_exec(
                'bluetoothctl', '--timeout', '8', 'scan', 'on',
                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            await proc.communicate()
            # Read what the controller cached.
            list_proc = await asyncio.create_subprocess_exec(
                'bluetoothctl', 'devices',
                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            out, _ = await list_proc.communicate()
            # `bluetoothctl devices` lines look like:
            #   Device AA:BB:CC:DD:EE:FF SomeName
            for line in out.decode(errors='replace').splitlines():
                m = re.match(r'^Device ([0-9A-F:]{17})\s*(.*)$', line.strip())
                if not m:
                    continue
                mac, name = m.group(1), (m.group(2) or '').strip() or '(no name)'
                # Skip if already in rows via blessh (dedupe by mac/id).
                if any(mac.lower() == (r[2] or '').lower() for r in rows):
                    continue
                rows.append(('BT', name, mac, None, name))
        except FileNotFoundError:
            pass

        for kind, name, mac, rssi, radio in sorted(rows,
                                                    key=lambda x: -(x[3] or -999)):
            colour = AMBER if kind == 'BLE' else BLUE
            table.add_row(
                Text(kind, style=f'bold {colour}'),
                name,
                mac,
                str(rssi) if rssi is not None else '',
                key=f'{kind}:{radio}',
            )
        status.update(f'{len(rows)} device(s) found — select one, or Rescan')

    def on_data_table_row_selected(self, event):
        # key format is 'KIND:radio_name'; strip the prefix.
        kind, _, radio = (event.row_key.value or '').partition(':')
        self.app.push_screen(
            NamePromptScreen(suggest_name=radio, suggest_user='root',
                             radio_name=radio, title=f'+ {kind}: {radio}'),
            self._got_name)

    def _got_name(self, result):
        if result is None:
            return
        self.dismiss({
            'name': result['name'],
            'user': result['user'],
            'ssh_user': result['user'],
            'radio_name': result['radio_name'],
            'ssh_host': '',
            'role': 'user-added BLE',
            'links': ['ble'],
            'status': 'online',
        })

    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == 'cancel':
            self.dismiss(None)
        elif event.button.id == 'rescan':
            self._scan()


# ---- NumPad widget ---------------------------------------------------------


class NumPad(Static):
    """On-screen number pad for IPv4 entry. Sends keys to the focused Input."""

    CSS = '''
    NumPad { height: 10; width: 44; }
    #pad-grid { grid-size: 4 3; grid-gutter: 1 1; }
    #pad-grid Button { width: 10; height: 3; text-style: bold; }
    '''

    def compose(self) -> ComposeResult:
        with Grid(id='pad-grid'):
            for ch in '789456123':
                yield Button(ch, id=f'np-{ch}')
            yield Button('.', id='np-dot')
            yield Button('0', id='np-0')
            yield Button('⌫', id='np-bs')

    def on_button_pressed(self, event: Button.Pressed):
        bid = event.button.id or ''
        if not bid.startswith('np-'):
            return
        inp = self.app.screen.query_one('#ip', Input)
        if bid == 'np-bs':
            inp.value = inp.value[:-1]
        elif bid == 'np-dot':
            inp.value += '.'
        else:
            inp.value += bid[-1]
        inp.cursor_position = len(inp.value)
        event.stop()


# ---- SSH add: dropdown + manual IPv4 entry ---------------------------------


class SshAddScreen(ModalScreen[dict]):
    """Pick a host from ~/.ssh/config OR enter a new IPv4 with the touch numpad."""

    CSS = f'''
    SshAddScreen {{ align: center middle; background: $boost; }}
    #dialog {{ width: 100; height: 32; padding: 1 2;
               background: {DARK}; color: {AMBER};
               border: heavy {AMBER}; border-title-color: {AMBER}; }}
    #split {{ height: 1fr; }}
    #picker, #manual {{ width: 1fr; border: heavy {DIM}; padding: 0 1;
                        border-title-color: {DIM}; }}
    #picker.has-rows, #manual {{ border-title-color: {AMBER}; }}
    DataTable {{ background: {DARK}; color: {AMBER}; height: 1fr; }}
    DataTable > .datatable--header {{ background: {DARK}; color: {DIM}; }}
    DataTable > .datatable--cursor {{ background: #3a2700; color: {AMBER}; text-style: bold; }}
    Input {{ background: {DARK}; color: {AMBER}; border: heavy {DIM}; }}
    Input:focus {{ border: heavy {AMBER}; }}
    #err {{ color: {RED}; height: 1; }}
    #row {{ height: auto; align: right middle; }}
    Button {{ margin-left: 2; }}
    Button#save {{ color: {GREEN}; border: heavy {GREEN}; }}
    Button#pick {{ color: {BLUE};  border: heavy {BLUE}; }}
    '''

    def compose(self) -> ComposeResult:
        with Vertical(id='dialog') as d:
            d.border_title = '+ SSH PEER'
            with Horizontal(id='split'):
                # LEFT: existing ssh_config hosts
                with Vertical(id='picker') as p:
                    p.border_title = 'from ~/.ssh/config'
                    yield DataTable(cursor_type='row', id='known')
                    with Horizontal(id='pick-row'):
                        yield Button('use selected', id='pick')
                # RIGHT: manual entry + numpad
                with Vertical(id='manual') as m:
                    m.border_title = 'new device (IPv4)'
                    yield Input(placeholder='IP address', id='ip')
                    yield Input(value='dylan', placeholder='ssh user', id='user')
                    yield Input(placeholder='fleet alias (defaults to IP)', id='alias')
                    yield NumPad()
            yield Static('', id='err')
            with Horizontal(id='row'):
                yield Button('cancel', variant='warning', id='cancel')
                yield Button('save',   variant='primary', id='save')

    def on_mount(self):
        # Populate the picker from ~/.ssh/config (tolerates absent file).
        table = self.query_one('#known', DataTable)
        table.add_columns('alias', 'hostname', 'user')
        try:
            entries = parse_ssh_config()
        except Exception:
            entries = []
        if entries:
            for alias, hn, user in entries:
                table.add_row(alias, hn or '-', user or '-', key=alias)
            self.query_one('#picker').add_class('has-rows')
        else:
            table.add_row('(no entries)', '', '', key='__none__')
        # Default focus on the IP input so the numpad is usable right away.
        self.query_one('#ip', Input).focus()

    def on_input_submitted(self):
        self._save()

    def on_button_pressed(self, event: Button.Pressed):
        bid = event.button.id
        if bid == 'save':
            self._save()
        elif bid == 'pick':
            self._pick_selected()
        elif bid == 'cancel':
            self.dismiss(None)
        # numpad buttons bubble past this (we don't match 'np-*' here).

    def on_data_table_row_selected(self, event):
        # Double-tap on a row is 'pick'.
        self._pick_selected(event.row_key.value)

    def _pick_selected(self, alias=None):
        table = self.query_one('#known', DataTable)
        if alias is None:
            try:
                alias = table.coordinate_to_cell_key(
                    (table.cursor_row, 0)).row_key.value
            except Exception:
                alias = None
        if not alias or alias == '__none__':
            self.query_one('#err', Static).update('select a host, or enter an IP')
            return
        # Find the entry back by alias.
        entries = {a: (hn, u) for a, hn, u in parse_ssh_config()}
        if alias not in entries:
            self.query_one('#err', Static).update(f'{alias}: lost it, try again')
            return
        hn, u = entries[alias]
        self.dismiss({
            'name': alias,
            'user': (u or 'dylan'),
            'ssh_user': (u or 'dylan'),
            'ssh_host': hn or alias,
            'radio_name': '',
            'role': 'from ssh_config',
            'links': ['wifi'],
            'status': 'online',
        })

    def _save(self):
        err = self.query_one('#err', Static)
        ip = self.query_one('#ip', Input).value.strip()
        if not _is_ipv4(ip):
            err.update('invalid IPv4 address (use the numpad)')
            self.query_one('#ip', Input).focus()
            return
        user = self.query_one('#user', Input).value.strip() or 'dylan'
        alias = self.query_one('#alias', Input).value.strip() or ip
        self.dismiss({
            'name': alias,
            'user': user,
            'ssh_user': user,
            'ssh_host': ip,
            'radio_name': '',
            'role': 'user-added SSH',
            'links': ['wifi'],
            'status': 'online',
        })
