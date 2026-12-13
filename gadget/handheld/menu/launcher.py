#!/usr/bin/env python3
"""English 640x480 Scroll-Wheel App Launcher for GPi Case 2W."""

from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

from system_ops import (
    BleDevice,
    MobileLink,
    activate_mobile_link,
    bt_controller_summary,
    collect_raw_stats_report,
    disconnect_ble,
    disconnect_mobile_link,
    list_ble_devices,
    list_mobile_links,
    pair_and_connect_ble,
    remove_ble,
    scan_ble_devices,
)
from wifi_nm import (
    CANONICAL,
    GRID,
    SavedWifi,
    WifiInputError,
    WifiKeyboard,
    active_ssid,
    apply_commands,
    best_visible,
    boot_list,
    list_saved,
    once_name,
    plan_add,
    plan_delete,
    plan_once,
    plan_reorder,
    scan_ssids,
    scrub,
    nmcli_password_command,
)

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame

SCREEN_W = 640
SCREEN_H = 480

# GPi Case 2W (045e:028e xpad) as wired on this unit: faceplate Y is js button 3
# and faceplate X is js button 2. The earlier power-off on Y confirmed this.
# gadget/README.md lists the opposite numbering, which does not match this unit.
BTN_B = 0
BTN_A = 1
BTN_X = 2
BTN_Y = 3
BTN_L = 4
BTN_R = 5
BTN_SELECT = 6
BTN_START = 7
BTN_HOME = 8

UI_SANS = (
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)
UI_BOLD = (
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)
GREEK_SERIF = (
    "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
)
UI_MONO = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
)
UI_MONO_BOLD = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
)

TERMINAL_CMD = ["/bin/bash", "/opt/gpi-pad/terminal_session.sh"]

COL_BG = (13, 18, 28)
COL_HEADER = (21, 29, 44)
COL_CARD = (25, 34, 52)
COL_CARD_SEL = (36, 52, 78)
COL_BORDER = (56, 76, 110)
COL_GOLD = (240, 188, 84)
COL_TEAL = (68, 198, 190)
COL_TEXT = (238, 242, 249)
COL_MUTED = (148, 165, 194)
COL_GREEN = (78, 192, 130)
COL_RED = (236, 92, 92)
COL_REPORT_BG = (8, 12, 18)


def pick_font(paths: tuple[str, ...], size: int) -> pygame.font.Font:
    for p in paths:
        if Path(p).is_file():
            return pygame.font.Font(p, size)
    return pygame.font.SysFont("sans", size)


def local_ipv4() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "offline"


def mem_summary_mb() -> str:
    try:
        info: dict[str, int] = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            parts = line.split()
            if len(parts) >= 2:
                info[parts[0].rstrip(":")] = int(parts[1])
        total = info.get("MemTotal", 0) // 1024
        avail = info.get("MemAvailable", 0) // 1024
        used = max(0, total - avail)
        return f"RAM {used}/{total} MB"
    except Exception:
        return ""


def load_apps(apps_dir: Path) -> list[dict[str, object]]:
    apps: list[dict[str, object]] = []
    for p in sorted(apps_dir.glob("*.json")):
        try:
            apps.append(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            continue
    return apps


# Hold Joystick instances at module scope: in pygame 2 / SDL2, a Joystick
# that gets garbage-collected calls SDL_JoystickClose() and drops all events.
_JOYSTICKS: dict[int, pygame.joystick.Joystick] = {}


def _sync_joysticks() -> None:
    if not pygame.joystick.get_init():
        return
    for i in range(pygame.joystick.get_count()):
        pad = pygame.joystick.Joystick(i)
        iid = pad.get_instance_id()
        if iid not in _JOYSTICKS:
            pad.init()
            _JOYSTICKS[iid] = pad


def _add_joystick(device_index: int) -> None:
    try:
        pad = pygame.joystick.Joystick(device_index)
        pad.init()
        _JOYSTICKS[pad.get_instance_id()] = pad
    except pygame.error:
        _sync_joysticks()


def _remove_joystick(instance_id: int) -> None:
    _JOYSTICKS.pop(instance_id, None)


def _primary_joystick() -> pygame.joystick.Joystick | None:
    if not _JOYSTICKS:
        _sync_joysticks()
    for pad in _JOYSTICKS.values():
        return pad
    return None


def init_display() -> pygame.Surface:
    pygame.display.init()
    pygame.font.init()
    pygame.joystick.init()
    _JOYSTICKS.clear()
    _sync_joysticks()
    pygame.mouse.set_visible(False)
    flags = pygame.FULLSCREEN if os.environ.get("DISPLAY") else 0
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H), flags)
    pygame.display.set_caption("Gadget Launcher (English)")
    return screen


def _note_failure(text: str) -> None:
    try:
        with open("/tmp/gpi-menu.log", "a", encoding="utf-8") as handle:
            handle.write(text[:500] + "\n")
    except OSError:
        pass


