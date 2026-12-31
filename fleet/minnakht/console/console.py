"""Minnakht's fleet console.

Contract: every touch tile fires `make <target> [K=V ...]` from the on-tablet
Makefile at /usr/lib/minnakht/Makefile. There is nothing special-cased in the
Python side beyond the two dialogs (+BLE / +SSH add-a-peer) and the BOARD
convenience (which also goes through make, as `make board-<host>`).

Panels:
  VESSELS   — every host from fleet.json; columns show BLE / NET / SSH health.
  LOG       — event trail.
  PTY       — replaces VESSELS while a make target is running (same slot).
  HOST row  — per-host action tiles. Dimmed until a vessel is selected.
  APPS row  — global tiles (+BLE, +SSH, WEB, PLAY, CODE, ARCH, PERF).
"""
import asyncio
import atexit
import faulthandler
import json
import os
import shutil
import signal
import sys
import traceback
from pathlib import Path
import subprocess
import time

# ---- exit forensics ---------------------------------------------------------
# The sway while-loop restarts the console on any exit. When a touch tile
# triggers an Expected™ clean exit, we want to know WHO called it; when an
# exception sneaks through, we want the full traceback. Everything goes to
# stderr, which sway.conf tees into ~/console.err alongside its session banner.

faulthandler.enable()
# SIGSEGV/FPE/BUS/ILL -> dump into stderr via faulthandler (already set in the
# sway loop via `python -X faulthandler`, but belt-and-suspenders).
try:
    faulthandler.register(signal.SIGUSR1, chain=True)
except (AttributeError, ValueError):
    pass


def _exit_dump():
    """Called by atexit — print why we exited and from where."""
    print(f'--- console exit --- pid={os.getpid()} time={time.strftime("%H:%M:%S")}',
          file=sys.stderr)
    # The last non-exit frame tells us who called app.exit() (or where we
    # returned from).
    for line in traceback.format_stack()[-6:-1]:
        sys.stderr.write(line)
    sys.stderr.flush()


atexit.register(_exit_dump)


def _excepthook(exc_type, exc, tb):
    print('--- console uncaught exception ---', file=sys.stderr)
    traceback.print_exception(exc_type, exc, tb, file=sys.stderr)
    sys.stderr.flush()


sys.excepthook = _excepthook

from rich.text import Text
from textual import work
from textual.app import App
from textual.containers import Horizontal, Vertical
from textual.widgets import DataTable, RichLog, Static

from terminal import PTYTerminal
from dialogs import BlePairScreen, SshAddScreen

# ---- constants ---------------------------------------------------------------

AMBER, DIM, RED, DARK, GREEN, BLUE = (
    '#ffb000', '#8a5f00', '#ff5533', '#0a0700', '#55ff88', '#5fa3ff')
COLOURS = {'LINKED': AMBER, 'HEARD': '#d08c00', 'SILENT': RED, 'NO RADIO': RED,
           'UP': AMBER, 'DOWN': RED, 'UNKNOWN': DIM}
STATE       = Path.home() / '.local/state/minnakht/ble.json'
LOCAL_FLEET = Path.home() / '.local/state/minnakht/fleet-local.json'
MAKE_ROOT   = Path('/usr/lib/minnakht')     # Makefile lives here on the tablet
SCAN_EVERY       = 60
SSH_CHECK_EVERY  = 30

# Tile rows.  Each tuple is (label, kind, target).
#   kind='host'    -> runs `make <target>-<selected-host>`; dimmed when nothing
#                     is selected.
#   kind='app'     -> runs `make <target>` (no host).
#   kind='add'     -> dispatches to action_<target>.
HOST_TILES = [
    ('STAT',  'host', 'status'),
    ('PROC',  'host', 'processes'),
    ('CONN',  'host', 'connections'),
    ('MNT',   'host', 'mounts'),
    ('PING',  'host', 'ping'),
    ('BOARD', 'host', 'board'),
]
APP_TILES = [
    ('+BLE', 'add',  'add_ble'),
    ('+SSH', 'add',  'add_ssh'),
    ('WEB',  'app',  'web'),
    ('PLAY', 'app',  'play'),
    ('CODE', 'app',  'code'),
    ('ARCH', 'app',  'arch'),
    ('PERF', 'app',  'perf'),
    ('DOOM', 'app',  'doom'),
]


# ---- fleet loader: accepts both {"hosts": {...}} and flat {"name": {...}} ----

