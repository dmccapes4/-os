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

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame

SCREEN_W = 640
SCREEN_H = 480

BTN_B = 0
BTN_A = 1
BTN_Y = 2
BTN_X = 3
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


def init_display() -> pygame.Surface:
    pygame.display.init()
    pygame.font.init()
    pygame.joystick.init()
    for i in range(pygame.joystick.get_count()):
        pygame.joystick.Joystick(i).init()
    pygame.mouse.set_visible(False)
    flags = pygame.FULLSCREEN if os.environ.get("DISPLAY") else 0
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H), flags)
    pygame.display.set_caption("Gadget Launcher (English)")
    return screen


def run_sync_and_status_modal(screen: pygame.Surface) -> None:
    f_lg = pick_font(UI_BOLD, 18)
    f_b = pick_font(UI_BOLD, 14)
    f_sm = pick_font(UI_SANS, 14)
    msg = "Press A to run HTTPS bundle sync, X to Safely Power Off, or B to return."

    clock = pygame.time.Clock()
    dirty = True
    last_refresh_ms = -5000
    while True:
        now_ms = pygame.time.get_ticks()
        if now_ms - last_refresh_ms >= 5000:
            dirty = True
            last_refresh_ms = now_ms

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return
            if ev.type == pygame.JOYBUTTONDOWN:
                if ev.button in (BTN_B, BTN_HOME):
                    return
                if ev.button == BTN_A:
                    msg = "Running sync..."
                    dirty = True
                    res = subprocess.run(
                        ["/opt/gpi-reader/sync.sh"],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    msg = "Sync finished cleanly." if res.returncode == 0 else f"Sync exited {res.returncode}"
                elif ev.button == BTN_X:
                    subprocess.Popen(["sudo", "systemctl", "poweroff"])
                    msg = "Shutting down gadget safely..."
                    dirty = True
            elif ev.type == pygame.KEYDOWN:
                if ev.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
                    return
                if ev.key == pygame.K_RETURN:
                    subprocess.run(["/opt/gpi-reader/sync.sh"], check=False)
                    msg = "Sync check complete."
                    dirty = True

        if dirty:
            screen.fill(COL_BG)
            pygame.draw.rect(screen, COL_HEADER, (0, 0, SCREEN_W, 38))
            screen.blit(f_lg.render("System Status & HTTPS Sync (English)", True, COL_GOLD), (14, 8))

            rows = [
                f"Hostname: {socket.gethostname()}",
                f"Wi-Fi IPv4: {local_ipv4()}",
                f"Memory: {mem_summary_mb()}",
                "Safe Shutdown: Active (GPIO 26 KEY_POWER + GPIO 27 Latch)",
                "Audio Output: PWM Stereo (GPIO 18/19 · ALSA plughw:0,0)",
                "Sync Config: /etc/gpi-reader/sync.env",
            ]
            y = 58
            for r in rows:
                pygame.draw.rect(screen, COL_CARD, (16, y, 608, 42), border_radius=6)
                screen.blit(f_sm.render(r, True, COL_TEXT), (28, y + 11))
                y += 50

            pygame.draw.rect(screen, COL_HEADER, (0, SCREEN_H - 48, SCREEN_W, 48))
            screen.blit(f_b.render(msg[:76], True, COL_TEAL), (14, SCREEN_H - 42))
            screen.blit(
                f_sm.render("A: Sync Now · X: Safe Power Off · B: Back to Launcher", True, COL_MUTED),
                (14, SCREEN_H - 22),
            )
            pygame.display.flip()
            dirty = False
        clock.tick(20)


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
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        screen = init_display()
        _render_wheel(screen, apps, 0, "Ready")
        out_png.parent.mkdir(parents=True, exist_ok=True)
        pygame.image.save(screen, str(out_png))
        pygame.quit()
        return 0

    screen = init_display()
    sel_idx = 0  # Item 0 = Koine Greek Reader (first & primary app!)
    status = "Welcome! Press A or Start to open Koine Greek Reader."
    hat_prev = (0, 0)
    hat_repeat_ms = 0
    last_hdr_ms = -5000
    dirty = True
    clock = pygame.time.Clock()

    while True:
        now_ms = pygame.time.get_ticks()
        if pygame.joystick.get_count() > 0 and pygame.joystick.Joystick(0).get_numhats() > 0:
            hx, hy = pygame.joystick.Joystick(0).get_hat(0)
            dy = -hy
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
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                pygame.quit()
                return 0
            if ev.type == pygame.JOYDEVICEADDED:
                pygame.joystick.Joystick(ev.device_index).init()
                dirty = True
            elif ev.type == pygame.JOYBUTTONDOWN:
                if ev.button in (BTN_A, BTN_START):
                    launch_requested = True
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
                elif ev.key == pygame.K_q and (ev.mod & pygame.KMOD_CTRL):
                    pygame.quit()
                    return 0

        if launch_requested:
            chosen = apps[sel_idx]
            if chosen.get("id") == "system-sync":
                run_sync_and_status_modal(screen)
                dirty = True
            else:
                cmd = chosen.get("exec")
                if isinstance(cmd, list) and cmd:
                    pygame.joystick.quit()
                    pygame.display.quit()
                    env = os.environ.copy()
                    env["LANG"] = "en_US.UTF-8"
                    subprocess.run([str(x) for x in cmd], env=env, check=False)
                    time.sleep(0.15)
                    _FONTS.clear()
                    screen = init_display()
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

    # Scroll-wheel cards
    y = 54
    for idx, app in enumerate(apps):
        is_sel = idx == sel_idx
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
        pill = pygame.Rect(rect.x + 12, rect.y + 12, 54, card_h - 24)
        pygame.draw.rect(screen, COL_GOLD if is_sel else COL_HEADER, pill, border_radius=7)
        ic_surf = f_badge.render(icon_txt, True, (14, 18, 28) if is_sel else COL_GOLD)
        screen.blit(
            ic_surf,
            (pill.x + (pill.w - ic_surf.get_width()) // 2, pill.y + (pill.h - ic_surf.get_height()) // 2),
        )

        name = str(app.get("name", "Application"))
        subtitle = str(app.get("subtitle", ""))
        screen.blit(
            f_card.render(name, True, COL_GOLD if is_sel else COL_TEXT),
            (rect.x + 80, rect.y + (14 if is_sel else 11)),
        )
        screen.blit(
            f_sub.render(subtitle, True, COL_TEXT if is_sel else COL_MUTED),
            (rect.x + 80, rect.y + (44 if is_sel else 39)),
        )
        y += card_h + 10

    # Bottom English controls legend
    pygame.draw.rect(screen, COL_HEADER, (0, SCREEN_H - 46, SCREEN_W, 46))
    pygame.draw.line(screen, COL_BORDER, (0, SCREEN_H - 46), (SCREEN_W, SCREEN_H - 46), 1)
    screen.blit(f_sub.render(status[:76], True, COL_GREEN), (14, SCREEN_H - 41))
    screen.blit(
        f_xs.render("D-Pad Up/Down: Select App   ·   A / Start: Open   ·   Top Power Switch: Safe Shutdown", True, COL_MUTED),
        (14, SCREEN_H - 20),
    )


if __name__ == "__main__":
    raise SystemExit(main())
