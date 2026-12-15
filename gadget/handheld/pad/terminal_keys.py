"""Direct terminal keys: no text buffer or password/history recording."""
from dataclasses import dataclass
from osk_popup import GRID_LOWER, GRID_SHIFT
from touch_keys import Button

SYMBOLS = (
    tuple('12345678/?'),
    tuple('!@#$%^&*()'),
    tuple('`~-_=+[]{}'),
    tuple('\\|;:\'",.<>'),
)


@dataclass(frozen=True)
class Stroke:
    kind: str
    value: str
    shift: bool = False
    ctrl: bool = False
    alt: bool = False


@dataclass
class TerminalKeys:
    shifted: bool = False
    ctrl: bool = False
    alt: bool = False
    symbols: bool = False

    def press(self, action: str) -> Stroke | None:
        if action in ('shift', 'ctrl', 'alt', 'symbols'):
            field = 'shifted' if action == 'shift' else action
            setattr(self, field, not getattr(self, field))
            return None
        kind, value = action.split(':', 1)
        if kind == 'special' and value == 'Tab':
            # Tab must remain a literal Tab even after typing shifted symbols.
            result = Stroke('special', 'Tab')
        elif kind == 'ctrlkey':
            result = Stroke('char', value, ctrl=True)
        else:
            result = Stroke(kind, value, self.shifted if kind == 'special' else False,
                            self.ctrl, self.alt)
        self.ctrl = self.alt = False
        return result


def buttons(state: TerminalKeys) -> list[Button]:
    rows = (
        (8, [('Esc', 'special:Escape'), ('Tab', 'special:Tab'),
             ('Ctrl ●' if state.ctrl else 'Ctrl', 'ctrl'),
             ('Alt ●' if state.alt else 'Alt', 'alt'),
             ('ABC' if state.symbols else '#+=', 'symbols'), ('Ctrl+C', 'ctrlkey:c')]),
        (84, [('←', 'special:Left'), ('↑', 'special:Up'), ('↓', 'special:Down'),
              ('→', 'special:Right'), ('PgUp', 'special:Prior'), ('PgDn', 'special:Next')]),
        (164, [('Home', 'special:Home'), ('End', 'special:End'), ('Ins', 'special:Insert'),
               ('Del', 'special:Delete'), ('Ctrl+O', 'ctrlkey:o'), ('Ctrl+X', 'ctrlkey:x')]),
    )
    result = [Button(label, action, (8 + i*118, y, 112, 62 if y == 164 else 68))
              for y, row in rows for i, (label, action) in enumerate(row)]
    grid = SYMBOLS if state.symbols else GRID_SHIFT if state.shifted else GRID_LOWER
    for row, chars in enumerate(grid):
        for col, char in enumerate(chars):
            result.append(Button(char, 'char:' + char, (8+col*71, 236+row*76, 65, 68)))
    actions = [('Shift ●' if state.shifted else 'Shift', 'shift', 0, 1),
               ('Space', 'char: ', 2, 5), ('Bksp', 'special:BackSpace', 6, 7),
               ('Ctrl+L', 'ctrlkey:l', 8, 8), ('Enter', 'special:Return', 9, 9)]
    result += [Button(label, action, (8+first*71, 548, (last-first+1)*71-6, 70))
               for label, action, first, last in actions]
    return result


def view_buttons() -> list[Button]:
    return [Button('Search', 'view:search', (8, 628, 108, 44)),
            Button('Terminal', 'view:terminal', (124, 628, 132, 44)),
            Button('Apps', 'view:home', (264, 628, 92, 44))]


def utility_buttons() -> list[Button]:
    return [Button(label, 'utility:' + action, (8 + i*142, 680, 136, 68))
            for i, (label, action) in enumerate((('Scroll ↑', 'up'), ('Scroll ↓', 'down'),
                                                ('Copy', 'copy'), ('Paste', 'paste'),
                                                ('Password', 'password')))]


def utility_stroke(action: str, browser: bool = False) -> Stroke:
    if action in ('up', 'down'):
        return Stroke('special', 'Prior' if action == 'up' else 'Next', shift=not browser)
    if action == 'copy':
        return Stroke('char', 'c', shift=True, ctrl=True)
    if action == 'paste':
        return Stroke('char', 'v', shift=True, ctrl=True)
    if action == 'password':
        return Stroke('char', 'u', ctrl=True)
    raise ValueError(action)
