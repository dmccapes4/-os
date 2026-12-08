"""On-device UI evidence: XTest taps and an unmodified framebuffer capture.

Run over USB SSH with DISPLAY=:0 and the local Xauthority. This checks the
application's click path, not the physical touchscreen or its calibration.
"""
import argparse
import ctypes as C
import os
from pathlib import Path
import sys
import time

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
sys.path.insert(0, "/opt/krotoa-ui/pad")
from osk_popup import PopupState
from touch_keys import buttons
from touch_terminal import TerminalWindow

p = argparse.ArgumentParser()
p.add_argument("--text")
p.add_argument("--button", action="append", default=[])
p.add_argument("--browser", action="store_true")
p.add_argument("--wait", type=float, default=0.5)
p.add_argument("--capture", type=Path)
a = p.parse_args()
if Path('/sys/firmware/devicetree/base/serial-number').read_bytes().rstrip(b'\0') != b'ZL8324ZNRK':
    raise SystemExit('Wrong device')
t = TerminalWindow(0)
xt = C.CDLL("libXtst.so.6")
xt.XTestFakeMotionEvent.argtypes = [C.c_void_p, C.c_int, C.c_int, C.c_int, C.c_ulong]
xt.XTestFakeButtonEvent.argtypes = [C.c_void_p, C.c_uint, C.c_int, C.c_ulong]
state = PopupState()

def click(button):
    x, y, w, h = button.rect
    xt.XTestFakeMotionEvent(t.display, 0, x+w//2, 920+y+h//2, 0)
    xt.XTestFakeButtonEvent(t.display, 1, 1, 0)
    t.x.XFlush(t.display)
    time.sleep(0.07)
    xt.XTestFakeButtonEvent(t.display, 1, 0, 0)
    t.x.XFlush(t.display)
    time.sleep(0.15)

for char in a.text or "":
    action = "action:1" if char == " " else None
    b = next((b for b in buttons(state) if b.action == action or
              (b.action.startswith("key:") and b.label == char)), None)
    if b is None:
        raise SystemExit(f"Probe only types the unshifted grid: {char!r}")
    click(b)
for action in a.button:
    click(next(b for b in buttons(state, a.browser) if b.action == action))
time.sleep(a.wait)
if a.capture:
    import pygame
    stride = int(Path('/sys/class/graphics/fb0/stride').read_text())
    assert Path('/sys/class/graphics/fb0/virtual_size').read_text().strip() == '720,1600'
    assert Path('/sys/class/graphics/fb0/bits_per_pixel').read_text().strip() == '32'
    with open('/dev/fb0', 'rb', buffering=0) as fb:
        data = fb.read(stride*1600)
    rgba = bytearray(len(data))
    rgba[0::4], rgba[1::4], rgba[2::4] = data[2::4], data[1::4], data[0::4]
    rgba[3::4] = b'\xff' * (len(data)//4)
    image = pygame.image.frombuffer(rgba, (stride//4, 1600), 'RGBA')
    pygame.image.save(image.subsurface((0, 0, 720, 1600)), str(a.capture))
t.x.XCloseDisplay(t.display)
