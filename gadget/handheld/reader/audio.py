"""Audio playback for Koine Reader: cached ElevenLabs v3 clips, clause slices, & espeak-ng fallback."""

from __future__ import annotations

import hashlib
from pathlib import Path
import shutil
import subprocess
import threading
import unicodedata


class KoineAudioPlayer:
    """Non-blocking audio player targeting ALSA plughw:0,0 on GPi Case 2W."""

    def __init__(self, audio_dir: Path = Path("/var/lib/gpi-reader/audio")) -> None:
        self.audio_dir = audio_dir
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[bytes] | None = None
        self._gen: int = 0
        self.last_source: str = "Ready"

    def stop(self) -> None:
        with self._lock:
            self._gen += 1
            proc = self._proc
            self._proc = None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=1.0)
            except Exception:
                try:
                    proc.kill()
                    proc.wait(timeout=0.5)
                except Exception:
                    pass

    @staticmethod
    def clip_digest(text: str) -> str:
        norm = unicodedata.normalize("NFC", text.strip())
        return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]

    def cached_clip_for(self, greek_text: str, lemma: str = "") -> Path | None:
        if not self.audio_dir.is_dir():
            return None
        candidates: list[str] = []
        for raw in (greek_text, lemma):
            exact = unicodedata.normalize("NFC", raw.strip())
            stripped = unicodedata.normalize("NFC", raw.strip().strip(".,;··!?'\"()[]«»⸀⸁⸂⸃—"))
            lower_s = unicodedata.normalize("NFC", stripped.lower())
            for norm in (exact, stripped, lower_s):
                if norm:
                    if len(norm) <= 48 and "/" not in norm and "\0" not in norm:
                        candidates.append(norm)
                    candidates.append(self.clip_digest(norm))
        for stem in dict.fromkeys(candidates):
            for ext in (".mp3", ".ogg", ".wav"):
                p = self.audio_dir / f"{stem}{ext}"
                if p.is_file():
                    return p
        return None

    def speak(self, greek_text: str, lemma: str = "", prefer_cached: bool = True, voice: str = "grc") -> str:
        """Speak Greek text asynchronously. Returns short English description of source used."""
        clean = unicodedata.normalize("NFC", greek_text.strip())
        if not clean:
            return "Nothing to speak"

        self.stop()
        with self._lock:
            my_gen = self._gen

        clip = self.cached_clip_for(clean, lemma) if prefer_cached else None
        if clip is not None:
            self.last_source = f"ElevenLabs ({clip.name})"
            threading.Thread(target=self._play_file, args=(clip, my_gen), daemon=True).start()
            return self.last_source

        voice_label = "Ancient/Koine (grc)" if voice == "grc" else "Modern/Hellenistic (el)"
        self.last_source = f"Offline TTS · {voice_label}"
        threading.Thread(target=self._play_espeak, args=(clean, voice, my_gen), daemon=True).start()
        return self.last_source

    def speak_slice(self, full_verse_text: str, start_s: float, end_s: float, fallback_text: str = "") -> str:
        """Play a punctuation-bounded clause [start_s, end_s] sliced from the full-verse ElevenLabs MP3."""
        clip = self.cached_clip_for(full_verse_text)
        if clip is None or end_s <= start_s:
            return self.speak(fallback_text or full_verse_text)

        self.stop()
        with self._lock:
            my_gen = self._gen

        pad_start = max(0.0, start_s - 0.03)
        pad_end = end_s + 0.06
        self.last_source = f"ElevenLabs Cadence [{pad_start:.2f}s–{pad_end:.2f}s]"
        threading.Thread(
            target=self._play_file_slice,
            args=(clip, pad_start, pad_end, my_gen),
            daemon=True,
        ).start()
        return self.last_source

    def _run_player(self, cmd: list[str], my_gen: int) -> None:
        with self._lock:
            if my_gen != self._gen:
                return
            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._proc = proc
        try:
            proc.wait(timeout=180)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=1)
        finally:
            with self._lock:
                if self._proc is proc:
                    self._proc = None

    def _play_file(self, clip: Path, my_gen: int) -> None:
        ext = clip.suffix.lower()
        if ext == ".mp3" and shutil.which("mpg123"):
            cmd = ["mpg123", "-q", "-a", "plughw:0,0", str(clip)]
        elif shutil.which("mpv"):
            cmd = ["mpv", "--no-video", "--really-quiet", "--ao=alsa", "--audio-device=alsa/plughw:0,0", str(clip)]
        elif shutil.which("aplay"):
            cmd = ["aplay", "-q", "-D", "plughw:0,0", str(clip)]
        else:
            return
        self._run_player(cmd, my_gen)

    def _play_file_slice(self, clip: Path, start_s: float, end_s: float, my_gen: int) -> None:
        if shutil.which("mpv"):
            cmd = [
                "mpv",
                "--no-video",
                "--really-quiet",
                "--ao=alsa",
                "--audio-device=alsa/plughw:0,0",
                f"--start={start_s:.3f}",
                f"--end={end_s:.3f}",
                str(clip),
            ]
        elif shutil.which("mpg123"):
            # 44100 Hz MPEG-1 Layer III = 1152 samples/frame = 38.28125 frames/sec
            fps = 44100.0 / 1152.0
            k_start = max(0, int(start_s * fps))
            n_frames = max(4, int((end_s - start_s) * fps) + 2)
            cmd = ["mpg123", "-q", "-a", "plughw:0,0", "-k", str(k_start), "-n", str(n_frames), str(clip)]
        else:
            return
        self._run_player(cmd, my_gen)

    def _play_espeak(self, text: str, voice: str, my_gen: int) -> None:
        if not shutil.which("espeak-ng"):
            return
        wav_path = Path(f"/dev/shm/gpi-tts-{my_gen % 4}.wav")
        try:
            res = subprocess.run(
                ["espeak-ng", "-v", voice, "-s", "125", "-w", str(wav_path), text],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                check=False,
            )
            if res.returncode == 0 and wav_path.is_file() and shutil.which("aplay"):
                self._run_player(["aplay", "-q", "-D", "plughw:0,0", str(wav_path)], my_gen)
        except Exception:
            pass
        finally:
            wav_path.unlink(missing_ok=True)
