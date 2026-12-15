#!/usr/bin/env python3
"""Adelaine radio picker — sub-binding list for Wi-Fi options on Gadget.

Open from Script Deck (Flag → Start) or System menu → Adelaine Radio.
Face buttons [A,B,X,Y] select options; L/R page. Terminal R stays scroll.
Keys work immediately — RSSI scan refreshes in the background.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import select
import socket
import subprocess
import sys
import threading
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
    EV_BTN_X,
    EV_BTN_Y,
    POPUP_H,
    POPUP_W,
    POPUP_X,
    POPUP_Y,
    UI_BOLD,
    UI_MONO,
    UI_SANS,
    pick_font,
)

POPUP_TITLE = "Adelaine Radio"

HOME_SSID = os.environ.get("ADELAINE_HOME_SSID", "Breakdown")
HOTSPOT_SSID = os.environ.get("ADELAINE_HOTSPOT_SSID", "Krotoa")
HOME_HOST = os.environ.get("ADELAINE_HOST", "10.0.0.241")

FACE_SLOTS = ("A", "B", "X", "Y")
FACE_EV = {
    "A": EV_BTN_A,
    "B": EV_BTN_B,
    "X": EV_BTN_X,
    "Y": EV_BTN_Y,
}
EV_TO_FACE = {v: k for k, v in FACE_EV.items()}

# pygame / xpad button indices commonly match GPi faceplate mapping
PYGAME_FACE = {0: "B", 1: "A", 2: "Y", 3: "X"}  # south,east,west,north on many xpad layouts
# GPi Case 2W faceplate labels: B=south 304, A=east 305, X=north 307, Y=west 308
# pygame joystick often: 0=A(xbox south) — remap using explicit GPi order below after probe.
GPI_PYGAME_FACE = {0: "B", 1: "A", 3: "X", 2: "Y"}  # matches osk/script_deck GPi notes

COL_BG = (10, 16, 28)
COL_PANEL = (18, 28, 44)
COL_HEADER = (22, 34, 52)
COL_BORDER = (70, 110, 160)
COL_SEL_BG = (36, 58, 88)
COL_GOLD = (240, 188, 84)
COL_GREEN = (74, 190, 126)
COL_TEAL = (68, 198, 190)
COL_TEXT = (238, 242, 249)
COL_MUTED = (146, 164, 194)
COL_DIM = (90, 108, 138)

_SCAN_TOKEN = re.compile(r"^(.+):(-?\d+)$")


@dataclass
class RadioOption:
    action: str  # home | hotspot | disconnect | rescan | noop
    title: str
    detail: str = ""
    enabled: bool = True


@dataclass
class RadioResult:
    exit_app: bool = False
    last_status: str = ""


@dataclass
class RadioState:
    options: list[RadioOption] = field(default_factory=list)
    page: int = 0
    status: str = "Press a face key"
    busy: bool = False  # True only while executing connect/disconnect
    scanning: bool = False
    close_requested: bool = False
    seen: dict[str, int] = field(default_factory=dict)
    _lock: threading.RLock = field(default_factory=threading.RLock)

    def page_count(self) -> int:
        with self._lock:
            if not self.options:
                return 1
            return max(1, (len(self.options) + len(FACE_SLOTS) - 1) // len(FACE_SLOTS))

    def page_options(self) -> list[tuple[str, RadioOption]]:
        with self._lock:
            start = self.page * len(FACE_SLOTS)
            chunk = list(self.options[start : start + len(FACE_SLOTS)])
        return list(zip(FACE_SLOTS, chunk, strict=False))

    def option_for_face(self, face: str) -> RadioOption | None:
        for key, opt in self.page_options():
            if key == face:
                return opt
        return None

    def snapshot_status(self) -> str:
        with self._lock:
            return self.status


def normalize_scan_ssid(raw: str) -> str:
    return raw.replace("_", " ").strip()


def parse_scan_payload(text: str) -> dict[str, int]:
    """Parse `ok scan SSID:rssi …` (underscores stand in for spaces)."""
    line = ""
    for raw in text.splitlines():
        s = raw.strip()
        if "ok scan" in s:
            line = s
            break
    if not line:
        line = text.strip()
    idx = line.find("ok scan")
    if idx >= 0:
        payload = line[idx + len("ok scan") :].strip()
    else:
        payload = line
    if not payload or payload == "none":
        return {}
    out: dict[str, int] = {}
    for tok in payload.split():
        m = _SCAN_TOKEN.match(tok)
        if not m:
            continue
        ssid = normalize_scan_ssid(m.group(1))
        if not ssid:
            continue
        try:
            out[ssid] = int(m.group(2))
        except ValueError:
            continue
    return out


def build_radio_options(seen: dict[str, int]) -> list[RadioOption]:
    def rssi_detail(ssid: str) -> str:
        if ssid in seen:
            return f"{seen[ssid]} dBm · in range · press key"
        return "not seen · press key to try"

    opts: list[RadioOption] = [
        RadioOption("home", f"Home · {HOME_SSID}", rssi_detail(HOME_SSID)),
        RadioOption("hotspot", f"Hotspot · {HOTSPOT_SSID}", rssi_detail(HOTSPOT_SSID)),
        RadioOption("disconnect", "Disconnect", "wlan0 down · BLE stays up"),
        RadioOption("rescan", "Rescan", "Refresh SSIDs / signal"),
        RadioOption("screen-toggle", "Whisplay on / off", "Pause drawing and toggle backlight"),
        RadioOption("grafo-connect", "Connect Grafo", "Wake the saved, paired keyboard first"),
        RadioOption("camera-start", "Start camera", "Capture at the saved interval"),
        RadioOption("camera-stop", "Stop camera", "Keep existing images; stay stopped after reboot"),
        RadioOption("camera-interval 1", "Every second · 1 Hz", "Default capture interval"),
        RadioOption("camera-interval 5", "Every 5 seconds", "0.2 Hz"),
        RadioOption("camera-interval 10", "Every 10 seconds", "0.1 Hz"),
        RadioOption("camera-interval 60", "Every minute", "One image per 60 seconds"),
    ]
    known = {HOME_SSID.casefold(), HOTSPOT_SSID.casefold()}
    extras = sorted(
        ((ssid, rssi) for ssid, rssi in seen.items() if ssid.casefold() not in known),
        key=lambda item: item[1],
    )
    for ssid, rssi in extras:
        opts.append(
            RadioOption(
                "noop",
                ssid,
                f"{rssi} dBm · no saved profile",
                enabled=False,
            )
        )
    return opts


def _candidate_hosts() -> list[str]:
    hosts: list[str] = []
    if HOME_HOST:
        hosts.append(HOME_HOST)
    hosts.extend(["10.0.0.241", "10.42.0.199", "adelaine.local", "adelaine"])
    out: list[str] = []
    for h in hosts:
        if h and h not in out:
            out.append(h)
    return out


def _ssh_control(host: str, cmd: str, timeout: float = 90) -> str:
    interval = re.fullmatch(r'camera-interval ([0-9]{1,4})', cmd)
    if not interval and cmd not in {"status", "net-status", "connect-home", "connect-hotspot",
                   "disconnect", "scan", "led-on", "led-off", "led-toggle",
                   "start", "ble-on", "ble-off", "device-status", "screen-toggle",
                   "screen-on", "screen-off", "grafo-connect", "camera-start", "camera-stop"}:
        raise ValueError("unknown Adelaine command")
    key = os.environ.get("ADELAINE_KEY", str(Path.home() / ".ssh/id_ed25519"))
    result = subprocess.run(
        ["ssh", "-4", "-F", "/dev/null", "-i", key,
         "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
         "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=3",
         f"root@{host}", "/usr/local/sbin/adelaine-ctl", *cmd.split()],
        capture_output=True, text=True, timeout=timeout, check=True,
    )
    return result.stdout.strip()


def _resolve_ssh_host() -> str | None:
    for host in _candidate_hosts():
        try:
            _ssh_control(host, "net-status", timeout=6)
            return host
        except (subprocess.SubprocessError, OSError):
            continue
    return None


def _ble_helper_path() -> Path | None:
    here = Path(__file__).resolve()
    candidates = [
        Path("/scripts/adelaine_ble_cmd.py"),
        here.parents[1] / "scripts" / "adelaine_ble_cmd.py",
    ]
    for p in candidates:
        if p.is_file():
            return p
    return None


def _ble_control(ble_cmd: str, timeout: float = 60.0) -> str:
    helper = _ble_helper_path()
    if helper is None:
        raise RuntimeError("ble helper missing")
    proc = subprocess.run(
        [sys.executable, str(helper), ble_cmd, "--timeout", str(timeout)],
        capture_output=True,
        text=True,
        timeout=timeout + 15,
        check=False,
    )
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    if proc.returncode:
        raise RuntimeError(err or out or f"BLE failed ({proc.returncode})")
    if out:
        return out.splitlines()[-1].strip()
    if err:
        raise RuntimeError(err.splitlines()[-1])
    raise RuntimeError(f"ble exit {proc.returncode}")


_VERB_MAP = {
    "home": ("connect-home", "home"),
    "hotspot": ("connect-hotspot", "hotspot"),
    "disconnect": ("disconnect", "disconnect"),
    "scan": ("scan", "scan"),
    "status": ("status", "status"),
}


def adelaine_ctl(verb: str) -> str:
    """SSH when reachable, else BLE — same policy as .adelaine_lib.sh."""
    ssh_cmd, ble_cmd = _VERB_MAP.get(verb, (verb, verb))
    host = _resolve_ssh_host()
    if host:
        # Once a mutation has been sent, its outcome may be unknown after a timeout.
        # Do not repeat it on a different transport (especially screen-toggle).
        return _ssh_control(host, ssh_cmd)

    return _ble_control(ble_cmd)


def _open_window() -> "pygame.Surface":
    if os.environ.get("DISPLAY") and os.environ.get("SDL_VIDEODRIVER") != "dummy":
        os.environ["SDL_VIDEODRIVER"] = "x11"
    os.environ["SDL_VIDEO_WINDOW_POS"] = f"{POPUP_X},{POPUP_Y}"
    os.environ["SDL_VIDEO_X11_WMCLASS"] = "gpi-osk"
    pygame.display.init()
    pygame.font.init()
    pygame.joystick.init()
    pygame.display.set_caption(POPUP_TITLE)
    screen = pygame.display.set_mode((POPUP_W, POPUP_H), pygame.NOFRAME)
    pygame.mouse.set_visible(False)
    for i in range(pygame.joystick.get_count()):
        pygame.joystick.Joystick(i).init()
    return screen


def _close_window() -> None:
    try:
        pygame.display.quit()
    except Exception:
        pass


def render_radio(screen: "pygame.Surface", state: RadioState) -> None:
    f_hdr = pick_font(UI_BOLD, 14)
    f_mono = pick_font(UI_MONO, 13)
    f_sm = pick_font(UI_SANS, 12)
    f_xs = pick_font(UI_SANS, 11)

    screen.fill(COL_BG)
    pygame.draw.rect(screen, COL_BORDER, (0, 0, POPUP_W, POPUP_H), width=2, border_radius=8)

    pygame.draw.rect(screen, COL_HEADER, (2, 2, POPUP_W - 4, 30), border_radius=6)
    screen.blit(f_hdr.render("Adelaine Radio / Devices", True, COL_GREEN), (10, 7))
    pages = state.page_count()
    with state._lock:
        scanning = state.scanning
    page_lbl = f_xs.render(
        f"page {state.page + 1}/{pages}" + (" · scan…" if scanning else ""),
        True,
        COL_GOLD,
    )
    screen.blit(page_lbl, (POPUP_W - page_lbl.get_width() - 10, 9))

    panel = pygame.Rect(8, 36, POPUP_W - 16, 214)
    pygame.draw.rect(screen, COL_PANEL, panel, border_radius=6)
    pygame.draw.rect(screen, COL_BORDER, panel, width=1, border_radius=6)
    screen.blit(
        f_xs.render("SUB-BINDINGS — press the face key · no typing", True, COL_TEAL),
        (panel.x + 8, panel.y + 6),
    )

    rows = state.page_options()
    ry = panel.y + 28
    for face, opt in rows:
        row = pygame.Rect(panel.x + 8, ry, panel.w - 16, 40)
        pygame.draw.rect(screen, COL_SEL_BG if opt.enabled else COL_BG, row, border_radius=5)
        pygame.draw.rect(
            screen,
            COL_GOLD if opt.enabled else COL_DIM,
            row,
            width=1,
            border_radius=5,
        )
        badge_col = COL_GOLD if opt.enabled else COL_DIM
        title_col = COL_TEXT if opt.enabled else COL_MUTED
        screen.blit(f_mono.render(f"[{face}]", True, badge_col), (row.x + 8, row.y + 10))
        screen.blit(f_mono.render(opt.title[:34], True, title_col), (row.x + 52, row.y + 4))
        screen.blit(f_xs.render(opt.detail[:48], True, COL_MUTED), (row.x + 52, row.y + 22))
        ry += 44

    for face in FACE_SLOTS[len(rows) :]:
        row = pygame.Rect(panel.x + 8, ry, panel.w - 16, 40)
        pygame.draw.rect(screen, COL_BG, row, border_radius=5)
        screen.blit(f_mono.render(f"[{face}]", True, COL_DIM), (row.x + 8, row.y + 10))
        screen.blit(f_xs.render("(empty)", True, COL_DIM), (row.x + 52, row.y + 12))
        ry += 44

    pygame.draw.rect(screen, COL_HEADER, (2, POPUP_H - 40, POPUP_W - 4, 38), border_radius=6)
    screen.blit(f_sm.render(state.snapshot_status()[:74], True, COL_GREEN), (10, POPUP_H - 37))
    screen.blit(
        f_xs.render("A/B/X/Y choose  ·  L/R pages  ·  Flag: close", True, COL_MUTED),
        (10, POPUP_H - 18),
    )


def _drain_evdev(dev: object) -> None:
    while select.select([dev.fd], [], [], 0)[0]:  # type: ignore[attr-defined]
        try:
            for _ in dev.read():  # type: ignore[attr-defined]
                pass
        except BlockingIOError:
            break


def _start_scan(state: RadioState, ctl) -> None:
    """Background scan — never blocks face-key selection."""
    with state._lock:
        if state.scanning:
            return
        state.scanning = True
        state.status = "Scanning… keys still work"

    def worker() -> None:
        try:
            raw = ctl("scan")
            seen = parse_scan_payload(raw)
            opts = build_radio_options(seen)
            with state._lock:
                state.seen = seen
                state.options = opts
                state.page = min(state.page, max(0, state.page_count() - 1))
                state.status = f"Scan ok — {len(seen)} SSID(s). Press A/B/X/Y."
        except Exception as exc:
            with state._lock:
                state.options = build_radio_options(state.seen)
                state.status = f"Scan failed: {exc}"[:74]
        finally:
            with state._lock:
                state.scanning = False

    threading.Thread(target=worker, name="adelaine-radio-scan", daemon=True).start()


def _run_action(state: RadioState, opt: RadioOption, ctl) -> bool:
    """Execute option. Return True if the deck should close."""
    if not opt.enabled or opt.action == "noop":
        with state._lock:
            state.status = opt.detail or "No saved profile for that SSID"
        return False
    if opt.action == "rescan":
        _start_scan(state, ctl)
        return False

    with state._lock:
        state.busy = True
        labels = {
            "home": f"Connecting {HOME_SSID}…",
            "hotspot": f"Connecting {HOTSPOT_SSID}…",
            "disconnect": "Disconnecting wlan0…",
        }
        state.status = labels.get(opt.action, "Working…")

    try:
        out = ctl(opt.action)
        with state._lock:
            state.status = (out or "ok")[:74]
        return bool(opt.action in ('home', 'hotspot', 'disconnect') and isinstance(out, str) and out.startswith("ok"))
    except Exception as exc:
        with state._lock:
            state.status = f"FAIL: {exc}"[:74]
        return False
    finally:
        with state._lock:
            state.busy = False


def _activate_face(state: RadioState, face: str, ctl, screen: "pygame.Surface") -> tuple[bool, bool]:
    """Handle a face-key press. Returns (should_close, dirty)."""
    with state._lock:
        if state.busy:
            return False, False
    opt = state.option_for_face(face)
    if opt is None:
        with state._lock:
            state.status = f"[{face}] empty on this page"
        return False, True

    with state._lock:
        state.status = f"[{face}] {opt.title}…"
    render_radio(screen, state)
    pygame.display.flip()

    if opt.action == "rescan" or not opt.enabled or opt.action == "noop":
        return _run_action(state, opt, ctl), True
    with state._lock:
        state.busy = True
    def worker():
        should_close = _run_action(state, opt, ctl)
        with state._lock:
            state.close_requested = should_close
    threading.Thread(target=worker, name="adelaine-radio-command", daemon=True).start()
    return False, True


def run_radio_deck_on_evdev(
    dev: object,
    ctl=None,
) -> RadioResult:
    """Open radio sub-binding popup until Flag closes or a connect succeeds."""
    import evdev

    if pygame is None:
        raise RuntimeError("pygame is required for radio_deck")

    assert isinstance(dev, evdev.InputDevice)
    if ctl is None:
        ctl = adelaine_ctl

    _drain_evdev(dev)
    state = RadioState(
        options=build_radio_options({}),
        status="[A] home  [B] hotspot  [X] disconnect  [Y] rescan",
    )
    res = RadioResult()
    screen = _open_window()
    dirty = True
    close_after: float | None = None
    flag_down_at: float | None = None

    render_radio(screen, state)
    pygame.display.flip()
    _start_scan(state, ctl)
    was_scanning = True
    last_status = state.snapshot_status()

    try:
        while True:
            with state._lock:
                current_status = state.status
                if state.close_requested and close_after is None:
                    close_after = time.monotonic() + 1.0
            if current_status != last_status:
                dirty = True
                last_status = current_status
            if dirty:
                render_radio(screen, state)
                pygame.display.flip()
                dirty = False

            now = time.monotonic()
            if close_after is not None and now >= close_after:
                res.last_status = state.snapshot_status()
                break
            if flag_down_at is not None and (now - flag_down_at) >= 0.85:
                res.exit_app = True
                break

            with state._lock:
                scanning = state.scanning
            if was_scanning and not scanning:
                dirty = True
            was_scanning = scanning

            timeout = 0.04 if (flag_down_at is not None or close_after is not None) else 0.12
            leave = False

            # pygame events (joystick + keyboard aliases)
            for pev in pygame.event.get():
                if close_after is not None:
                    break
                if pev.type == pygame.QUIT:
                    leave = True
                    break
                if pev.type == pygame.KEYDOWN:
                    key_face = {
                        pygame.K_a: "A",
                        pygame.K_b: "B",
                        pygame.K_x: "X",
                        pygame.K_y: "Y",
                        pygame.K_1: "A",
                        pygame.K_2: "B",
                        pygame.K_3: "X",
                        pygame.K_4: "Y",
                        pygame.K_ESCAPE: None,
                    }.get(pev.key, "")
                    if pev.key in (pygame.K_ESCAPE, pygame.K_q):
                        res.last_status = state.snapshot_status()
                        return res
                    if pev.key in (pygame.K_LEFT, pygame.K_COMMA):
                        with state._lock:
                            state.page = (state.page - 1) % max(1, state.page_count())
                            state.status = f"Page {state.page + 1}/{state.page_count()}"
                        dirty = True
                    elif pev.key in (pygame.K_RIGHT, pygame.K_PERIOD):
                        with state._lock:
                            state.page = (state.page + 1) % max(1, state.page_count())
                            state.status = f"Page {state.page + 1}/{state.page_count()}"
                        dirty = True
                    elif key_face:
                        should_close, dirty = _activate_face(state, key_face, ctl, screen)
                        if should_close:
                            res.last_status = state.snapshot_status()
                            close_after = time.monotonic() + 0.85
                            render_radio(screen, state)
                            pygame.display.flip()
                            dirty = False
                elif pev.type == pygame.JOYBUTTONDOWN:
                    face = GPI_PYGAME_FACE.get(pev.button)
                    if face:
                        should_close, dirty = _activate_face(state, face, ctl, screen)
                        if should_close:
                            res.last_status = state.snapshot_status()
                            close_after = time.monotonic() + 0.85
                            render_radio(screen, state)
                            pygame.display.flip()
                            dirty = False
                elif pev.type == pygame.JOYHATMOTION:
                    hx, _hy = pev.value
                    if hx != 0:
                        with state._lock:
                            state.page = (state.page + hx) % max(1, state.page_count())
                            state.status = f"Page {state.page + 1}/{state.page_count()}"
                        dirty = True

            if leave:
                break

            rlist, _, _ = select.select([dev.fd], [], [], timeout)
            if not rlist:
                continue

            for ev in dev.read():
                now = time.monotonic()
                if close_after is not None:
                    continue
                with state._lock:
                    if state.busy:
                        continue

                if ev.type == evdev.ecodes.EV_ABS:
                    if ev.code == ABS_HAT0X and ev.value != 0:
                        delta = -1 if ev.value < 0 else 1
                        with state._lock:
                            state.page = (state.page + delta) % max(1, state.page_count())
                            state.status = f"Page {state.page + 1}/{state.page_count()}"
                        dirty = True
                    continue

                if ev.type != evdev.ecodes.EV_KEY:
                    continue

                if ev.code == EV_BTN_FLAG:
                    if ev.value == 1:
                        flag_down_at = now
                    elif ev.value == 0 and flag_down_at is not None:
                        held = now - flag_down_at
                        flag_down_at = None
                        if held >= 0.85:
                            res.exit_app = True
                        leave = True
                        break
                    continue

                if ev.value != 1:
                    continue

                if ev.code == EV_BTN_L:
                    with state._lock:
                        state.page = (state.page - 1) % max(1, state.page_count())
                        state.status = f"Page {state.page + 1}/{state.page_count()}"
                    dirty = True
                    continue
                if ev.code == EV_BTN_R:
                    with state._lock:
                        state.page = (state.page + 1) % max(1, state.page_count())
                        state.status = f"Page {state.page + 1}/{state.page_count()}"
                    dirty = True
                    continue

                face = EV_TO_FACE.get(ev.code)
                if face is None:
                    continue
                should_close, dirty = _activate_face(state, face, ctl, screen)
                if should_close:
                    res.last_status = state.snapshot_status()
                    close_after = time.monotonic() + 0.85
                    render_radio(screen, state)
                    pygame.display.flip()
                    dirty = False
            if leave:
                break
    finally:
        _close_window()

    return res


def find_gpi_gamepad():
    try:
        import evdev
    except ImportError:
        return None
    for path in evdev.list_devices():
        try:
            dev = evdev.InputDevice(path)
        except OSError:
            continue
        name = (dev.name or "").lower()
        if "x-box" in name or "xbox" in name or (
            getattr(dev.info, "vendor", 0) == 0x045E and getattr(dev.info, "product", 0) == 0x028E
        ):
            return dev
    return None


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--selfcheck" in argv:
        idx = argv.index("--selfcheck")
        png = Path(argv[idx + 1]) if len(argv) > idx + 1 else Path("/tmp/radio_deck.png")
        return _run_selfcheck(png)

    if not os.environ.get("DISPLAY"):
        print("err radio_deck needs DISPLAY (use Terminal [R] on Gadget)", file=sys.stderr)
        return 2

    pad = find_gpi_gamepad()
    if pad is None:
        print("err no GPi gamepad found", file=sys.stderr)
        return 1

    # Exclusive grab so shell/xterm does not also eat face keys while we run.
    try:
        pad.grab()
    except OSError:
        pass
    try:
        res = run_radio_deck_on_evdev(pad)
    finally:
        try:
            pad.ungrab()
        except OSError:
            pass
    if res.last_status:
        print(res.last_status)
    return 0 if (not res.last_status or res.last_status.startswith("ok") or res.last_status.startswith("[")) else 1


def _run_selfcheck(out_png: Path) -> int:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    if pygame is None:
        print("pygame missing", file=sys.stderr)
        return 1
    state = RadioState(
        seen={HOME_SSID: -52, "GuestWifi": -70},
        options=[],
        status="Selfcheck",
    )
    state.options = build_radio_options(state.seen)
    screen = _open_window()
    render_radio(screen, state)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(screen, str(out_png))
    _close_window()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
