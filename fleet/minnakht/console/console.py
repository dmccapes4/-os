"""Minnakht's fleet console. First screen, with SIMULATED devices only."""
import time

from textual.app import App
from textual.containers import Vertical
from textual.widgets import DataTable, RichLog, Static

AMBER, DIM, RED, DARK = '#ffb000', '#8a5f00', '#ff5533', '#0a0700'

# name, then (state, seconds since last heard) for BLE, LAN and trusted IP.
SIMULATED = [
    ('heuristic-friction', ('LINKED', 4), ('LINKED', 9), None),
    ('gadget', ('HEARD', 12), ('SILENT', 11000), None),
    ('adelaine', ('SILENT', 350000), ('SILENT', 350000), ('UNKNOWN', None)),
    ('lightbringer', ('UNKNOWN', None), ('SILENT', 90000), None),
    ('kangaroo-pouch', None, None, ('RELAY ONLY', None)),
]
COLOURS = {'LINKED': AMBER, 'HEARD': '#d08c00', 'SILENT': RED}


def age(seconds):
    for size, unit in ((86400, 'd'), (3600, 'h'), (60, 'm')):
        if seconds >= size:
            return f'{int(seconds // size)}{unit}'
    return f'{int(seconds)}s'


def cell(link, elapsed=0):
    if link is None:
        return f'[{DIM}]--[/]'
    state, seen = link
    text = state if seen is None else f'{state:<8}{age(seen + elapsed)}'
    return f'[{COLOURS.get(state, DIM)}]{text}[/]'


class Console(App):
    CSS = f'''
    Screen {{ background: {DARK}; color: {AMBER}; }}
    #head {{ height: 1; background: {AMBER}; color: {DARK}; text-style: bold; }}
    #warn {{ height: 1; color: {RED}; text-align: center; }}
    Vertical {{ border: heavy {DIM}; border-title-color: {AMBER}; background: {DARK}; }}
    #fleet {{ height: 1fr; }}
    #events {{ height: 9; }}
    DataTable, RichLog {{ background: {DARK}; color: {AMBER}; scrollbar-size: 0 0; }}
    DataTable > .datatable--header {{ background: {DARK}; color: {DIM}; }}
    DataTable > .datatable--cursor {{ background: #3a2700; color: {AMBER}; text-style: bold; }}
    #keys {{ height: 1; color: {DIM}; }}
    '''
    # The kiosk has nothing behind it, so there is no quit key.
    BINDINGS = [('enter', 'board', 'board')]
    ENABLE_COMMAND_PALETTE = False

    def compose(self):
        yield Static(id='head')
        yield Static('*** SIMULATED FLEET: NO RADIO IS BEING READ ***', id='warn')
        with Vertical(id='fleet') as box:
            box.border_title = 'VESSELS IN RANGE'
            yield DataTable(cursor_type='row')
        with Vertical(id='events') as box:
            box.border_title = 'LOG'
            yield RichLog(markup=True)
        yield Static(r'\[ENTER] board   \[M] archive   \[P] peripherals   \[W] web   \[L] log', id='keys')

    def on_mount(self):
        self.started = time.monotonic()
        table = self.query_one(DataTable)
        table.add_column('VESSEL', key='name', width=24)
        for key, label in (('ble', '1 BLE'), ('lan', '2 LOCAL NET'), ('ip', '3 TRUSTED IP')):
            table.add_column(label, key=key, width=20)
        for name, *links in SIMULATED:
            table.add_row(name, *map(cell, links), key=name)
        table.focus()
        self.note('MINNAKHT awake. Hull integrity not measured.')
        self.note('gadget: advertisement heard, identity not verified')
        self.note('heuristic-friction: host key verified over BLE')
        self.refresh_ages()
        self.set_interval(1, self.refresh_ages)

    def refresh_ages(self):
        elapsed = time.monotonic() - self.started
        table = self.query_one(DataTable)
        for name, *links in SIMULATED:
            for key, link in zip(('ble', 'lan', 'ip'), links):
                if link and link[1] is not None:
                    table.update_cell(name, key, cell(link, elapsed))
        self.query_one('#head', Static).update(
            f' MINNAKHT // DECK 07 // {time.strftime("%H:%M:%S")} // TARGET: LOCAL')

    def note(self, text):
        self.query_one(RichLog).write(f'[{DIM}]{time.strftime("%H:%M:%S")}[/]  {text}')

    def on_data_table_row_selected(self, event):
        self.note(f'{event.row_key.value}: boarding is not built yet')


if __name__ == '__main__':
    Console().run()