def _load_fleet(path):
    raw = json.loads(path.read_text())
    hosts = raw['hosts'] if isinstance(raw, dict) and 'hosts' in raw else raw
    out = {}
    for name, cfg in hosts.items():
        if name.startswith('_'):
            continue
        out[name] = {
            'user': cfg.get('ssh_user') or cfg.get('user'),
            'radio_name': cfg.get('radio_name') or '',
            'ssh_host': cfg.get('ssh_host') or '',
            'role': cfg.get('role', ''),
            'status': cfg.get('status', 'unknown'),
        }
    return out


FLEET = _load_fleet(Path(__file__).parent / 'fleet.json')


def _load_local():
    """User-added peers persisted on the tablet."""
    try:
        data = json.loads(LOCAL_FLEET.read_text())
    except (FileNotFoundError, ValueError):
        return {}
    out = {}
    if isinstance(data, list):
        for p in data:
            if isinstance(p, dict) and p.get('name'):
                out[p['name']] = {
                    'user': p.get('ssh_user') or p.get('user'),
                    'radio_name': p.get('radio_name') or '',
                    'ssh_host': p.get('ssh_host') or '',
                    'role': p.get('role') or '',
                    'status': p.get('status', 'online'),
                }
    return out


# Merge user-added peers into FLEET so the table, probes and make board-<h>
# all see them without any special-casing.
for _n, _c in _load_local().items():
    FLEET.setdefault(_n, _c)


def age(seconds):
    for size, unit in ((86400, 'd'), (3600, 'h'), (60, 'm')):
        if seconds >= size:
            return f'{int(seconds // size)}{unit}'
    return f'{int(seconds)}s'


def load_state():
    try:
        return json.loads(STATE.read_text())
    except (FileNotFoundError, ValueError):
        return {}


# ---- the tile widget ---------------------------------------------------------

class MakeTile(Static):
    """Big touch target. Dispatches to the console's tap_tile method.

    `kind` drives visual style:
      'host' -> blue when a vessel is selected, dim when none
      'app'  -> amber (always available)
      'add'  -> green (dialog)
      'back' -> red (closes the active PTY panel)
    `target` is the make target name (host/app) or action name (add/back).

    Instance attributes are prefixed with `t_` to avoid shadowing Widget
    reactives (`label`, `disabled`, `display`, etc.).
    """

    def __init__(self, label, kind, target, **kw):
        super().__init__(Text(label, style='bold'), **kw)
        self.t_label, self.t_kind, self.t_target = label, kind, target
        self.t_enabled = kind != 'host'    # host tiles start dimmed
        self._apply_classes()

    def _apply_classes(self):
        cls = {f'kind-{self.t_kind}',
               'enabled' if self.t_enabled else 'disabled'}
        self.set_classes(cls)

    def _redraw(self):
        """Used after label/kind change (BACK swap)."""
        self.update(Text(self.t_label, style='bold'))
        self._apply_classes()

    def set_enabled(self, enabled):
        if enabled != self.t_enabled:
            self.t_enabled = enabled
            self._apply_classes()

    def on_click(self):
        self.app.tap_tile(self)


# ---- the app -----------------------------------------------------------------

