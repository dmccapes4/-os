#!/usr/bin/python3
"""Event-driven sudo password entry using physical button names or a keyboard.

No stored password, clipboard access, history or frame loop. sudo/PAM validates
the entered password normally; this program grants no permissions itself.
"""
import sys
import os
from pathlib import Path

BUTTONS = {304: 'b', 305: 'a', 307: 'x', 308: 'y', 310: 'l', 311: 'r'}


def token_for(kind, code, value):
    if kind == 1 and value == 1:
        return BUTTONS.get(code)
    if kind == 3 and code in (16, 17) and value:
        return ('left' if value < 0 else 'right') if code == 16 else ('up' if value < 0 else 'down')
    return None


def main():
    import tkinter as tk
    import evdev
    root = tk.Tk()
    root.title('Gadget authorization')
    root.geometry('620x240+10+90')
    root.attributes('-topmost', True)
    tk.Label(root, text='Enter your button password', font=('sans', 20)).pack(pady=12)
    tk.Label(root, text='D-pad and A/B/X/Y: add button · Start: submit\nSelect: erase last · Flag: cancel').pack()
    entry = tk.Entry(root, show='•', font=('sans', 20), justify='center')
    entry.pack(fill='x', padx=20, pady=12)
    entry.focus_set()
    tokens = []
    answer = []
    def submit(*_):
        answer.append(entry.get())
        root.destroy()
    def cancel(*_):
        root.destroy()
    root.bind('<Return>', submit)
    root.bind('<Escape>', cancel)
    tk.Button(root, text='Submit', command=submit).pack()
    pad = None
    paths = ([Path(os.environ['GADGET_GAMEPAD'])] if os.environ.get('GADGET_GAMEPAD')
             else sorted(Path('/dev/input/by-id').glob('*event-joystick')))
    if paths:
        pad = evdev.InputDevice(str(paths[0]))
        pad.grab()  # Prevent the terminal bridge also interpreting password buttons.
        def readable(fd, mask):
            try:
                events = list(pad.read())
            except BlockingIOError:
                return
            for event in events:
                if event.type == 1 and event.value == 1:
                    if event.code == 315:
                        submit(); return
                    if event.code == 316:
                        cancel(); return
                    if event.code == 314:
                        tokens.pop() if tokens else None
                token = token_for(event.type, event.code, event.value)
                if token:
                    tokens.append(token)
                if token or (event.type == 1 and event.code == 314 and event.value == 1):
                    entry.delete(0, 'end'); entry.insert(0, ','.join(tokens))
        root.createfilehandler(pad.fd, tk.READABLE, readable)
    try:
        root.mainloop()
    finally:
        if pad:
            pad.ungrab()
            pad.close()
    if not answer:
        return 1
    print(answer[0])  # Read only by sudo's askpass pipe.
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f'Authorization input failed: {exc}', file=sys.stderr)
        raise SystemExit(1)
