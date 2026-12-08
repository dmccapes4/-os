"""Touch layout over the same PopupState used by Gadget's gamepad keyboard."""
from dataclasses import dataclass
from osk_popup import ACTION_KEYS, GRID_LOWER, GRID_SHIFT, WHEEL_LOWER, WHEEL_SHIFT, PopupState

WIDTH, HEIGHT = 720, 680


@dataclass(frozen=True)
class Button:
    label: str
    action: str
    rect: tuple[int, int, int, int]

    def contains(self, x: float, y: float) -> bool:
        left, top, width, height = self.rect
        return left <= x < left + width and top <= y < top + height


def buttons(state: PopupState, browser: bool = False) -> list[Button]:
    top = [(str(i), f"result:{i}") for i in range(1, 5)] + [("Next", "next"), ("Prev", "previous")]
    if browser:
        top = [("Open", "enter"), ("Back", "back"), ("Find", "find"),
               ("Save", "bookmark"), ("Marks", "bookmarks"), ("Close", "close_browser")]
    second = [("Wheel" if state.mode == "grid" else "Keys", "mode"),
              ("Up", "up"), ("Down", "down"), ("PgUp", "page_up"),
              ("PgDn", "page_down"), ("Tab", "tab") if browser else ("Enter", "enter")]
    result = [Button(label, action, (8 + i * 118, y, 112, 68))
              for y, row in ((8, top), (84, second)) for i, (label, action) in enumerate(row)]
    if state.mode == "grid":
        grid = GRID_SHIFT if state.shifted else GRID_LOWER
        for row in range(4):
            for col in range(10):
                result.append(Button(grid[row][col], f"key:{row}:{col}",
                                     (8 + col * 71, 236 + row * 76, 65, 68)))
    else:
        ring = WHEEL_SHIFT if state.shifted else WHEEL_LOWER
        tokens = state.tokens()
        for offset in range(-2, 3):
            char = ring[(state.char_idx + offset) % len(ring)]
            badge, token = tokens[(state.token_idx + offset) % len(tokens)]
            result.append(Button("Space" if char == " " else char,
                                 f"wheel:0:{offset}", (8, 236 + (offset + 2) * 60, 190, 54)))
            result.append(Button(token, f"wheel:1:{offset}",
                                 (208, 236 + (offset + 2) * 60, 502, 54)))
    for i, (_action, label, first, last) in enumerate(ACTION_KEYS):
        result.append(Button(label, f"action:{i}", (8 + first * 71, 548, (last-first+1)*71-6, 70)))
    result.extend([Button("Cursor ←", "cursor_left", (8, 628, 174, 44)),
                   Button("Cursor →", "cursor_right", (190, 628, 174, 44))])
    return result


def tap(state: PopupState, x: float, y: float, browser: bool = False) -> str | None:
    hit = next((b for b in buttons(state, browser) if b.contains(x, y)), None)
    if hit is None:
        return None
    parts = hit.action.split(":")
    if parts[0] == "key":
        state.row, state.col = int(parts[1]), int(parts[2])
        state.activate_primary()
    elif parts[0] == "action":
        mode = state.mode
        state.mode = "grid"
        state.row, state.col = 4, ACTION_KEYS[int(parts[1])][2]
        state.activate_primary()
        state.mode = mode
        if state.submitted:
            state.submitted = False
            return "submit" if state.text.strip() else None
    elif parts[0] == "wheel":
        state.drum = int(parts[1])
        state.step_wheel(int(parts[2]))
        state.activate_primary()
    elif hit.action == "mode":
        state.toggle_mode()
    elif hit.action.startswith("cursor_"):
        state.move_cursor(-1 if hit.action.endswith("left") else 1)
    else:
        return hit.action
    return None
