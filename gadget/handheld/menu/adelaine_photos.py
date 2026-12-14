#!/usr/bin/env python3
"""Display the most recently retrieved Adelaine photograph."""

from __future__ import annotations

import subprocess
import select
import threading
import tkinter as tk
from pathlib import Path

STORE = Path.home() / "adelaine-images"
HOST = "root@10.0.0.241"
KEY = Path.home() / ".ssh" / "id_ed25519"
MONITOR_MS = 60_000


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(args), text=True, capture_output=True, timeout=15, check=False
    )


def retrieve_file(remote: str, destination: Path) -> subprocess.CompletedProcess[bytes]:
    """Copy a binary file over SSH without requiring an SFTP subsystem."""
    tmp = destination.with_name(f".{destination.name}.tmp")
    try:
        proc = subprocess.run(
            [
                "ssh", "-i", str(KEY), "-o", "BatchMode=yes",
                "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=5",
                HOST, "cat", remote,
            ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15, check=False,
        )
        if proc.returncode == 0 and proc.stdout:
            tmp.write_bytes(proc.stdout)
            tmp.replace(destination)
        return proc
    except OSError as exc:
        return subprocess.CompletedProcess([], 1, b"", str(exc).encode())
    finally:
        tmp.unlink(missing_ok=True)


def latest_local() -> Path | None:
    """Return the newest numerically named JPEG already stored on Gadget."""
    images = sorted(
        (p for p in STORE.glob("*.jpg") if p.is_file()),
        key=lambda p: int(p.stem) if p.stem.isdigit() else -1,
        reverse=True,
    )
    return images[0] if images else None


def local_images() -> list[Path]:
    STORE.mkdir(parents=True, exist_ok=True)
    return sorted(
        (p for p in STORE.glob("*.jpg") if p.is_file()),
        key=lambda p: int(p.stem) if p.stem.isdigit() else -1,
        reverse=True,
    )


def ppm_mean(ppm: Path) -> float | None:
    """Return mean RGB brightness for an ffmpeg P6 PPM, if readable."""
    try:
        raw = ppm.read_bytes()
        header_end = raw.find(b"\n255\n")
        if not raw.startswith(b"P6\n") or header_end < 0:
            return None
        pixels = raw[header_end + len(b"\n255\n"):]
        return sum(pixels) / len(pixels) if pixels else None
    except OSError:
        return None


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
        self.root.bind("<Tab>", lambda _event: self.toggle_monitor())

        self.photo: tk.PhotoImage | None = None
        self.current_path: Path | None = None
        self.monitoring = True
        self.busy = False
        self.viewer = tk.Label(
            root, bg="black", fg="#ffcc66", font=("TkDefaultFont", 18),
            justify="center", wraplength=600,
        )
        self.viewer.pack(fill="both", expand=True)
        self.status = tk.Label(
            root, text="Loading latest image…", bg="black", fg="#b8c7d9",
            anchor="w", font=("TkDefaultFont", 12),
        )
        self.status.pack(fill="x", padx=8, pady=4)
        self.root.update_idletasks()
        # Fullscreen geometry is not reliable until Tk has entered its event
        # loop.  Rendering before that can produce a 1x1 black PPM.
        self.root.after(250, self.show_latest)
        self.root.after(1_000, self.monitor_latest)
        self.attach_gamepad()

    def show_error(self, message: str) -> None:
        self.photo = None
        self.viewer.config(image="", text=f"Adelaine Photos\n\n{message}")
        self.status.config(text=message)

    def show_latest(self, path: Path | None = None) -> None:
        path = path or latest_local()
        if path is None:
            self.show_error(f"No JPEG found in {STORE}\nPress Start to retrieve one")
            return
        if not path.is_file():
            self.show_error(f"Missing image: {path}")
            return

        width = self.viewer.winfo_width()
        height = self.viewer.winfo_height()
        if width < 16 or height < 16:
            width = max(640, self.root.winfo_screenwidth())
            height = max(400, self.root.winfo_screenheight() - 32)
        ppm = STORE / ".adelaine-view.ppm"
        try:
            proc = subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-y", "-i", str(path),
                    "-vf", f"scale={width}:{height}:force_original_aspect_ratio=decrease",
                    "-frames:v", "1", str(ppm),
                ], capture_output=True, text=True, timeout=10, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            self.show_error(f"ffmpeg failed: {exc}")
            return
        if proc.returncode != 0 or not ppm.exists():
            detail = (proc.stderr or "no ffmpeg diagnostic").strip().replace("\n", " ")
            self.show_error(f"Cannot render {path.name}\n{detail[:220]}")
            return
        try:
            self.photo = tk.PhotoImage(file=str(ppm))
        except tk.TclError as exc:
            self.show_error(f"Tk could not open {ppm.name}: {exc}")
            return
        mean = ppm_mean(ppm)
        if mean is not None and mean < 8:
            self.show_error(
                f"Camera frame is nearly black: {path.name}\n"
                f"mean brightness {mean:.1f}/255 · check Adelaine camera/lighting"
            )
            return
        self.current_path = path
        self.viewer.config(image=self.photo, text="")
        self.status.config(text=f"{path.name} · A exit · Select monitor · L/R cycle")

    def toggle_monitor(self) -> None:
        self.monitoring = not self.monitoring
        state = "on" if self.monitoring else "paused"
        current = self.current_path.name if self.current_path else "no image"
        self.status.config(text=f"Monitor {state} · {current}")

    def cycle_image(self, delta: int) -> None:
        images = local_images()
        if not images:
            self.show_error(f"No JPEG found in {STORE}\nPress Start to retrieve one")
            return
        current = self.current_path
        try:
            index = images.index(current) if current else 0
        except ValueError:
            index = 0
        path = images[(index + delta) % len(images)]
        self.show_latest(path)
        state = "monitoring" if self.monitoring else "monitor paused"
        self.status.config(text=f"{path.name} · {state} · Left/Right cycle")

    def latest_id(self) -> str | None:
        latest = run(
            "ssh", "-i", str(KEY), "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
            HOST, "cat /var/lib/adelaine/latest_id",
        )
        image_id = latest.stdout.strip()
        if latest.returncode != 0 or not image_id.isdigit():
            return None
        return image_id

    def _retrieve_worker(self, requested_id: str | None, quiet: bool, current_name: str | None) -> None:
        try:
            image_id = requested_id or self.latest_id()
            if image_id is None:
                result: tuple[Path | None, str, bool] = (None, "SSH failed: no latest id", quiet)
            else:
                STORE.mkdir(parents=True, exist_ok=True)
                destination = STORE / f"{image_id}.jpg"
                if quiet and destination.is_file() and destination.name == current_name:
                    result = (None, f"Monitoring Adelaine · {destination.name}", quiet)
                else:
                    copied = retrieve_file(f"/var/lib/adelaine/images/{image_id}.jpg", destination)
                    if copied.returncode != 0:
                        detail = copied.stderr.decode(errors="replace").strip() or "copy failed"
                        result = (None, f"SSH copy failed: {detail[:70]}", quiet)
                    else:
                        result = (destination, "", quiet)
        except Exception as exc:  # keep a monitor failure from killing the UI
            result = (None, f"Monitor error: {exc}", quiet)
        self.root.after(0, lambda: self._finish_retrieve(*result))

    def _finish_retrieve(self, path: Path | None, message: str, quiet: bool) -> None:
        self.busy = False
        if path is not None:
            self.show_latest(path)
            if quiet:
                self.status.config(text=f"Monitoring Adelaine · {path.name}")
            else:
                self.status.config(text=f"Retrieved {path.name} over SSH")
        elif message:
            self.status.config(text=message)

    def retrieve_latest(self, image_id: str | None = None, quiet: bool = False) -> None:
        if self.busy:
            return
        self.busy = True
        self.status.config(text="Monitoring Adelaine…" if quiet else "Retrieving latest…")
        current_name = self.current_path.name if self.current_path else None
        threading.Thread(
            target=self._retrieve_worker,
            args=(image_id, quiet, current_name),
            daemon=True,
        ).start()

    def monitor_latest(self) -> None:
        """Poll the camera's monotonically increasing ID without a photo list."""
        if not self.monitoring:
            if self.root.winfo_exists():
                self.root.after(MONITOR_MS, self.monitor_latest)
            return
        self.retrieve_latest(quiet=True)
        if self.root.winfo_exists():
            self.root.after(MONITOR_MS, self.monitor_latest)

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
                ready, _, _ = select.select([self.gamepad.fd], [], [], 0)
                if not ready:
                    raise BlockingIOError
                for event in self.gamepad.read():
                    if event.type == self.ecodes.EV_KEY and event.value == 1:
                        if event.code == 304:    # B / BTN_SOUTH: show current image
                            self.show_latest()
                        elif event.code == 305:  # A / BTN_EAST: exit
                            self.root.destroy()
                        elif event.code == 315:  # Start: retrieve latest
                            self.retrieve_latest()
                        elif event.code == 314:  # Select: toggle monitor
                            self.toggle_monitor()
                    elif event.type == self.ecodes.EV_ABS:
                        # RetroFlag's D-pad is ABS_HAT0X (code 16), not
                        # KEY_LEFT/KEY_RIGHT keyboard events.
                        if event.code == 16 and event.value == -1:
                            self.cycle_image(1)   # left: older stored frame
                        elif event.code == 16 and event.value == 1:
                            self.cycle_image(-1)  # right: newer stored frame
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
