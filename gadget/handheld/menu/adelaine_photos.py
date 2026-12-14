#!/usr/bin/env python3
"""Small X11 Adelaine image browser.

Images are copied from Adelaine over SSH. Tk owns the window; ffmpeg only
converts the selected JPEG to PPM because Tk's base image support is portable.
"""

from __future__ import annotations

import subprocess
import tkinter as tk
from pathlib import Path

STORE = Path.home() / "adelaine-images"
HOST = "root@10.0.0.241"
KEY = Path.home() / ".ssh" / "id_ed25519"


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(args), text=True, capture_output=True, timeout=15, check=False
    )


def local_images() -> list[Path]:
    STORE.mkdir(parents=True, exist_ok=True)
    return sorted(
        (p for p in STORE.glob("*.jpg") if p.is_file()),
        key=lambda p: int(p.stem) if p.stem.isdigit() else -1,
        reverse=True,
    )


class AdelainePhotos:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Adelaine Photos")
        self.root.attributes("-fullscreen", True)
        self.root.bind("<a>", lambda _event: root.destroy())
        self.root.bind("<Escape>", lambda _event: root.destroy())
        self.root.bind("<b>", lambda _event: self.view_selected())
        self.root.bind("<s>", lambda _event: self.retrieve_latest())
        self.root.bind("<Up>", lambda _event: self.move(-1))
        self.root.bind("<Down>", lambda _event: self.move(1))
        self.root.bind("<Return>", lambda _event: self.view_selected())

        self.images: list[Path] = []
        self.photo: tk.PhotoImage | None = None
        self.listbox = tk.Listbox(root, width=24, font=("TkDefaultFont", 16), exportselection=False)
        self.listbox.grid(row=0, column=0, sticky="ns", padx=8, pady=8)
        self.listbox.bind("<Double-Button-1>", lambda _event: self.view_selected())
        self.viewer = tk.Label(root, bg="black")
        self.viewer.grid(row=0, column=1, sticky="nsew", padx=8, pady=8)
        self.status = tk.Label(root, anchor="w", font=("TkDefaultFont", 12))
        self.status.grid(row=1, column=0, columnspan=2, sticky="ew", padx=8, pady=4)
        root.grid_rowconfigure(0, weight=1)
        root.grid_columnconfigure(1, weight=1)

        self.refresh_list()
        self.status.config(text="Up/Down select · B view · Start retrieve · A exit")
        self.attach_gamepad()

    def refresh_list(self) -> None:
        self.images = local_images()
        self.listbox.delete(0, tk.END)
        for image in self.images:
            self.listbox.insert(tk.END, image.name)
        if self.images:
            self.listbox.selection_set(0)

    def move(self, delta: int) -> None:
        if not self.images:
            return
        current = self.listbox.curselection()
        index = current[0] if current else 0
        index = max(0, min(len(self.images) - 1, index + delta))
        self.listbox.selection_clear(0, tk.END)
        self.listbox.selection_set(index)
        self.listbox.see(index)

    def view_selected(self) -> None:
        current = self.listbox.curselection()
        if not current:
            self.status.config(text="No stored image")
            return
        path = self.images[current[0]]
        ppm = STORE / ".adelaine-view.ppm"
        proc = subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(path), "-frames:v", "1", str(ppm)],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode != 0 or not ppm.exists():
            self.status.config(text=f"Cannot render {path.name}")
            return
        self.photo = tk.PhotoImage(file=str(ppm))
        self.viewer.config(image=self.photo)
        self.status.config(text=f"Viewing {path.name} · B view · Start retrieve · A exit")

    def retrieve_latest(self) -> None:
        latest = run("ssh", "-i", str(KEY), "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", HOST, "cat /var/lib/adelaine/latest_id")
        image_id = latest.stdout.strip()
        if latest.returncode != 0 or not image_id.isdigit():
            self.status.config(text=f"SSH failed: {(latest.stderr or 'no latest id').strip()[:70]}")
            return
        destination = STORE / f"{image_id}.jpg"
        copied = run(
            "scp", "-q", "-i", str(KEY), "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
            f"{HOST}:/var/lib/adelaine/images/{image_id}.jpg", str(destination),
        )
        if copied.returncode != 0:
            self.status.config(text=f"SCP failed: {(copied.stderr or 'copy failed').strip()[:70]}")
            return
        self.refresh_list()
        matches = [i for i, path in enumerate(self.images) if path == destination]
        if matches:
            self.listbox.selection_clear(0, tk.END)
            self.listbox.selection_set(matches[0])
        self.status.config(text=f"Retrieved {destination.name} over SSH")
        self.view_selected()

    def attach_gamepad(self) -> None:
        try:
            import evdev
            from evdev import ecodes
            self.gamepad = None
            for path in evdev.list_devices():
                device = evdev.InputDevice(path)
                if "x-box" in device.name.lower():
                    device.set_blocking(False)
                    self.gamepad = device
                    break
            self.ecodes = ecodes
            if self.gamepad:
                self.root.after(50, self.poll_gamepad)
        except Exception:
            self.gamepad = None

    def poll_gamepad(self) -> None:
        if self.gamepad:
            try:
                for event in self.gamepad.read():
                    if event.type != self.ecodes.EV_KEY or event.value != 1:
                        continue
                    if event.code == 304:  # B: view
                        self.view_selected()
                    elif event.code == 305:  # A: exit
                        self.root.destroy()
                    elif event.code == 315:  # Start: retrieve
                        self.retrieve_latest()
                    elif event.code == self.ecodes.KEY_UP:
                        self.move(-1)
                    elif event.code == self.ecodes.KEY_DOWN:
                        self.move(1)
            except BlockingIOError:
                pass
            except Exception:
                self.gamepad = None
        if self.root.winfo_exists():
            self.root.after(50, self.poll_gamepad)


if __name__ == "__main__":
    app_root = tk.Tk()
    AdelainePhotos(app_root)
    app_root.mainloop()
