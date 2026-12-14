#!/usr/bin/env python3
"""Display the most recently retrieved Adelaine photograph."""

from __future__ import annotations

import subprocess
import tkinter as tk
from pathlib import Path

STORE = Path.home() / "adelaine-images"
HOST = "root@10.0.0.241"
KEY = Path.home() / ".ssh" / "id_ed25519"
KNOWN_LATEST = STORE / "633.jpg"


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(args), text=True, capture_output=True, timeout=15, check=False
    )


def latest_local() -> Path | None:
    """Return the newest stored image, preferring the current 633.jpg frame."""
    if KNOWN_LATEST.is_file():
        return KNOWN_LATEST
    images = sorted(
        (p for p in STORE.glob("*.jpg") if p.is_file()),
        key=lambda p: int(p.stem) if p.stem.isdigit() else -1,
        reverse=True,
    )
    return images[0] if images else None


class AdelainePhotos:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Adelaine Photos")
        self.root.attributes("-fullscreen", True)
        self.root.configure(bg="black")
        self.root.bind("<a>", lambda _event: root.destroy())
        self.root.bind("<Escape>", lambda _event: root.destroy())
        self.root.bind("<b>", lambda _event: self.show_latest())
        self.root.bind("<s>", lambda _event: self.retrieve_latest())
        self.root.bind("<Return>", lambda _event: self.show_latest())

        self.photo: tk.PhotoImage | None = None
        self.current_path: Path | None = None
        self.viewer = tk.Label(root, bg="black")
        self.viewer.pack(fill="both", expand=True)
        self.status = tk.Label(
            root, text="Loading latest image…", bg="black", fg="#b8c7d9",
            anchor="w", font=("TkDefaultFont", 12),
        )
        self.status.pack(fill="x", padx=8, pady=4)
        self.root.update_idletasks()
        self.show_latest()
        self.attach_gamepad()

    def show_latest(self, path: Path | None = None) -> None:
        path = path or latest_local()
        if path is None:
            self.status.config(text="No retrieved image · Start retrieves latest")
            self.viewer.config(image="")
            return

        width = max(1, self.viewer.winfo_width())
        height = max(1, self.viewer.winfo_height())
        ppm = STORE / ".adelaine-view.ppm"
        proc = subprocess.run(
            [
                "ffmpeg", "-v", "error", "-y", "-i", str(path),
                "-vf", f"scale={width}:{height}:force_original_aspect_ratio=decrease",
                "-frames:v", "1", str(ppm),
            ], capture_output=True, text=True, timeout=10, check=False,
        )
        if proc.returncode != 0 or not ppm.exists():
            self.status.config(text=f"Cannot render {path.name}")
            return
        self.photo = tk.PhotoImage(file=str(ppm))
        self.current_path = path
        self.viewer.config(image=self.photo)
        self.status.config(text=f"{path.name} · A exit · Start retrieve")

    def retrieve_latest(self) -> None:
        latest = run(
            "ssh", "-i", str(KEY), "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
            HOST, "cat /var/lib/adelaine/latest_id",
        )
        image_id = latest.stdout.strip()
        if latest.returncode != 0 or not image_id.isdigit():
            self.status.config(text=f"SSH failed: {(latest.stderr or 'no latest id').strip()[:70]}")
            return
        STORE.mkdir(parents=True, exist_ok=True)
        destination = STORE / f"{image_id}.jpg"
        copied = run(
            "scp", "-q", "-i", str(KEY), "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
            f"{HOST}:/var/lib/adelaine/images/{image_id}.jpg", str(destination),
        )
        if copied.returncode != 0:
            self.status.config(text=f"SCP failed: {(copied.stderr or 'copy failed').strip()[:70]}")
            return
        self.status.config(text=f"Retrieved {destination.name} over SSH")
        self.show_latest(destination)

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
                    if event.code == 304:      # B: show current image
                        self.show_latest()
                    elif event.code == 305:    # A: exit
                        self.root.destroy()
                    elif event.code == 315:    # Start: retrieve latest
                        self.retrieve_latest()
                    # D-pad cycling is intentionally reserved for the next pass.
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
