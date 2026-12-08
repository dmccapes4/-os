"""Direct terminal keys: no text buffer or password/history recording."""
from dataclasses import dataclass
from osk_popup import GRID_LOWER, GRID_SHIFT
from touch_keys import Button

SYMBOLS = (
    tuple('1234567890'),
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
        if kind == 'ctrlkey':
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
    return [Button('Search', 'view:search', (8, 628, 170, 44)),
            Button('Terminal', 'view:terminal', (186, 628, 170, 44))]
