#!/usr/bin/env python3
"""624x294 RetroFlag Script Deck Popup for Terminal Mode (/scripts/Makefile).

Summoned in Terminal mode by tapping the RetroFlag button (EV_BTN_FLAG, 316).
Lets the operator assign scripts from `/scripts` (all auto-chmod +x) to buttons
[A, B, X, Y, R, L] via `/scripts/Makefile` make targets.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import select
import sys
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
try:
    import pygame
except ImportError:  # pragma: no cover
    pygame = None  # type: ignore[assignment]

from osk_popup import (
    ABS_HAT0X,
    ABS_HAT0Y,
    EV_BTN_A,
    EV_BTN_B,
    EV_BTN_FLAG,
    EV_BTN_L,
    EV_BTN_R,
    EV_BTN_SELECT,
    EV_BTN_START,
    EV_BTN_X,
    EV_BTN_Y,
    POPUP_H,
    POPUP_TITLE,
    POPUP_W,
    POPUP_X,
    POPUP_Y,
    UI_BOLD,
    UI_MONO,
    UI_SANS,
    pick_font,
)
from script_makefile import (
    BUTTON_SLOTS,
    DEFAULT_SCRIPTS_DIR,
    set_button_binding,
    sync_makefile,
)

EV_BTN_THUMBL = 317
EV_BTN_THUMBR = 318

COL_BG = (8, 14, 11)
COL_PANEL = (14, 24, 19)
COL_HEADER = (16, 30, 23)
COL_BORDER = (46, 98, 68)
COL_SEL_BG = (28, 58, 42)
COL_GOLD = (240, 194, 84)
COL_GREEN = (88, 240, 138)
COL_TEAL = (82, 208, 196)
COL_TEXT = (232, 244, 236)
COL_MUTED = (132, 166, 146)


@dataclass
class DeckResult:
    open_keyboard: bool = False
    open_radio: bool = False  # Adelaine Radio key picker (explicit menu action)
    run_slot: str | None = None
    paste_clipboard: bool = False
    exit_app: bool = False


@dataclass
class DeckState:
    scripts_dir: Path = DEFAULT_SCRIPTS_DIR
    entries: list[tuple[str, str]] = field(default_factory=list)
    bindings: dict[str, str] = field(default_factory=dict)
    pane: int = 0          # 0 = button slots [A,B,X,Y,R,L], 1 = /scripts targets
    slot_idx: int = 1      # Default highlight on B (hello_gadget)
    target_idx: int = 0    # 0 = (unbound), 1..N = entries[idx - 1]
    status: str = "Pick a button [A,B,X,Y,R,L], press A/Right to bind a /scripts entry."

    def refresh(self) -> None:
        self.entries, self.bindings = sync_makefile(self.scripts_dir)

    def current_slot(self) -> str:
        return BUTTON_SLOTS[self.slot_idx % len(BUTTON_SLOTS)]

    def target_choices(self) -> list[tuple[str, str]]:
        """Return `(make_target, display_label)` choices starting with `(unbound)`."""
        rows: list[tuple[str, str]] = [("", "(unbound)")]
        for t, fname in self.entries:
            if t == "adelaine_radio":
                rows.append((t, "Adelaine Radio  ·  A/B/X/Y key picker"))
            else:
                rows.append((t, f"{t}  ({fname})"))
        return rows

    def focus_targets_for_current_slot(self) -> None:
        bound = self.bindings.get(self.current_slot(), "")
        choices = self.target_choices()
        self.target_idx = next((i for i, (t, _) in enumerate(choices) if t == bound), 0)
        self.pane = 1
        self.status = f"Choose /scripts target for [{self.current_slot()}] and press A or Start."

    def apply_selected_target(self) -> None:
        choices = self.target_choices()
        target, _ = choices[self.target_idx % len(choices)]
        slot = self.current_slot()
        self.entries, self.bindings = set_button_binding(slot, target, self.scripts_dir)
        self.pane = 0
        if target:
            self.status = f"Bound [{slot}] -> {target} in {self.scripts_dir}/Makefile"
        else:
            self.status = f"Cleared [{slot}] in {self.scripts_dir}/Makefile"

    def clear_current_slot(self) -> None:
        slot = self.current_slot()
        self.entries, self.bindings = set_button_binding(slot, "", self.scripts_dir)
        self.status = f"Unbound [{slot}] in {self.scripts_dir}/Makefile"

    def move_dpad(self, dx: int, dy: int) -> None:
        if dx < 0 and self.pane == 1:
            self.pane = 0
            self.status = "Select button slot [A,B,X,Y,R,L] or tap Flag to close."
        elif dx > 0 and self.pane == 0:
            self.focus_targets_for_current_slot()
        if dy != 0:
            if self.pane == 0:
                self.slot_idx = (self.slot_idx + dy) % len(BUTTON_SLOTS)
            else:
                choices = self.target_choices()
                self.target_idx = (self.target_idx + dy) % len(choices)


def render_deck(screen: "pygame.Surface", state: DeckState) -> None:
    f_hdr = pick_font(UI_BOLD, 14)
    f_mono = pick_font(UI_MONO, 13)
    f_sm = pick_font(UI_SANS, 12)
    f_xs = pick_font(UI_SANS, 11)

    screen.fill(COL_BG)
    pygame.draw.rect(screen, COL_BORDER, (0, 0, POPUP_W, POPUP_H), width=2, border_radius=8)

    # Top header
    pygame.draw.rect(screen, COL_HEADER, (2, 2, POPUP_W - 4, 30), border_radius=6)
    screen.blit(f_hdr.render("Script Deck  ·  Start = Adelaine Radio", True, COL_GREEN), (10, 7))
    kb_hint = f_xs.render("Select: Keyboard  ·  Flag: Close", True, COL_GOLD)
    screen.blit(kb_hint, (POPUP_W - kb_hint.get_width() - 10, 9))

    # Left Pane: [A, B, X, Y, R, L] slots
    left_rect = pygame.Rect(8, 36, 244, 214)
    pygame.draw.rect(screen, COL_PANEL, left_rect, border_radius=6)
    pygame.draw.rect(
        screen,
        COL_GOLD if state.pane == 0 else COL_BORDER,
        left_rect,
        width=2 if state.pane == 0 else 1,
        border_radius=6,
    )
    screen.blit(f_xs.render("BUTTON -> MAKE TARGET", True, COL_TEAL), (left_rect.x + 8, left_rect.y + 5))

    ry = left_rect.y + 23
    for idx, slot in enumerate(BUTTON_SLOTS):
        is_sel = idx == state.slot_idx
        row_r = pygame.Rect(left_rect.x + 6, ry, left_rect.w - 12, 29)
        if is_sel:
            pygame.draw.rect(screen, COL_SEL_BG, row_r, border_radius=4)
            pygame.draw.rect(
                screen,
                COL_GOLD if state.pane == 0 else COL_TEAL,
                row_r,
                width=1,
                border_radius=4,
            )
        bound = state.bindings.get(slot, "")
        badge_col = COL_GOLD if is_sel else COL_GREEN
        val_col = COL_TEXT if bound else COL_MUTED
        screen.blit(f_mono.render(f"[{slot}]", True, badge_col), (row_r.x + 6, row_r.y + 6))
        shown = bound[:19] if bound else "(unbound)"
        screen.blit(f_mono.render(shown, True, val_col), (row_r.x + 42, row_r.y + 6))
        ry += 31

    # Right Pane: /scripts executable targets
    right_rect = pygame.Rect(258, 36, POPUP_W - 266, 214)
    pygame.draw.rect(screen, COL_PANEL, right_rect, border_radius=6)
    pygame.draw.rect(
        screen,
        COL_GOLD if state.pane == 1 else COL_BORDER,
        right_rect,
        width=2 if state.pane == 1 else 1,
        border_radius=6,
    )
    hdr_r = f"/scripts (+x) FOR [{state.current_slot()}]  ({len(state.entries)} found)"
    screen.blit(f_xs.render(hdr_r, True, COL_TEAL), (right_rect.x + 8, right_rect.y + 5))

    choices = state.target_choices()
    vis = 6
    t_idx = state.target_idx % len(choices)
    start = max(0, min(t_idx - vis + 1, len(choices) - vis)) if len(choices) > vis else 0
    active_bound = state.bindings.get(state.current_slot(), "")

    ry = right_rect.y + 23
    for idx, (target, label) in enumerate(choices[start : start + vis], start=start):
        is_sel = state.pane == 1 and idx == t_idx
        is_bound = target == active_bound
        row_r = pygame.Rect(right_rect.x + 6, ry, right_rect.w - 12, 29)
        if is_sel:
            pygame.draw.rect(screen, COL_SEL_BG, row_r, border_radius=4)
            pygame.draw.rect(screen, COL_GOLD, row_r, width=1, border_radius=4)
        mark = "* " if is_bound else "  "
        col = COL_GOLD if is_sel else (COL_GREEN if is_bound else (COL_MUTED if not target else COL_TEXT))
        screen.blit(f_mono.render((mark + label)[:38], True, col), (row_r.x + 6, row_r.y + 6))
        ry += 31

    # Footer
    pygame.draw.rect(screen, COL_HEADER, (2, POPUP_H - 40, POPUP_W - 4, 38), border_radius=6)
    screen.blit(f_sm.render(state.status[:74], True, COL_GREEN), (10, POPUP_H - 37))
    legend = (
        "Start: Adelaine Radio · Y: Run bound · A: Bind · X: Unbind · Select: OSK · B: Close"
        if state.pane == 0
        else "Up/Down: Script · A/Start: Bind · Left/B: Back · Select: Keyboard"
    )
    screen.blit(f_xs.render(legend, True, COL_MUTED), (10, POPUP_H - 18))


def _open_deck_window() -> "pygame.Surface":
    if os.environ.get("DISPLAY") and os.environ.get("SDL_VIDEODRIVER") != "dummy":
        os.environ["SDL_VIDEODRIVER"] = "x11"
    os.environ["SDL_VIDEO_WINDOW_POS"] = f"{POPUP_X},{POPUP_Y}"
    os.environ["SDL_VIDEO_X11_WMCLASS"] = "gpi-osk"
    pygame.display.init()
    pygame.font.init()
    pygame.display.set_caption(POPUP_TITLE)
    screen = pygame.display.set_mode((POPUP_W, POPUP_H), pygame.NOFRAME)
    pygame.mouse.set_visible(False)
    return screen


def _close_deck_window() -> None:
    try:
        pygame.display.quit()
    except Exception:
        pass


def run_script_deck_on_evdev(
    dev: object,
    scripts_dir: Path = DEFAULT_SCRIPTS_DIR,
) -> DeckResult:
    """Open floating RetroFlag Script Deck over xterm until closed or keyboard requested."""
    import evdev

    assert isinstance(dev, evdev.InputDevice)
    while select.select([dev.fd], [], [], 0)[0]:
        try:
            for _ in dev.read():
                pass
        except BlockingIOError:
            break

    state = DeckState(scripts_dir=scripts_dir)
    state.refresh()
    res = DeckResult()

    screen = _open_deck_window()
    dirty = True
    hat_x = 0
    hat_y = 0
    hat_repeat_at = 0.0
    flag_down_at: float | None = None

    try:
        while True:
            if dirty:
                render_deck(screen, state)
                pygame.display.flip()
                dirty = False

            pygame.event.pump()
            now = time.monotonic()
            if flag_down_at is not None and (now - flag_down_at) >= 0.85:
                res.exit_app = True
                break

            if hat_y != 0 and now >= hat_repeat_at:
                state.move_dpad(0, hat_y)
                hat_repeat_at = now + 0.095
                dirty = True

            timeout = 0.04 if (hat_y != 0 or flag_down_at is not None) else 0.2
            rlist, _, _ = select.select([dev.fd], [], [], timeout)
            if not rlist:
                continue

            done = False
            for ev in dev.read():
                now = time.monotonic()
                if ev.type == evdev.ecodes.EV_ABS:
                    if ev.code == ABS_HAT0X:
                        nx = -1 if ev.value < 0 else (1 if ev.value > 0 else 0)
                        if nx != hat_x:
                            hat_x = nx
                            if nx != 0:
                                state.move_dpad(nx, 0)
                                dirty = True
                    elif ev.code == ABS_HAT0Y:
                        ny = -1 if ev.value < 0 else (1 if ev.value > 0 else 0)
                        if ny != hat_y:
                            hat_y = ny
                            if ny != 0:
                                state.move_dpad(0, ny)
                                hat_repeat_at = now + 0.24
                                dirty = True
                elif ev.type == evdev.ecodes.EV_KEY:
                    if ev.code == EV_BTN_FLAG:
                        if ev.value == 1:
                            flag_down_at = now
                        elif ev.value == 0 and flag_down_at is not None:
                            held = now - flag_down_at
                            flag_down_at = None
                            if held >= 0.85:
                                res.exit_app = True
                            done = True
                            break
                        continue

                    if ev.value != 1:
                        continue

                    if ev.code in (EV_BTN_SELECT, EV_BTN_THUMBL, EV_BTN_THUMBR):
                        res.open_keyboard = True
                        done = True
                        break

                    if state.pane == 0:
                        if ev.code == EV_BTN_B:
                            done = True
                            break
                        if ev.code == EV_BTN_A:
                            state.focus_targets_for_current_slot()
                            dirty = True
                        elif ev.code == EV_BTN_X:
                            state.clear_current_slot()
                            dirty = True
                        elif ev.code == EV_BTN_START:
                            # Explicit menu path for Adelaine Radio (R stays scroll in Terminal).
                            res.open_radio = True
                            done = True
                            break
                        elif ev.code == EV_BTN_Y:
                            slot = state.current_slot()
                            if state.bindings.get(slot):
                                res.run_slot = slot
                                done = True
                                break
                            state.status = f"[{slot}] is unbound — press A to choose a script."
                            dirty = True
                        elif ev.code == EV_BTN_L:
                            state.move_dpad(0, -1)
                            dirty = True
                        elif ev.code == EV_BTN_R:
                            state.move_dpad(0, 1)
                            dirty = True
                    else:
                        if ev.code == EV_BTN_B:
                            state.pane = 0
                            state.status = "Select button slot [A,B,X,Y,R,L] or tap Flag to close."
                            dirty = True
                        elif ev.code in (EV_BTN_A, EV_BTN_START):
                            state.apply_selected_target()
                            dirty = True
                        elif ev.code == EV_BTN_L:
                            state.move_dpad(0, -1)
                            dirty = True
                        elif ev.code == EV_BTN_R:
                            state.move_dpad(0, 1)
                            dirty = True
            if done:
                break
    finally:
        _close_deck_window()

    return res


def _run_selfcheck(out_png: Path, scripts_dir: Path) -> int:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    state = DeckState(scripts_dir=scripts_dir)
    state.refresh()
    screen = _open_deck_window()
    render_deck(screen, state)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(screen, str(out_png))
    _close_deck_window()
    return 0


if __name__ == "__main__":
    if "--selfcheck" in sys.argv:
        idx = sys.argv.index("--selfcheck")
        png = Path(sys.argv[idx + 1])
        sdir = Path(sys.argv[idx + 2]) if len(sys.argv) > idx + 2 else DEFAULT_SCRIPTS_DIR
        raise SystemExit(_run_selfcheck(png, sdir))
