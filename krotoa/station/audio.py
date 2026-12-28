"""Bounded push-to-talk using Krotoa's existing bottom-microphone mixer route."""
import array
import os
from pathlib import Path
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import wave

from engine import WHISPER, clean

SECONDS = min(120, max(5, int(os.environ.get("KROTOA_SECONDS", "45"))))
ROUTE = "/usr/local/sbin/krotoa-mic-route"


def check(mic=False):
    if not WHISPER.is_file() or not shutil.which("whisper-cli"):
        raise ValueError("Install whisper-cli and " + str(WHISPER))
    if mic and (not shutil.which("arecord") or not Path(ROUTE).is_file()):
        raise ValueError("Install arecord and the Krotoa mic route")


def transcribe(path):
    check()
    with wave.open(str(path), "rb") as source:
        if (source.getnchannels(), source.getframerate(), source.getsampwidth()) != (1, 16000, 2):
            raise ValueError("Need mono 16 kHz 16-bit PCM")
        if not 4800 <= source.getnframes() <= 16000 * SECONDS:
            raise ValueError(f"Clip must be 0.3 to {SECONDS} seconds")
        samples = array.array("h", source.readframes(source.getnframes()))
        if max(map(abs, samples), default=0) < 96:
            raise ValueError("No microphone signal")
    result = subprocess.run(["whisper-cli", "-m", str(WHISPER), "-f", str(path),
                             "-nt", "-np", "-t", "4", "-bo", "1", "-bs", "1", "-l", "en"],
                            text=True, capture_output=True, timeout=240, check=True)
    text = clean(result.stdout).strip()
    if not text:
        raise ValueError("No speech detected")
    return text


def record(stop=None, started=None):
    check(True)
    with tempfile.TemporaryDirectory(prefix="krotoa-mic-") as tmp:
        path = Path(tmp) / "clip.wav"
        process = None
        try:
            subprocess.run([ROUTE, "on"], check=True, timeout=8)
            process = subprocess.Popen(["arecord", "-q", "-D", "plughw:0,1", "-f", "S16_LE",
                                        "-c", "1", "-r", "16000", "-t", "wav", "-d",
                                        str(SECONDS), str(path)], stdin=subprocess.DEVNULL)
            start = time.monotonic()
            if started:
                started(start)
            else:
                print(f"Recording up to {SECONDS}s. Enter to stop.", file=sys.stderr)
            while process.poll() is None:
                if stop is not None:
                    done = stop.wait(0.1)
                else:
                    done = bool(select.select([sys.stdin], [], [], 0.1)[0])
                    if done:
                        sys.stdin.readline()
                if done or time.monotonic() - start > SECONDS + 1:
                    break
        finally:
            try:
                if process and process.poll() is None:
                    process.send_signal(signal.SIGINT)
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
            finally:
                subprocess.run([ROUTE, "off"], check=True, timeout=8)
                if started:
                    started(None)
        if process.returncode not in (0, 1, -signal.SIGINT) or not path.exists():
            raise ValueError("Audio capture failed")
        return transcribe(path)