class Console(App):
    CSS = f'''
    Screen {{ background: {DARK}; color: {AMBER}; }}
    #head {{ height: 1; background: {AMBER}; color: {DARK}; text-style: bold; }}
    Vertical {{ border: heavy {DIM}; border-title-color: {AMBER}; background: {DARK}; }}
    #top    {{ height: 1fr; }}
    #fleet  {{ width: 2fr; }}
    #events {{ width: 1fr; }}
    #row-host, #row-app {{ height: 6; background: {DARK}; }}
    #row-host  {{ border-top: tall {DIM}; }}
    .row-label {{ width: 7; height: 6; color: {DIM}; content-align: center middle; }}
    MakeTile {{ width: 12; height: 6; content-align: center middle;
                border: heavy {DIM}; color: {DIM}; text-style: bold; }}
    MakeTile.kind-host.enabled {{ color: {BLUE}; border: heavy {BLUE}; }}
    MakeTile.kind-host.disabled {{ color: {DIM}; border: heavy {DIM}; }}
    MakeTile.kind-app  {{ color: {AMBER}; border: heavy {AMBER}; }}
    MakeTile.kind-add  {{ color: {GREEN}; border: heavy {GREEN}; }}
    MakeTile.kind-back {{ color: {RED}; border: heavy {RED}; }}
    DataTable, RichLog {{ background: {DARK}; color: {AMBER}; scrollbar-size: 0 0; }}
    DataTable > .datatable--header {{ background: {DARK}; color: {DIM}; }}
    DataTable > .datatable--cursor {{ background: #3a2700; color: {AMBER}; text-style: bold; }}
    #keys {{ height: 1; color: {DIM}; }}
    '''
    # Keyboard is only present when anchor is paired. No quit key (kiosk).
    BINDINGS = [
        ('r', 'scan',    'scan'),
        ('b', 'add_ble', '+ble'),
        ('a', 'add_ssh', '+ssh'),
        ('x', 'back',    'back'),
    ]
    ENABLE_COMMAND_PALETTE = False

    def compose(self):
        yield Static(id='head')
        with Horizontal(id='top'):
            with Vertical(id='fleet') as box:
                box.border_title = 'VESSELS'
                yield DataTable(cursor_type='row')
            with Vertical(id='events') as box:
                box.border_title = 'LOG'
                yield RichLog(markup=False, wrap=True)
        with Horizontal(id='row-host'):
            yield Static(Text('HOST', style='bold'), classes='row-label', id='lbl-host')
            for label, kind, target in HOST_TILES:
                yield MakeTile(label, kind, target, id=f't-host-{target}')
        with Horizontal(id='row-app'):
            yield Static(Text('APPS', style='bold'), classes='row-label', id='lbl-app')
            for label, kind, target in APP_TILES:
                yield MakeTile(label, kind, target, id=f't-app-{target}')
        yield Static(Text('tap a vessel → the HOST row lights up.  tap a tile → `make <target>`.'),
                     id='keys')

    # Textual catches handler exceptions, shows its crash screen, then exits
    # cleanly (exit code 0 — which is why atexit traces told us nothing).
    # Tee the full traceback to stderr before the panel appears, so it lands
    # in ~/console.err where we can read it after the sway loop restarts us.
    def _handle_exception(self, error):
        print(f'\n--- Textual caught exception at {time.strftime("%H:%M:%S")} ---',
              file=sys.stderr)
        traceback.print_exception(type(error), error, error.__traceback__,
                                  file=sys.stderr)
        sys.stderr.flush()
        return super()._handle_exception(error)

    def on_mount(self):
        self.ble, self.heard = load_state(), {}
        self.radio_ok, self.scanning = True, False
        self.ssh_state = {}
        self.radio = asyncio.Lock()
        self._pty = None
        self._pty_done = None

        table = self.query_one(DataTable)
        for key, label, width in (('name', 'VESSEL', 20), ('role', 'ROLE', 24),
                                  ('ble', 'BLE', 12), ('net', 'NET', 16),
                                  ('ssh', 'SSH', 8)):
            table.add_column(label, key=key, width=width)
        for name, info in FLEET.items():
            self._insert_row(name, info)
        table.focus()

        self.note('MINNAKHT awake. Tap a vessel, then a HOST tile.')
        self.refresh_view()
        self.set_interval(1,                self.refresh_view)
        self.set_interval(SCAN_EVERY,       self.action_scan)
        self.set_interval(SSH_CHECK_EVERY,  self.check_all_ssh)
        self.action_scan()
        self.check_all_ssh()

    # ---- row helpers ---------------------------------------------------------

    def _insert_row(self, name, info):
        table = self.query_one(DataTable)
        table.add_row(
            name,
            Text(info.get('role', '')[:24], DIM),
            Text('NOT SET UP', DIM),
            Text(info.get('ssh_host', '') or 'no net', DIM),
            Text('—', DIM),
            key=name,
        )

    def peer(self, row):
        return FLEET.get(row) or {'user': None, 'radio_name': row[1:], 'ssh_host': ''}

    def link(self, row):
        peer = self.peer(row)
        if not peer.get('radio_name'):
            return 'NO RADIO', None
        known = self.ble.get(peer['radio_name'], {})
        seen, verified = known.get('seen'), known.get('verified')
        if not self.radio_ok:
            return 'NO RADIO', None
        if verified and time.time() - verified < 300:
            return 'LINKED', verified
        if peer['radio_name'] in self.heard:
            return 'HEARD', seen
        return ('SILENT', seen) if seen else ('UNKNOWN', None)

    def selected_host(self):
        table = self.query_one(DataTable)
        if table.cursor_row is None or table.row_count == 0:
            return None
        try:
            cell_key = table.coordinate_to_cell_key((table.cursor_row, 0))
            return cell_key.row_key.value
        except Exception:
            return None

    def refresh_view(self):
        table = self.query_one(DataTable)
        for row in table.rows:
            name = row.value
            state, when = self.link(name)
            text = state if when is None else f'{state:<8}{age(max(0, time.time() - when))}'
            table.update_cell(row, 'ble', Text(text, COLOURS.get(state, DIM)))
            ssh_state, _ = self.ssh_state.get(name, ('UNKNOWN', 0))
            table.update_cell(row, 'ssh', Text(ssh_state, COLOURS.get(ssh_state, DIM)))

        sel = self.selected_host()
        pty_active = self._pty is not None
        # Light up HOST tiles when something is selected and no PTY is up.
        for tile in self.query('#row-host MakeTile').results(MakeTile):
            if tile.t_kind == 'back':
                continue  # BACK tile stays red+enabled while PTY is active
            tile.set_enabled(bool(sel) and not pty_active)
        # Refresh labels
        self.query_one('#lbl-host', Static).update(
            Text('HOST\n' + (sel or '—'), style='bold'))
        self.query_one('#head', Static).update(
            f' MINNAKHT // {time.strftime("%H:%M:%S")}'
            + (f' // sel: {sel}' if sel else ' // sel: —')
            + (' // SCANNING' if self.scanning else '')
            + (' // RUNNING' if pty_active else ''))

    def note(self, text):
        self.query_one(RichLog).write(Text.assemble((time.strftime('%H:%M:%S  '), DIM), text))

    def save(self):
        STATE.parent.mkdir(parents=True, exist_ok=True)
        part = STATE.with_suffix('.part')
        part.write_text(json.dumps(self.ble))
        part.replace(STATE)

    # ---- tile dispatch -------------------------------------------------------

    def tap_tile(self, tile):
        if self._pty is not None and tile.t_kind != 'back':
            self.note(f'{tile.t_label}: close the running pane first (red BACK tile)')
            return
        if tile.t_kind == 'add':
            getattr(self, f'action_{tile.t_target}')()
            return
        if tile.t_kind == 'back':
            self.action_back()
            return
        if tile.t_kind == 'host':
            host = self.selected_host()
            if not host:
                self.note(f'{tile.t_label}: tap a vessel first')
                return
            if not tile.t_enabled:
                return
            self.run_make(f'{tile.t_target}-{host}',
                          label=f'{tile.t_target} {host}')
            return
        if tile.t_kind == 'app':
            self.run_make(tile.t_target, label=tile.t_target)
            return

    def on_data_table_row_selected(self, event):
        # Every row-select refreshes HOST tile enablement; event itself is only
        # fired on ENTER, but cursor changes trigger refresh_view's 1-sec loop.
        self.refresh_view()

    def on_data_table_row_highlighted(self, event):
        self.refresh_view()

    # ---- make runner (shared PTY panel) --------------------------------------

    def run_make(self, target, label=None):
        argv = ['make', '-s', '-C', str(MAKE_ROOT), target]
        self.note(f'$ make {target}')
        self._mount_pty(argv, title=f'RUN // {label or target}')

    def _mount_pty(self, argv, title='RUN'):
        """Replace the VESSELS panel content with a PTY that runs argv."""
        env = dict(os.environ, TERM='xterm-256color',
                   BLESSH_PROXY_ARGS='--scan-timeout 20')
        table = self.query_one(DataTable)
        panel = self.query_one('#fleet', Vertical)
        panel.border_title = title
        table.display = False
        term = PTYTerminal(argv, env=env, id='pty')
        self._pty, self._pty_done = term, asyncio.Event()
        self._pty_code = 0
        asyncio.create_task(panel.mount(term))
        # Promote BACK tile — repurpose one of the HOST tiles while a PTY is up.
        self._show_back_tile()

    def _show_back_tile(self):
        """Replace the leftmost HOST tile (STAT) label with BACK while a PTY runs."""
        tiles = list(self.query('#row-host MakeTile').results(MakeTile))
        if not tiles:
            return
        t = tiles[0]
        t._saved = (t.t_label, t.t_kind, t.t_target)
        t.t_label, t.t_kind, t.t_target = 'BACK', 'back', 'back'
        t.t_enabled = True
        t._redraw()

    def _restore_back_tile(self):
        tiles = list(self.query('#row-host MakeTile').results(MakeTile))
        if not tiles:
            return
        t = tiles[0]
        saved = getattr(t, '_saved', None)
        if saved:
            t.t_label, t.t_kind, t.t_target = saved
            t._saved = None
            t.t_enabled = False
            t._redraw()

    def action_back(self):
        if self._pty is None:
            self.note('back: nothing to close')
            return
        self._tear_down_pty()

    def _tear_down_pty(self):
        term = self._pty
        self._pty = None
        asyncio.create_task(self._remove_pty(term))
        self._restore_back_tile()
        table = self.query_one(DataTable)
        panel = self.query_one('#fleet', Vertical)
        panel.border_title = 'VESSELS'
        table.display = True
        table.focus()
        self.refresh_view()

    async def _remove_pty(self, term):
        try:
            await term.remove()
        except Exception:
            pass

    def on_ptyterminal_exited(self, message):
        self._pty_code = message.code
        self.note(f'(exit {message.code}) — tap red BACK to close')
        # Don't auto-close; let the user read output and tap BACK.

    # ---- SSH health ----------------------------------------------------------

    def check_all_ssh(self):
        for name, info in FLEET.items():
            if info.get('ssh_host'):
                self._probe_ssh(name, info['ssh_host'])

    @work(group='ssh-probe')
    async def _probe_ssh(self, name, host):
        try:
            _r, writer = await asyncio.wait_for(
                asyncio.open_connection(host, 22), timeout=3)
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
            self.ssh_state[name] = ('UP', time.time())
        except (OSError, asyncio.TimeoutError):
            self.ssh_state[name] = ('DOWN', time.time())

    # ---- BLE scan ------------------------------------------------------------

    def action_scan(self):
        if not self.radio.locked():
            self.scan()

    @work(group='scan')
    async def scan(self):
        async with self.radio:
            self.scanning = True
            try:
                try:
                    proc = await asyncio.create_subprocess_exec(
                        'blessh', 'scan', '--format', 'json', '--timeout', '10',
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                except FileNotFoundError:
                    if self.radio_ok:
                        self.note('blessh not installed — BLE scan disabled')
                    self.radio_ok = False
                    return
                out, err = await proc.communicate()
            finally:
                self.scanning = False
        if proc.returncode:
            if self.radio_ok:
                self.note('BLE scan failed: '
                          + (err.decode(errors='replace').strip().splitlines() or ['?'])[-1])
            self.radio_ok = False
            return
        self.radio_ok = True
        found = {r['name']: r for r in map(json.loads, out.splitlines()) if r.get('name')}
        names = {p['radio_name']: n for n, p in FLEET.items() if p.get('radio_name')}
        table = self.query_one(DataTable)
        for radio in found:
            row = names.get(radio, '?' + radio)
            if row not in table.rows:
                table.add_row(f'? {radio}', Text('(unknown)', DIM), '', '', '', key=row)
            if radio not in self.heard:
                self.note(f'{names.get(radio, radio)}: heard on BLE, identity not proven')
            self.ble.setdefault(radio, {})['seen'] = time.time()
        for radio in self.heard.keys() - found.keys():
            self.note(f'{names.get(radio, radio)}: no longer heard')
        self.heard = found
        self.save()
        self.refresh_view()

    # ---- add a peer (dialogs) ------------------------------------------------

    @work(group='dialog')
    async def action_add_ble(self):
        result = await self.push_screen_wait(BlePairScreen())
        if result:
            self._add_peer(result)

    @work(group='dialog')
    async def action_add_ssh(self):
        result = await self.push_screen_wait(SshAddScreen())
        if result:
            self._add_peer(result)

    def _add_peer(self, peer):
        name = peer['name']
        if name in FLEET:
            self.note(f'{name}: already in fleet; updating')
        FLEET[name] = {
            'user': peer['user'],
            'radio_name': peer.get('radio_name', '') or '',
            'ssh_host': peer.get('ssh_host', '') or '',
            'role': peer.get('role', 'user-added'),
            'status': peer.get('status', 'online'),
        }
        table = self.query_one(DataTable)
        if name not in table.rows:
            self._insert_row(name, FLEET[name])
        self._save_local(peer)
        if FLEET[name]['ssh_host']:
            self._probe_ssh(name, FLEET[name]['ssh_host'])
        self.note(f'{name}: added (' + (
            'BLE' if FLEET[name]['radio_name']
            else f'SSH {FLEET[name]["ssh_host"]}') + ')')

    def _save_local(self, peer):
        LOCAL_FLEET.parent.mkdir(parents=True, exist_ok=True)
        try:
            cur = json.loads(LOCAL_FLEET.read_text())
            if not isinstance(cur, list):
                cur = []
        except (FileNotFoundError, ValueError):
            cur = []
        cur = [p for p in cur if isinstance(p, dict) and p.get('name') != peer['name']]
        cur.append(peer)
        part = LOCAL_FLEET.with_suffix('.part')
        part.write_text(json.dumps(cur, indent=2))
        part.replace(LOCAL_FLEET)


if __name__ == '__main__':
    Console().run()