def _run_sync() -> str:
    script = "/opt/gpi-reader/sync.sh"
    if not Path(script).is_file():
        return "Sync script is not installed."
    if not Path("/etc/gpi-reader/sync.env").is_file():
        return "No sync URL is configured."
    try:
        result = subprocess.run(
            [script],
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        _note_failure(str(exc))
        return str(exc)[:76]
    if result.returncode == 0:
        return "Sync finished."
    detail = (result.stderr or result.stdout or "").strip().splitlines()
    return (detail[-1] if detail else f"Sync exited {result.returncode}")[:76]


def _run_external_x11(cmd: list[str]) -> pygame.Surface:
    """Suspend launcher display/gamepad cleanly, run a fullscreen X11 app, and resume."""
    _JOYSTICKS.clear()
    pygame.joystick.quit()
    pygame.display.quit()
    env = os.environ.copy()
    env["LANG"] = "en_US.UTF-8"
    subprocess.run([str(x) for x in cmd], env=env, check=False)
    time.sleep(0.15)
    _FONTS.clear()
    return init_display()


def _render_confirm_dialog(
    screen: pygame.Surface,
    title: str,
    body: str,
    accent: tuple[int, int, int],
    prompt: str,
) -> None:
    overlay = pygame.Surface((SCREEN_W, SCREEN_H))
    overlay.set_alpha(205)
    overlay.fill((6, 9, 15))
    screen.blit(overlay, (0, 0))

    box = pygame.Rect(76, 146, 488, 188)
    pygame.draw.rect(screen, COL_HEADER, box, border_radius=10)
    pygame.draw.rect(screen, accent, box, width=2, border_radius=10)

    f_lg = pick_font(UI_BOLD, 20)
    f_md = pick_font(UI_SANS, 15)
    f_sm = pick_font(UI_BOLD, 14)

    t_surf = f_lg.render(title, True, accent)
    screen.blit(t_surf, (box.x + (box.w - t_surf.get_width()) // 2, box.y + 24))

    b_surf = f_md.render(body[:58], True, COL_TEXT)
    screen.blit(b_surf, (box.x + (box.w - b_surf.get_width()) // 2, box.y + 78))

    pill = pygame.Rect(box.x + 28, box.y + 128, box.w - 56, 38)
    pygame.draw.rect(screen, COL_CARD_SEL, pill, border_radius=6)
    p_surf = f_sm.render(prompt, True, COL_GOLD)
    screen.blit(p_surf, (pill.x + (pill.w - p_surf.get_width()) // 2, pill.y + 10))


def run_reboot_confirm_modal(screen: pygame.Surface) -> bool:
    """Modal confirmation for START button system reboot. Returns True if reboot triggered."""
    snapshot = screen.copy()
    clock = pygame.time.Clock()
    dirty = True
    rebooting = False
    while True:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return False
            if ev.type == pygame.JOYDEVICEADDED:
                _add_joystick(ev.device_index)
                continue
            if ev.type == pygame.JOYDEVICEREMOVED:
                _remove_joystick(ev.instance_id)
                continue
            if ev.type == pygame.JOYBUTTONDOWN:
                if ev.button == BTN_A and not rebooting:
                    subprocess.Popen(["sudo", "-n", "systemctl", "reboot"])
                    rebooting = True
                    dirty = True
                elif ev.button in (BTN_B, BTN_START, BTN_HOME):
                    return rebooting
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_RETURN and not rebooting:
                    subprocess.Popen(["sudo", "-n", "systemctl", "reboot"])
                    rebooting = True
                    dirty = True
                elif ev.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE, pygame.K_b):
                    return rebooting

        if dirty:
            screen.blit(snapshot, (0, 0))
            if rebooting:
                _render_confirm_dialog(
                    screen,
                    "Rebooting Gadget...",
                    "System is restarting cleanly. Please wait.",
                    COL_TEAL,
                    "systemctl reboot dispatched",
                )
            else:
                _render_confirm_dialog(
                    screen,
                    "Confirm System Reboot",
                    "Restart Raspberry Pi OS and reload all services?",
                    COL_GOLD,
                    "A: Reboot Now   ·   B / Start: Cancel",
                )
            pygame.display.flip()
            dirty = False
        clock.tick(20)


def run_poweroff_confirm_modal(screen: pygame.Surface) -> bool:
    """Modal confirmation for safe shutdown."""
    snapshot = screen.copy()
    clock = pygame.time.Clock()
    dirty = True
    shutting_down = False
    while True:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return False
            if ev.type == pygame.JOYDEVICEADDED:
                _add_joystick(ev.device_index)
                continue
            if ev.type == pygame.JOYDEVICEREMOVED:
                _remove_joystick(ev.instance_id)
                continue
            if ev.type == pygame.JOYBUTTONDOWN:
                if ev.button == BTN_A and not shutting_down:
                    subprocess.Popen(["sudo", "-n", "systemctl", "poweroff"])
                    shutting_down = True
                    dirty = True
                elif ev.button in (BTN_B, BTN_X, BTN_HOME):
                    return shutting_down
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_RETURN and not shutting_down:
                    subprocess.Popen(["sudo", "-n", "systemctl", "poweroff"])
                    shutting_down = True
                    dirty = True
                elif ev.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE, pygame.K_b):
                    return shutting_down

        if dirty:
            screen.blit(snapshot, (0, 0))
            if shutting_down:
                _render_confirm_dialog(
                    screen,
                    "Shutting Down Safely...",
                    "Unmounting filesystems and cutting latch power.",
                    COL_RED,
                    "Safe to flip power switch once screen clears",
                )
            else:
                _render_confirm_dialog(
                    screen,
                    "Confirm Safe Power Off",
                    "Halt Raspberry Pi OS and power down the handheld?",
                    COL_RED,
                    "A: Power Off Now   ·   B: Cancel",
                )
            pygame.display.flip()
            dirty = False
        clock.tick(20)


def _render_raw_stats_report(
    screen: pygame.Surface,
    lines: list[tuple[str, str]],
    scroll: int,
    status_msg: str,
) -> None:
    f_hdr = pick_font(UI_MONO_BOLD, 15)
    f_mono = pick_font(UI_MONO, 12)
    f_mono_b = pick_font(UI_MONO_BOLD, 12)
    f_xs = pick_font(UI_SANS, 12)

    screen.fill(COL_REPORT_BG)
    pygame.draw.rect(screen, COL_HEADER, (0, 0, SCREEN_W, 36))
    pygame.draw.line(screen, COL_BORDER, (0, 36), (SCREEN_W, 36), 1)
    screen.blit(f_hdr.render("GADGET // RAW SYSTEM TELEMETRY REPORT", True, COL_GOLD), (12, 9))

    vis_rows = 19
    max_scroll = max(0, len(lines) - vis_rows)
    scroll = max(0, min(scroll, max_scroll))
    pos_txt = f"Lines {scroll + 1}-{min(len(lines), scroll + vis_rows)}/{len(lines)}"
    pos_surf = f_xs.render(pos_txt, True, COL_TEAL)
    screen.blit(pos_surf, (SCREEN_W - pos_surf.get_width() - 12, 11))

    sev_colors = {
        "hdr": COL_GOLD,
        "ok": COL_GREEN,
        "warn": COL_GOLD,
        "crit": COL_RED,
        "dim": COL_MUTED,
    }

    y = 44
    for sev, text in lines[scroll : scroll + vis_rows]:
        font = f_mono_b if sev in ("hdr", "crit") else f_mono
        col = sev_colors.get(sev, COL_TEXT)
        if sev == "ok" and ":" in text:
            key, val = text.split(":", 1)
            k_surf = f_mono.render(key + ":", True, COL_TEXT)
            v_surf = f_mono.render(val[:62], True, COL_GREEN)
            screen.blit(k_surf, (12, y))
            screen.blit(v_surf, (12 + k_surf.get_width(), y))
        else:
            screen.blit(font.render(text[:76], True, col), (12, y))
        y += 20

    if len(lines) > vis_rows:
        track_h = SCREEN_H - 92
        thumb_h = max(22, int(track_h * vis_rows / len(lines)))
        thumb_y = 42 + int((track_h - thumb_h) * (scroll / max_scroll))
        pygame.draw.rect(screen, COL_CARD, (SCREEN_W - 7, 42, 4, track_h), border_radius=2)
        pygame.draw.rect(screen, COL_TEAL, (SCREEN_W - 7, thumb_y, 4, thumb_h), border_radius=2)

    pygame.draw.rect(screen, COL_HEADER, (0, SCREEN_H - 44, SCREEN_W, 44))
    pygame.draw.line(screen, COL_BORDER, (0, SCREEN_H - 44), (SCREEN_W, SCREEN_H - 44), 1)
    screen.blit(f_xs.render(status_msg[:78], True, COL_TEAL), (12, SCREEN_H - 39))
    screen.blit(
        f_xs.render("Up/Down: Scroll · L/R: Page · Y/A: Refresh · Start: Reboot · B/Flag: Close", True, COL_MUTED),
        (12, SCREEN_H - 20),
    )


def run_raw_stats_report_modal(screen: pygame.Surface) -> None:
    """Full raw system telemetry report summoned by the RetroFlag button."""
    _render_raw_stats_report(screen, [("ok", "Collecting hardware, RF, storage & kernel telemetry...")], 0, "Sampling...")
    pygame.display.flip()
    lines = collect_raw_stats_report()
    scroll = 0
    vis_rows = 19
    msg = f"Live snapshot captured ({ time.strftime('%H:%M:%S') }). Press Y or A to refresh."
    clock = pygame.time.Clock()
    dirty = True
    hat_prev = (0, 0)
    hat_repeat_ms = 0

    while True:
        now_ms = pygame.time.get_ticks()
        hx, dy = _hat_delta()
        if dy != 0:
            max_sc = max(0, len(lines) - vis_rows)
            if (hx, dy) != hat_prev:
                scroll = max(0, min(max_sc, scroll + dy))
                hat_repeat_ms = now_ms + 240
                dirty = True
            elif now_ms >= hat_repeat_ms:
                scroll = max(0, min(max_sc, scroll + dy))
                hat_repeat_ms = now_ms + 75
                dirty = True
        hat_prev = (hx, dy)

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return
            if ev.type == pygame.JOYDEVICEADDED:
                _add_joystick(ev.device_index)
                continue
            if ev.type == pygame.JOYDEVICEREMOVED:
                _remove_joystick(ev.instance_id)
                continue
            if ev.type == pygame.JOYBUTTONDOWN:
                max_sc = max(0, len(lines) - vis_rows)
                if ev.button in (BTN_B, BTN_HOME):
                    return
                if ev.button in (BTN_Y, BTN_A):
                    _render_raw_stats_report(screen, lines, scroll, "Refreshing live telemetry...")
                    pygame.display.flip()
                    lines = collect_raw_stats_report()
                    scroll = min(scroll, max(0, len(lines) - vis_rows))
                    msg = f"Refreshed at {time.strftime('%H:%M:%S')}."
                    dirty = True
                elif ev.button == BTN_L:
                    scroll = max(0, scroll - vis_rows)
                    dirty = True
                elif ev.button == BTN_R:
                    scroll = min(max_sc, scroll + vis_rows)
                    dirty = True
                elif ev.button == BTN_START:
                    run_reboot_confirm_modal(screen)
                    dirty = True
            elif ev.type == pygame.KEYDOWN:
                max_sc = max(0, len(lines) - vis_rows)
                if ev.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE, pygame.K_q):
                    return
                if ev.key == pygame.K_UP:
                    scroll = max(0, scroll - 1)
                elif ev.key == pygame.K_DOWN:
                    scroll = min(max_sc, scroll + 1)
                elif ev.key == pygame.K_PAGEUP:
                    scroll = max(0, scroll - vis_rows)
                elif ev.key == pygame.K_PAGEDOWN:
                    scroll = min(max_sc, scroll + vis_rows)
                elif ev.key in (pygame.K_r, pygame.K_RETURN):
                    lines = collect_raw_stats_report()
                    msg = f"Refreshed at {time.strftime('%H:%M:%S')}."
                else:
                    continue
                dirty = True

        if dirty:
            _render_raw_stats_report(screen, lines, scroll, msg)
            pygame.display.flip()
            dirty = False
        clock.tick(24)


def _render_ble_modal(
    screen: pygame.Surface,
    ctrl_desc: str,
    devices: list[BleDevice],
    index: int,
    msg: str,
    confirm_remove: bool = False,
) -> None:
    f_lg = pick_font(UI_BOLD, 18)
    f_b = pick_font(UI_BOLD, 15)
    f_sm = pick_font(UI_SANS, 13)
    f_mono = pick_font(UI_MONO, 12)

    screen.fill(COL_BG)
    pygame.draw.rect(screen, COL_HEADER, (0, 0, SCREEN_W, 38))
    screen.blit(f_lg.render("BLE & Bluetooth Peripherals", True, COL_GOLD), (14, 8))
    c_surf = f_sm.render(ctrl_desc[:40], True, COL_TEAL)
    screen.blit(c_surf, (SCREEN_W - c_surf.get_width() - 14, 11))

    y = 48
    if not devices:
        pygame.draw.rect(screen, COL_CARD, (16, y, 608, 54), border_radius=6)
        screen.blit(f_b.render("No BLE or Bluetooth peripherals cached yet.", True, COL_TEXT), (28, y + 8))
        screen.blit(f_sm.render("Press Y to scan nearby BLE & Classic peripherals (5 seconds).", True, COL_MUTED), (28, y + 30))
    else:
        vis = 8
        start = max(0, min(index - vis + 1, len(devices) - vis)) if len(devices) > vis else 0
        for row_idx, dev in enumerate(devices[start : start + vis], start=start):
            sel = row_idx == index
            pygame.draw.rect(screen, COL_CARD_SEL if sel else COL_CARD, (16, y, 608, 42), border_radius=6)
            pygame.draw.rect(
                screen,
                COL_GOLD if sel else COL_BORDER,
                (16, y, 608, 42),
                width=2 if sel else 1,
                border_radius=6,
            )
            screen.blit(f_b.render(dev.name[:30], True, COL_GOLD if sel else COL_TEXT), (28, y + 4))
            screen.blit(f_mono.render(dev.mac, True, COL_MUTED), (28, y + 23))

            tag = dev.status_tag()
            tag_col = COL_GREEN if dev.connected else (COL_TEAL if dev.paired else COL_MUTED)
            t_surf = f_sm.render(tag, True, tag_col)
            screen.blit(t_surf, (608 - t_surf.get_width(), y + 12))
            y += 47

    pygame.draw.rect(screen, COL_HEADER, (0, SCREEN_H - 48, SCREEN_W, 48))
    screen.blit(f_b.render(msg[:76], True, COL_GOLD if confirm_remove else COL_TEAL), (14, SCREEN_H - 42))
    footer = (
        "A: Confirm Unpair/Remove  ·  B: Cancel"
        if confirm_remove
        else "Y: Scan BLE · A: Pair/Connect · X: Disconnect · Star: Remove · B: Back"
    )
    screen.blit(f_sm.render(footer, True, COL_MUTED), (14, SCREEN_H - 21))


def run_ble_modal(screen: pygame.Surface) -> None:
    """BlueZ BLE & Classic Bluetooth peripheral discovery, pairing, and connection."""
    _render_ble_modal(screen, "Querying BlueZ...", [], 0, "Loading paired & cached peripherals...")
    pygame.display.flip()
    _on, _mac, ctrl_desc = bt_controller_summary()
    devices = list_ble_devices()
    index = 0
    confirm_remove = False
    msg = "Press Y to scan BLE peripherals, or A to pair & connect."
    clock = pygame.time.Clock()
    dirty = True
    hat_prev = (0, 0)
    hat_repeat_ms = 0

    while True:
        now_ms = pygame.time.get_ticks()
        hx, dy = _hat_delta()
        if dy != 0 and devices and not confirm_remove:
            if (hx, dy) != hat_prev:
                index = (index + dy) % len(devices)
                hat_repeat_ms = now_ms + 260
                dirty = True
            elif now_ms >= hat_repeat_ms:
                index = (index + dy) % len(devices)
                hat_repeat_ms = now_ms + 100
                dirty = True
        hat_prev = (hx, dy)

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return
            if ev.type == pygame.JOYDEVICEADDED:
                _add_joystick(ev.device_index)
                continue
            if ev.type == pygame.JOYDEVICEREMOVED:
                _remove_joystick(ev.instance_id)
                continue
            if ev.type == pygame.JOYBUTTONDOWN:
                if confirm_remove:
                    if ev.button == BTN_A and devices:
                        target = devices[index]
                        _render_ble_modal(screen, ctrl_desc, devices, index, f"Removing {target.name[:34]}...")
                        pygame.display.flip()
                        msg = remove_ble(target)
                        devices = list_ble_devices()
                        index = min(index, max(0, len(devices) - 1))
                    else:
                        msg = "Remove cancelled."
                    confirm_remove = False
                    dirty = True
                    continue

                if ev.button == BTN_B:
                    return
                if ev.button == BTN_HOME:
                    run_raw_stats_report_modal(screen)
                    dirty = True
                elif ev.button == BTN_START:
                    run_reboot_confirm_modal(screen)
                    dirty = True
                elif ev.button == BTN_Y:
                    _render_ble_modal(screen, ctrl_desc, devices, index, "Scanning nearby BLE & Bluetooth (5s)...")
                    pygame.display.flip()
                    devices, msg = scan_ble_devices(5)
                    _on, _mac, ctrl_desc = bt_controller_summary()
                    index = min(index, max(0, len(devices) - 1))
                    dirty = True
                elif ev.button == BTN_A and devices:
                    target = devices[index]
                    _render_ble_modal(screen, ctrl_desc, devices, index, f"Pairing & connecting {target.name[:30]}...")
                    pygame.display.flip()
                    msg = pair_and_connect_ble(target)
                    devices = list_ble_devices()
                    index = next((i for i, d in enumerate(devices) if d.mac == target.mac), 0)
                    dirty = True
                elif ev.button == BTN_X and devices:
                    target = devices[index]
                    _render_ble_modal(screen, ctrl_desc, devices, index, f"Disconnecting {target.name[:34]}...")
                    pygame.display.flip()
                    msg = disconnect_ble(target)
                    devices = list_ble_devices()
                    dirty = True
                elif ev.button == BTN_SELECT and devices:
                    confirm_remove = True
                    msg = f"Unpair & remove {devices[index].name[:34]}?"
                    dirty = True
            elif ev.type == pygame.KEYDOWN:
                if ev.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
                    if confirm_remove:
                        confirm_remove = False
                        dirty = True
                    else:
                        return
                elif ev.key == pygame.K_UP and devices:
                    index = (index - 1) % len(devices)
                    dirty = True
                elif ev.key == pygame.K_DOWN and devices:
                    index = (index + 1) % len(devices)
                    dirty = True

        if dirty:
            _render_ble_modal(screen, ctrl_desc, devices, index, msg, confirm_remove)
            pygame.display.flip()
            dirty = False
        clock.tick(24)


def _render_mobile_modal(
    screen: pygame.Surface,
    links: list[MobileLink],
    index: int,
    msg: str,
) -> None:
    f_lg = pick_font(UI_BOLD, 18)
    f_b = pick_font(UI_BOLD, 15)
    f_sm = pick_font(UI_SANS, 13)

    screen.fill(COL_BG)
    pygame.draw.rect(screen, COL_HEADER, (0, 0, SCREEN_W, 38))
    screen.blit(f_lg.render("Mobile Networking & Tethering", True, COL_GOLD), (14, 8))
    ip_surf = f_sm.render(f"IPv4: {local_ipv4()}", True, COL_TEAL)
    screen.blit(ip_surf, (SCREEN_W - ip_surf.get_width() - 14, 11))

    y = 48
    vis = 7
    start = max(0, min(index - vis + 1, len(links) - vis)) if len(links) > vis else 0
    for row_idx, link in enumerate(links[start : start + vis], start=start):
        sel = row_idx == index
        pygame.draw.rect(screen, COL_CARD_SEL if sel else COL_CARD, (16, y, 608, 48), border_radius=6)
        pygame.draw.rect(
            screen,
            COL_GOLD if sel else COL_BORDER,
            (16, y, 608, 48),
            width=2 if sel else 1,
            border_radius=6,
        )
        screen.blit(f_b.render(link.label[:40], True, COL_GOLD if sel else COL_TEXT), (28, y + 6))
        screen.blit(f_sm.render(link.detail[:52], True, COL_MUTED), (28, y + 26))

        st_col = COL_GREEN if link.state == "active" else (COL_TEAL if link.state in ("ready", "saved") else COL_MUTED)
        st_surf = f_sm.render(link.state, True, st_col)
        screen.blit(st_surf, (608 - st_surf.get_width(), y + 15))
        y += 53

    pygame.draw.rect(screen, COL_HEADER, (0, SCREEN_H - 48, SCREEN_W, 48))
    screen.blit(f_b.render(msg[:76], True, COL_TEAL), (14, SCREEN_H - 42))
    screen.blit(
        f_sm.render("A: Activate Uplink · X: Disconnect · Y: Refresh · Flag: Stats · B: Back", True, COL_MUTED),
        (14, SCREEN_H - 21),
    )


def run_mobile_modal(screen: pygame.Surface) -> None:
    """Phone Wi-Fi hotspots, USB RNDIS/NCM/iPhone tethering, and Bluetooth PAN uplinks."""
    _render_mobile_modal(screen, [], 0, "Checking mobile hotspots, USB tether & Bluetooth PAN...")
    pygame.display.flip()
    links = list_mobile_links()
    index = 0
    msg = "Select a phone hotspot, USB tether, or BT PAN link."
    clock = pygame.time.Clock()
    dirty = True
    hat_prev = (0, 0)
    hat_repeat_ms = 0

    while True:
        now_ms = pygame.time.get_ticks()
        hx, dy = _hat_delta()
        if dy != 0 and links:
            if (hx, dy) != hat_prev:
                index = (index + dy) % len(links)
                hat_repeat_ms = now_ms + 260
                dirty = True
            elif now_ms >= hat_repeat_ms:
                index = (index + dy) % len(links)
                hat_repeat_ms = now_ms + 100
                dirty = True
        hat_prev = (hx, dy)

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return
            if ev.type == pygame.JOYDEVICEADDED:
                _add_joystick(ev.device_index)
                continue
            if ev.type == pygame.JOYDEVICEREMOVED:
                _remove_joystick(ev.instance_id)
                continue
            if ev.type == pygame.JOYBUTTONDOWN:
                if ev.button == BTN_B:
                    return
                if ev.button == BTN_HOME:
                    run_raw_stats_report_modal(screen)
                    dirty = True
                elif ev.button == BTN_START:
                    run_reboot_confirm_modal(screen)
                    dirty = True
                elif ev.button == BTN_Y:
                    links = list_mobile_links()
                    index = min(index, max(0, len(links) - 1))
                    msg = "Refreshed mobile uplinks."
                    dirty = True
                elif ev.button == BTN_A and links:
                    chosen = links[index]
                    if chosen.kind == "hotspot-missing":
                        run_wifi_modal(screen)
                    else:
                        _render_mobile_modal(screen, links, index, f"Activating {chosen.label[:38]}...")
                        pygame.display.flip()
                        msg = activate_mobile_link(chosen)
                    links = list_mobile_links()
                    index = min(index, max(0, len(links) - 1))
                    dirty = True
                elif ev.button == BTN_X and links:
                    chosen = links[index]
                    _render_mobile_modal(screen, links, index, f"Disconnecting {chosen.target}...")
                    pygame.display.flip()
                    msg = disconnect_mobile_link(chosen)
                    links = list_mobile_links()
                    dirty = True
            elif ev.type == pygame.KEYDOWN:
                if ev.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
                    return
                if ev.key == pygame.K_UP and links:
                    index = (index - 1) % len(links)
                    dirty = True
                elif ev.key == pygame.K_DOWN and links:
                    index = (index + 1) % len(links)
                    dirty = True

        if dirty:
            _render_mobile_modal(screen, links, index, msg)
            pygame.display.flip()
            dirty = False
        clock.tick(24)


def _system_menu_items() -> list[tuple[str, str, str]]:
    joined = active_ssid() or "not associated"
    _bt_on, _bt_mac, bt_desc = bt_controller_summary()
    return [
        ("adelaine_radio", "Adelaine Radio", "[A] home  [B] hotspot  [X] disconnect  [Y] rescan"),
        ("wifi", "Wi-Fi Peripherals & Boot Priority", f"Active: {joined} · {local_ipv4()} · Breakdown -> iPhone -> Krotoa"),
        ("ble", "BLE & Bluetooth Peripherals", f"{bt_desc} · Scan, Pair, Trust & Connect"),
        ("mobile", "Mobile Networking & Tethering", "Phone Hotspots, USB Tether (RNDIS/NCM) & Bluetooth PAN"),
        ("stats", "Raw System Stats Report", f"{mem_summary_mb()} · SoC Thermal, Storage, RF & Services (RetroFlag)"),
        ("sync", "HTTPS Reader Bundle Sync", "Pull latest passages & audio via /opt/gpi-reader/sync.sh"),
        ("poweroff", "Safe Power Off", "Cleanly unmount filesystems and cut GPIO 27 power latch"),
    ]


def run_adelaine_radio_modal(screen: pygame.Surface) -> pygame.Surface:
    """Launch Adelaine Radio key picker. Returns a fresh display surface."""
    deck = Path("/opt/gpi-pad/radio_deck.py")
    if not deck.is_file():
        alt = Path(__file__).resolve().parents[1] / "pad" / "radio_deck.py"
        if alt.is_file():
            deck = alt
    f_b = pick_font(UI_BOLD, 15)
    if not deck.is_file():
        screen.fill(COL_BG)
        screen.blit(f_b.render("radio_deck.py missing — reinstall handheld pad", True, COL_GOLD), (24, 220))
        pygame.display.flip()
        time.sleep(1.2)
        return screen

    screen.fill(COL_BG)
    screen.blit(f_b.render("Adelaine Radio — press face keys…", True, COL_TEAL), (24, 220))
    pygame.display.flip()
    # radio_deck owns a short-lived window; restore launcher display afterward.
    pygame.display.quit()
    try:
        subprocess.run([sys.executable, str(deck)], check=False)
    finally:
        pygame.display.init()
        pygame.font.init()
        pygame.joystick.init()
        restored = pygame.display.set_mode((SCREEN_W, SCREEN_H))
        for i in range(pygame.joystick.get_count()):
            pygame.joystick.Joystick(i).init()
    return restored


def _draw_system_menu(
    screen: pygame.Surface,
    items: list[tuple[str, str, str]],
    sel_idx: int,
    msg: str,
) -> None:
    f_lg = pick_font(UI_BOLD, 18)
    f_b = pick_font(UI_BOLD, 15)
    f_sm = pick_font(UI_SANS, 13)
    screen.fill(COL_BG)
    pygame.draw.rect(screen, COL_HEADER, (0, 0, SCREEN_W, 38))
    screen.blit(f_lg.render("System, Peripherals & Mobile Networking", True, COL_GOLD), (14, 8))
    host_surf = f_sm.render(socket.gethostname(), True, COL_TEAL)
    screen.blit(host_surf, (SCREEN_W - host_surf.get_width() - 14, 11))

    y = 44
    row_h = 50 if len(items) > 6 else 56
    step = row_h + 4
    for idx, (_key, title, sub) in enumerate(items):
        sel = idx == sel_idx
        rect = pygame.Rect(16, y, 608, row_h)
        pygame.draw.rect(screen, COL_CARD_SEL if sel else COL_CARD, rect, border_radius=7)
        pygame.draw.rect(
            screen,
            COL_GOLD if sel else COL_BORDER,
            rect,
            width=2 if sel else 1,
            border_radius=7,
        )
        screen.blit(f_b.render(title, True, COL_GOLD if sel else COL_TEXT), (28, y + 5))
        screen.blit(f_sm.render(sub[:68], True, COL_TEXT if sel else COL_MUTED), (28, y + 26))
        y += step

    pygame.draw.rect(screen, COL_HEADER, (0, SCREEN_H - 48, SCREEN_W, 48))
    screen.blit(f_b.render(msg[:76], True, COL_TEAL), (14, SCREEN_H - 42))
    screen.blit(
        f_sm.render("A: Open · Y: Wi-Fi · Star: Terminal · Flag: Stats · Start: Reboot · B: Back", True, COL_MUTED),
        (14, SCREEN_H - 21),
    )


def run_sync_and_status_modal(screen: pygame.Surface) -> str | None:
    """Selectable System menu for Wi-Fi, BLE pairing, Mobile tethering, Sync, and Power."""
    msg = "Select a peripheral or system tool with Up/Down and press A."
    items = _system_menu_items()
    sel_idx = 0
    clock = pygame.time.Clock()
    dirty = True
    hat_prev = (0, 0)
    hat_repeat_ms = 0
    last_refresh_ms = pygame.time.get_ticks()
    try:
        while True:
            now_ms = pygame.time.get_ticks()
            if now_ms - last_refresh_ms >= 5000:
                items = _system_menu_items()
                dirty = True
                last_refresh_ms = now_ms

            hx, dy = _hat_delta()
            if dy != 0:
                if (hx, dy) != hat_prev:
                    sel_idx = (sel_idx + dy) % len(items)
                    hat_repeat_ms = now_ms + 260
                    dirty = True
                elif now_ms >= hat_repeat_ms:
                    sel_idx = (sel_idx + dy) % len(items)
                    hat_repeat_ms = now_ms + 100
                    dirty = True
            hat_prev = (hx, dy)

            activate_key: str | None = None
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    return None
                if ev.type == pygame.JOYDEVICEADDED:
                    _add_joystick(ev.device_index)
                    continue
                if ev.type == pygame.JOYDEVICEREMOVED:
                    _remove_joystick(ev.instance_id)
                    continue
                if ev.type == pygame.JOYBUTTONDOWN:
                    if ev.button == BTN_B:
                        return None
                    if ev.button == BTN_SELECT:
                        return "terminal"
                    if ev.button == BTN_HOME:
                        activate_key = "stats"
                    elif ev.button == BTN_START:
                        run_reboot_confirm_modal(screen)
                        dirty = True
                    elif ev.button == BTN_Y:
                        activate_key = "wifi"
                    elif ev.button == BTN_X:
                        activate_key = "poweroff"
                    elif ev.button == BTN_A:
                        activate_key = items[sel_idx][0]
                elif ev.type == pygame.KEYDOWN:
                    if ev.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
                        return None
                    if ev.key == pygame.K_UP:
                        sel_idx = (sel_idx - 1) % len(items)
                        dirty = True
                    elif ev.key == pygame.K_DOWN:
                        sel_idx = (sel_idx + 1) % len(items)
                        dirty = True
                    elif ev.key == pygame.K_RETURN:
                        activate_key = items[sel_idx][0]
                    elif ev.key == pygame.K_y:
                        activate_key = "wifi"

            if activate_key:
                if activate_key == "adelaine_radio":
                    screen = run_adelaine_radio_modal(screen)
                    items = _system_menu_items()
                    msg = "Returned from Adelaine Radio."
                elif activate_key == "wifi":
                    run_wifi_modal(screen)
                    items = _system_menu_items()
                elif activate_key == "ble":
                    run_ble_modal(screen)
                    items = _system_menu_items()
                elif activate_key == "mobile":
                    run_mobile_modal(screen)
                    items = _system_menu_items()
                elif activate_key == "stats":
                    run_raw_stats_report_modal(screen)
                elif activate_key == "sync":
                    _draw_system_menu(screen, items, sel_idx, "Running HTTPS bundle sync...")
                    pygame.display.flip()
                    msg = _run_sync()
                elif activate_key == "poweroff":
                    run_poweroff_confirm_modal(screen)
                dirty = True

            if dirty:
                _draw_system_menu(screen, items, sel_idx, msg)
                pygame.display.flip()
                dirty = False
            clock.tick(24)
    except Exception as exc:
        _note_failure(repr(exc))
        _draw_system_menu(screen, items, sel_idx, str(exc)[:76])
        pygame.display.flip()
        pygame.time.wait(1200)
        return None


def _load_wifi() -> tuple[list[SavedWifi], str]:
    try:
        items = boot_list(list_saved())
    except (WifiInputError, OSError, subprocess.TimeoutExpired) as exc:
        _note_failure(str(exc))
        return [], str(exc)[:76]
    missing = [ssid for ssid in CANONICAL if ssid not in {item.ssid for item in items}]
    if missing:
        return items, f"Not saved yet: {missing[0]}"
    return items, "A rescans. The top saved network wins when it is visible."


def _wifi_error(exc: Exception, secret: str = "") -> str:
    _note_failure(scrub(repr(exc), secret))
    return scrub(str(exc), secret)[:76]


def run_wifi_modal(screen: pygame.Surface) -> None:
    """Saved networks, rescan, add, modify, and one-time connect."""
    _render_wifi_list(screen, [], 0, None, "", "Reading saved networks...")
    pygame.display.flip()
    items, msg = _load_wifi()
    index = 0
    seen: set[str] | None = None
    current = active_ssid()
    mode = "list"
    entry_kind = "add"
    kb = WifiKeyboard()
    clock = pygame.time.Clock()
    dirty = True
    hat_prev = (0, 0)
    hat_repeat_ms = 0
    try:
        while True:
            now_ms = pygame.time.get_ticks()
            hat = _hat_delta()
            if hat != (0, 0):
                dx, dy = hat
                fresh = hat != hat_prev
                if fresh or (dy and now_ms >= hat_repeat_ms):
                    if mode == "list" and dx and not dy and fresh:
                        items, index, msg = _reorder(items, index, 1 if dx > 0 else -1)
                    elif mode != "list":
                        kb.move(dx, dy)
                    if dy:
                        index = _wifi_index(mode, items, index, dy)
                    hat_repeat_ms = now_ms + (280 if fresh else 110)
                    dirty = True
            hat_prev = hat

            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    return
                if ev.type == pygame.JOYDEVICEADDED:
                    _add_joystick(ev.device_index)
                    continue
                if ev.type == pygame.JOYDEVICEREMOVED:
                    _remove_joystick(ev.instance_id)
                    continue
                if ev.type == pygame.JOYBUTTONDOWN:
                    if ev.button == BTN_HOME:
                        run_raw_stats_report_modal(screen)
                        dirty = True
                        continue
                    if ev.button == BTN_B:
                        if mode == "list":
                            return
                        mode = "list"
                        dirty = True
                        continue
                    outcome = _wifi_button(
                        screen, ev.button, mode, entry_kind, items, index, seen, kb, msg
                    )
                    if outcome is None:
                        return
                    mode, entry_kind, items, index, seen, kb, msg = outcome
                    if ev.button in (BTN_A, BTN_START, BTN_SELECT):
                        current = active_ssid()
                    dirty = True
                elif ev.type == pygame.KEYDOWN:
                    if ev.key in (pygame.K_ESCAPE, pygame.K_q):
                        if mode == "list":
                            return
                        mode = "list"
                    elif ev.key == pygame.K_UP:
                        index = _wifi_index(mode, items, index, -1)
                        if mode != "list":
                            kb.move(0, -1)
                    elif ev.key == pygame.K_DOWN:
                        index = _wifi_index(mode, items, index, 1)
                        if mode != "list":
                            kb.move(0, 1)
                    elif ev.key == pygame.K_LEFT:
                        if mode == "list":
                            items, index, msg = _reorder(items, index, -1)
                        else:
                            kb.move(-1, 0)
                    elif ev.key == pygame.K_RIGHT:
                        if mode == "list":
                            items, index, msg = _reorder(items, index, 1)
                        else:
                            kb.move(1, 0)
                    elif ev.key in (pygame.K_RETURN, pygame.K_SPACE) and mode != "list":
                        kb.activate()
                    elif ev.key == pygame.K_BACKSPACE and mode != "list":
                        kb.backspace()
                    elif ev.key == pygame.K_TAB and mode != "list":
                        kb.switch_field(1)
                    elif ev.key == pygame.K_F2 and mode != "list":
                        mode, entry_kind, items, index, seen, kb, msg = _commit_entry(
                            screen, entry_kind, items, index, seen, kb
                        )
                    else:
                        continue
                    dirty = True

            if dirty:
                if mode == "list":
                    _render_wifi_list(screen, items, index, seen, current, msg)
                elif mode == "confirm":
                    _render_confirm(screen, items, index, current, msg)
                else:
                    _render_wifi(screen, kb, msg, entry_kind)
                pygame.display.flip()
                dirty = False
            clock.tick(24)
    except Exception as exc:
        _note_failure(repr(exc))
        _render_wifi_list(screen, items, index, seen, "", str(exc)[:76])
        pygame.display.flip()
        pygame.time.wait(1200)


def _hat_delta() -> tuple[int, int]:
    pad = _primary_joystick()
    if pad is None or pad.get_numhats() < 1:
        return (0, 0)
    hx, hy = pad.get_hat(0)
    return (hx, -hy)


def _wifi_index(mode: str, items: list[SavedWifi], index: int, dy: int) -> int:
    if mode != "list" or not items or dy == 0:
        return index
    return (index + dy) % len(items)


def _wifi_move(mode: str, kb: WifiKeyboard, items: list[SavedWifi], index: int, dx: int, dy: int) -> None:
    if mode == "list":
        return
    kb.move(dx, dy)


def _wifi_button(screen, button, mode, entry_kind, items, index, seen, kb, msg):
    if mode == "confirm":
        if button == BTN_A:
            return _delete_selected(screen, items, index, seen)
        return mode, entry_kind, items, index, seen, kb, "Remove cancelled."
    if mode == "entry":
        if button == BTN_A:
            kb.activate()
        elif button in (BTN_L, BTN_R):
            kb.switch_field(-1 if button == BTN_L else 1)
        elif button == BTN_SELECT:
            kb.reveal = not kb.reveal
        elif button == BTN_X:
            kb.backspace()
        elif button == BTN_START:
            return _commit_entry(screen, entry_kind, items, index, seen, kb)
        return mode, entry_kind, items, index, seen, kb, msg
    if button == BTN_A:
        return _rescan(screen, items, index)
    if button == BTN_Y:
        kb = WifiKeyboard()
        return "entry", "add", items, index, seen, kb, "Enter the SSID and password. Start saves it."
    if button == BTN_X and items:
        kb = WifiKeyboard(ssid=items[index].ssid, field=1, ssid_locked=True)
        return "entry", "password", items, index, seen, kb, "Enter the new password. Start saves it."
    if button == BTN_START:
        kb = WifiKeyboard()
        return "entry", "once", items, index, seen, kb, "One-time connect. It is not added to the boot list."
    if button == BTN_L:
        items, index, msg = _reorder(items, index, -1)
    elif button == BTN_R:
        items, index, msg = _reorder(items, index, 1)
    elif button == BTN_SELECT and items:
        return "confirm", entry_kind, items, index, seen, kb, f"Remove {items[index].ssid[:40]}? A confirms."
    return mode, entry_kind, items, index, seen, kb, msg


def _reorder(items: list[SavedWifi], index: int, delta: int) -> tuple[list[SavedWifi], int, str]:
    ordered, new_index, commands = plan_reorder(items, index, delta)
    if not commands:
        edge = "That network is already at the end of the list." if delta > 0 else "That network is already first."
        return items, index, edge
    try:
        apply_commands(commands)
    except (WifiInputError, OSError, subprocess.TimeoutExpired) as exc:
        return items, index, _wifi_error(exc)
    return ordered, new_index, "Saved the new order."


def _rescan(screen, items, index):
    _render_wifi_list(screen, items, index, None, "", "Scanning...")
    pygame.display.flip()
    try:
        found = scan_ssids()
    except (WifiInputError, OSError, subprocess.TimeoutExpired) as exc:
        return "list", "add", items, index, None, WifiKeyboard(), _wifi_error(exc)
    seen = set(found)
    current = active_ssid()
    chosen = best_visible(items, seen)
    if chosen is None:
        return "list", "add", items, index, seen, WifiKeyboard(), "None of the saved networks are in the scan."
    if chosen.ssid == current:
        return "list", "add", items, index, seen, WifiKeyboard(), f"{chosen.ssid} is already the best visible network."
    _render_wifi_list(screen, items, index, seen, "", f"Connecting to {chosen.ssid}...")
    pygame.display.flip()
    try:
        apply_commands([["nmcli", "connection", "up", chosen.name, "ifname", "wlan0"]])
    except (WifiInputError, OSError, subprocess.TimeoutExpired) as exc:
        return "list", "add", items, index, seen, WifiKeyboard(), _wifi_error(exc)
    return "list", "add", items, index, seen, WifiKeyboard(), f"Connected to {chosen.ssid}."


def _commit_entry(screen, entry_kind, items, index, seen, kb):
    secret = kb.password
    title = "Saving..." if entry_kind != "once" else "Connecting once..."
    _render_wifi(screen, kb, title, entry_kind)
    pygame.display.flip()
    try:
        if entry_kind == "password":
            if not items:
                raise WifiInputError("No saved network is selected")
            apply_commands([nmcli_password_command(items[index].name, kb.password)], secret)
            fresh, msg = _load_wifi()
            return "list", entry_kind, fresh or items, min(index, max(len(fresh) - 1, 0)), seen, kb, "Password saved."
        if entry_kind == "once":
            existing = next((item.name for item in list_saved() if item.ssid == kb.ssid.strip() and not item.autoconnect), None)
            apply_commands(plan_once(kb.ssid, kb.password, existing_name=existing), secret)
            return "list", entry_kind, boot_list(list_saved()), index, seen, kb, f"Connected once to {kb.ssid.strip()}."
        apply_commands(plan_add(items, kb.ssid, kb.password), secret)
        fresh = boot_list(list_saved())
        saved_at = next((i for i, item in enumerate(fresh) if item.ssid == kb.ssid.strip()), 0)
        return "list", entry_kind, fresh, saved_at, seen, kb, f"Saved {kb.ssid.strip()}."
    except (WifiInputError, OSError, subprocess.TimeoutExpired) as exc:
        return mode_after_error(entry_kind, items, index, seen, kb, _wifi_error(exc, secret))


def mode_after_error(entry_kind, items, index, seen, kb, msg):
    return "entry", entry_kind, items, index, seen, kb, msg


def _delete_selected(screen, items, index, seen):
    target = items[index]
    _render_confirm(screen, items, index, active_ssid(), "Removing...")
    pygame.display.flip()
    try:
        apply_commands(plan_delete(items, index))
        fresh = boot_list(list_saved())
    except (WifiInputError, OSError, subprocess.TimeoutExpired) as exc:
        return "list", "add", items, index, seen, WifiKeyboard(), _wifi_error(exc)
    new_index = min(index, max(len(fresh) - 1, 0))
    return "list", "add", fresh, new_index, seen, WifiKeyboard(), f"Removed {target.ssid}."


def _render_wifi_list(
    screen: pygame.Surface,
    items: list[SavedWifi],
    index: int,
    seen: set[str] | None,
    current: str,
    msg: str,
    footer: str = "A Scan · Y Add · X Pass · L/R Order · Sel Remove · Start Once",
) -> None:
    f_lg = pick_font(UI_BOLD, 18)
    f_b = pick_font(UI_BOLD, 16)
    f_sm = pick_font(UI_SANS, 14)
    screen.fill(COL_BG)
    pygame.draw.rect(screen, COL_HEADER, (0, 0, SCREEN_W, 38))
    screen.blit(f_lg.render("Wi-Fi", True, COL_GOLD), (14, 8))
    now = f"Now: {current}" if current else "Now: not associated"
    now_surf = f_sm.render(now[:42], True, COL_TEAL)
    screen.blit(now_surf, (SCREEN_W - now_surf.get_width() - 14, 11))
    y = 48
    if not items:
        screen.blit(f_b.render("No saved networks.", True, COL_TEXT), (28, y + 8))
    for row_index, item in enumerate(items[:8]):
        selected = row_index == index
        pygame.draw.rect(screen, COL_CARD_SEL if selected else COL_CARD, (16, y, 608, 40), border_radius=6)
        pygame.draw.rect(
            screen,
            COL_GOLD if selected else COL_BORDER,
            (16, y, 608, 40),
            width=2 if selected else 1,
            border_radius=6,
        )
        label = f"{row_index + 1}  {item.ssid}"
        screen.blit(f_b.render(label[:34], True, COL_TEXT), (28, y + 10))
        if item.ssid == current:
            mark = "connected"
        elif seen is None:
            mark = ""
        elif item.ssid in seen:
            mark = "visible"
        else:
            mark = "not in scan"
        if mark:
            mark_surf = f_sm.render(mark, True, COL_TEAL if mark != "not in scan" else COL_MUTED)
            screen.blit(mark_surf, (608 - mark_surf.get_width(), y + 12))
        y += 46
    pygame.draw.rect(screen, COL_HEADER, (0, SCREEN_H - 48, SCREEN_W, 48))
    screen.blit(f_b.render(msg[:76], True, COL_TEAL), (14, SCREEN_H - 42))
    screen.blit(f_sm.render(footer[:78], True, COL_MUTED), (14, SCREEN_H - 22))


def _render_confirm(
    screen: pygame.Surface, items: list[SavedWifi], index: int, current: str, msg: str
) -> None:
    _render_wifi_list(screen, items, index, None, current, msg, "A confirms remove · B cancels")


def _render_wifi(screen: pygame.Surface, kb: WifiKeyboard, msg: str, kind: str = "add") -> None:
    f_lg = pick_font(UI_BOLD, 18)
    f_b = pick_font(UI_BOLD, 16)
    f_sm = pick_font(UI_SANS, 14)
    f_key = pick_font(UI_BOLD, 15)
    titles = {"add": "Add a network", "once": "Connect once", "password": "Change password"}
    screen.fill(COL_BG)
    pygame.draw.rect(screen, COL_HEADER, (0, 0, SCREEN_W, 38))
    screen.blit(f_lg.render(titles.get(kind, "Wi-Fi"), True, COL_GOLD), (14, 8))

    fields = (
        ("SSID", kb.ssid, False),
        ("Password", kb.display_password(), True),
    )
    y = 48
    for index, (label, value, _secret) in enumerate(fields):
        selected = index == kb.field
        pygame.draw.rect(screen, COL_CARD, (16, y, 608, 40), border_radius=6)
        pygame.draw.rect(
            screen,
            COL_GOLD if selected else COL_BORDER,
            (16, y, 608, 40),
            width=2 if selected else 1,
            border_radius=6,
        )
        screen.blit(f_sm.render(label, True, COL_GOLD if selected else COL_MUTED), (28, y + 4))
        shown = value if len(value) <= 42 else value[-42:]
        screen.blit(f_b.render(shown, True, COL_TEXT), (120, y + 10))
        y += 46

    origin_y = y + 6
    key_h = 46
    for r, row in enumerate(GRID):
        gap = 4
        key_w = (SCREEN_W - 32 - gap * (len(row) - 1)) // len(row)
        x = 16
        for c, label in enumerate(row):
            shown = label.upper() if kb.shifted and len(label) == 1 and label.isalpha() else label
            here = r == kb.row and c == kb.col
            rect = pygame.Rect(x, origin_y, key_w, key_h)
            pygame.draw.rect(screen, COL_CARD_SEL if here else COL_CARD, rect, border_radius=5)
            pygame.draw.rect(screen, COL_GOLD if here else COL_BORDER, rect, width=2 if here else 1, border_radius=5)
            surf = f_key.render(shown, True, COL_GOLD if here else COL_TEXT)
            screen.blit(surf, (rect.x + (rect.w - surf.get_width()) // 2, rect.y + (rect.h - surf.get_height()) // 2))
            x += key_w + gap
        origin_y += key_h + 4

    pygame.draw.rect(screen, COL_HEADER, (0, SCREEN_H - 48, SCREEN_W, 48))
    screen.blit(f_b.render(msg[:76], True, COL_TEAL), (14, SCREEN_H - 42))
    screen.blit(
        f_sm.render("A Type · L/R Field · Select Show · Start Save · B Back", True, COL_MUTED),
        (14, SCREEN_H - 22),
    )


def main() -> int:
    base_dir = Path(__file__).resolve().parent
    apps_dir = base_dir / "apps"
    apps = load_apps(apps_dir)
    if not apps:
        print("No app manifests found in", apps_dir, file=sys.stderr)
        return 1

    # Self-check mode for automated verification
    if "--selfcheck" in sys.argv:
        out_idx = sys.argv.index("--selfcheck") + 1
        out_png = Path(sys.argv[out_idx])
        chk_sel = int(sys.argv[sys.argv.index("--sel") + 1]) if "--sel" in sys.argv else 0
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        screen = init_display()
        _render_wheel(screen, apps, chk_sel % len(apps), "A: Open App  ·  Select: Terminal  ·  RetroFlag: Raw Stats  ·  Start: Reboot")
        out_png.parent.mkdir(parents=True, exist_ok=True)
        pygame.image.save(screen, str(out_png))
        pygame.quit()
        return 0

    if "--wifi-selfcheck" in sys.argv:
        out_idx = sys.argv.index("--wifi-selfcheck") + 1
        out_png = Path(sys.argv[out_idx])
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        screen = init_display()
        sample_items = [
            SavedWifi("Breakdown", "Breakdown", True, 100),
            SavedWifi("Dylan McCapes's iPhone", "Dylan McCapes's iPhone", True, 90),
            SavedWifi("Krotoa", "Krotoa", True, 80),
        ]
        _render_wifi_list(
            screen,
            sample_items,
            0,
            {"Breakdown"},
            "Breakdown",
            "Breakdown is already the best visible network.",
        )
        out_png.parent.mkdir(parents=True, exist_ok=True)
        pygame.image.save(screen, str(out_png))
        pygame.quit()
        return 0

    if "--stats-selfcheck" in sys.argv:
        out_idx = sys.argv.index("--stats-selfcheck") + 1
        out_png = Path(sys.argv[out_idx])
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        screen = init_display()
        _render_raw_stats_report(screen, collect_raw_stats_report(), 0, "Live snapshot captured.")
        out_png.parent.mkdir(parents=True, exist_ok=True)
        pygame.image.save(screen, str(out_png))
        pygame.quit()
        return 0

    if "--system-selfcheck" in sys.argv:
        out_idx = sys.argv.index("--system-selfcheck") + 1
        out_png = Path(sys.argv[out_idx])
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        screen = init_display()
        _draw_system_menu(screen, _system_menu_items(), 0, "Select a peripheral or system tool with Up/Down and press A.")
        out_png.parent.mkdir(parents=True, exist_ok=True)
        pygame.image.save(screen, str(out_png))
        pygame.quit()
        return 0

    screen = init_display()
    sel_idx = 0  # Item 0 = Koine Greek Reader (first & primary app!)
    status = "A: Open App  ·  Select: Terminal  ·  RetroFlag: Raw Stats  ·  Start: Reboot"
    hat_prev = (0, 0)
    hat_repeat_ms = 0
    last_hdr_ms = -5000
    dirty = True
    clock = pygame.time.Clock()

    while True:
        now_ms = pygame.time.get_ticks()
        hx, dy = _hat_delta()
        if dy != 0:
            if (hx, dy) != hat_prev:
                sel_idx = (sel_idx + dy) % len(apps)
                hat_repeat_ms = now_ms + 280
                dirty = True
            elif now_ms >= hat_repeat_ms:
                sel_idx = (sel_idx + dy) % len(apps)
                hat_repeat_ms = now_ms + 110
                dirty = True
        hat_prev = (hx, dy)

        launch_requested = False
        open_terminal = False
        open_stats = False
        open_reboot = False
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                pygame.quit()
                return 0
            if ev.type == pygame.JOYDEVICEADDED:
                _add_joystick(ev.device_index)
                dirty = True
            elif ev.type == pygame.JOYDEVICEREMOVED:
                _remove_joystick(ev.instance_id)
                dirty = True
            elif ev.type == pygame.JOYBUTTONDOWN:
                if ev.button == BTN_A:
                    launch_requested = True
                elif ev.button == BTN_SELECT:
                    open_terminal = True
                elif ev.button == BTN_START:
                    open_reboot = True
                elif ev.button == BTN_HOME:
                    open_stats = True
                elif ev.button == BTN_L:
                    sel_idx = (sel_idx - 1) % len(apps)
                    dirty = True
                elif ev.button == BTN_R:
                    sel_idx = (sel_idx + 1) % len(apps)
                    dirty = True
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_UP:
                    sel_idx = (sel_idx - 1) % len(apps)
                    dirty = True
                elif ev.key == pygame.K_DOWN:
                    sel_idx = (sel_idx + 1) % len(apps)
                    dirty = True
                elif ev.key in (pygame.K_RETURN, pygame.K_SPACE):
                    launch_requested = True
                elif ev.key == pygame.K_t:
                    open_terminal = True
                elif ev.key == pygame.K_s:
                    open_stats = True
                elif ev.key == pygame.K_r and (ev.mod & pygame.KMOD_CTRL):
                    open_reboot = True
                elif ev.key == pygame.K_q and (ev.mod & pygame.KMOD_CTRL):
                    pygame.quit()
                    return 0

        if open_reboot:
            run_reboot_confirm_modal(screen)
            dirty = True
        elif open_stats:
            run_raw_stats_report_modal(screen)
            dirty = True
        elif open_terminal:
            screen = _run_external_x11(TERMINAL_CMD)
            status = "Returned from Terminal."
            dirty = True
        elif launch_requested:
            chosen = apps[sel_idx]
            if chosen.get("id") == "system-sync":
                modal_action = run_sync_and_status_modal(screen)
                if modal_action == "terminal":
                    screen = _run_external_x11(TERMINAL_CMD)
                    status = "Returned from Terminal."
                dirty = True
            else:
                cmd = chosen.get("exec")
                if isinstance(cmd, list) and cmd:
                    screen = _run_external_x11([str(x) for x in cmd])
                    status = f"Returned from {chosen.get('name', 'app')}"
                    dirty = True

        if now_ms - last_hdr_ms >= 5000:
            new_hdr = f"{local_ipv4()}  ·  {mem_summary_mb()}"
            if new_hdr != getattr(main, "_hdr", ""):
                main._hdr = new_hdr  # type: ignore[attr-defined]
                dirty = True
            last_hdr_ms = now_ms

        if dirty:
            _render_wheel(screen, apps, sel_idx, status, getattr(main, "_hdr", ""))
            pygame.display.flip()
            dirty = False
        clock.tick(24)


_FONTS: dict[str, pygame.font.Font] = {}


def get_wheel_fonts() -> dict[str, pygame.font.Font]:
    if not _FONTS:
        _FONTS["title"] = pick_font(UI_BOLD, 18)
        _FONTS["card"] = pick_font(UI_BOLD, 18)
        _FONTS["sub"] = pick_font(UI_SANS, 13)
        _FONTS["badge"] = pick_font(GREEK_SERIF, 22)
        _FONTS["xs"] = pick_font(UI_SANS, 12)
    return _FONTS


def _render_wheel(
    screen: pygame.Surface,
    apps: list[dict[str, object]],
    sel_idx: int,
    status: str,
    header_info: str = "",
) -> None:
    fonts = get_wheel_fonts()
    f_title = fonts["title"]
    f_card = fonts["card"]
    f_sub = fonts["sub"]
    f_badge = fonts["badge"]
    f_xs = fonts["xs"]

    screen.fill(COL_BG)

    # Top English status bar
    pygame.draw.rect(screen, COL_HEADER, (0, 0, SCREEN_W, 40))
    pygame.draw.line(screen, COL_BORDER, (0, 40), (SCREEN_W, 40), 1)
    screen.blit(f_title.render("Gadget Handheld · English Launcher", True, COL_TEXT), (14, 9))
    right_info = header_info or f"{local_ipv4()}  ·  {mem_summary_mb()}"
    ri_surf = f_xs.render(right_info, True, COL_TEAL)
    screen.blit(ri_surf, (SCREEN_W - ri_surf.get_width() - 14, 13))

    # Scroll-wheel cards (up to 5 visible so 5+ apps never overflow into footer)
    max_vis = 5
    start_idx = max(0, min(sel_idx - max_vis // 2, max(0, len(apps) - max_vis)))
    visible = apps[start_idx : start_idx + max_vis]
    compact = len(visible) >= 5
    y = 47 if compact else 54
    gap = 7 if compact else 10

    for off, app in enumerate(visible):
        idx = start_idx + off
        is_sel = idx == sel_idx
        if compact:
            card_h = 76 if is_sel else 64
        else:
            card_h = 84 if is_sel else 72
        rect = pygame.Rect(18 if is_sel else 30, y, 604 if is_sel else 580, card_h)
        pygame.draw.rect(screen, COL_CARD_SEL if is_sel else COL_CARD, rect, border_radius=9)
        pygame.draw.rect(
            screen,
            COL_GOLD if is_sel else COL_BORDER,
            rect,
            width=2 if is_sel else 1,
            border_radius=9,
        )

        # Left icon pill
        icon_txt = str(app.get("badge", f"{idx + 1}"))
        pill_pad = 9 if compact else 12
        pill = pygame.Rect(rect.x + 12, rect.y + pill_pad, 54, card_h - 2 * pill_pad)
        pygame.draw.rect(screen, COL_GOLD if is_sel else COL_HEADER, pill, border_radius=7)
        ic_col = (14, 18, 28) if is_sel else COL_GOLD
        ic_surf = f_badge.render(icon_txt, True, ic_col)
        if ic_surf.get_width() > pill.w - 6:
            ic_surf = f_card.render(icon_txt, True, ic_col)
        screen.blit(
            ic_surf,
            (pill.x + (pill.w - ic_surf.get_width()) // 2, pill.y + (pill.h - ic_surf.get_height()) // 2),
        )

        name = str(app.get("name", "Application"))
        subtitle = str(app.get("subtitle", ""))
        title_y = (11 if is_sel else 9) if compact else (14 if is_sel else 11)
        sub_y = (41 if is_sel else 35) if compact else (44 if is_sel else 39)
        screen.blit(
            f_card.render(name, True, COL_GOLD if is_sel else COL_TEXT),
            (rect.x + 80, rect.y + title_y),
        )
        screen.blit(
            f_sub.render(subtitle, True, COL_TEXT if is_sel else COL_MUTED),
            (rect.x + 80, rect.y + sub_y),
        )
        y += card_h + gap

    # Bottom English controls legend
    pygame.draw.rect(screen, COL_HEADER, (0, SCREEN_H - 46, SCREEN_W, 46))
    pygame.draw.line(screen, COL_BORDER, (0, SCREEN_H - 46), (SCREEN_W, SCREEN_H - 46), 1)
    screen.blit(f_sub.render(status[:76], True, COL_GREEN), (14, SCREEN_H - 41))
    screen.blit(
        f_xs.render("Up/Down: Pick · A: Open · Select: Terminal · RetroFlag: Raw Stats · Start: Reboot", True, COL_MUTED),
        (14, SCREEN_H - 20),
    )


if __name__ == "__main__":
    raise SystemExit(main())
