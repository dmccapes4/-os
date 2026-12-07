"""Audio & Local RTX-3060 LLM engine:
- TTL (libespeak-ng.so.1 via ctypes, matching REALITY_USER_MANUAL/tools/ttl_espeak.py)
- ElevenLabs narration (eleven_multilingual_v2, cached 48kHz WAV, never logs API key)
- Local Ollama phonetic & shape analyzer (qwen3:8b / llama3.2:3b on RTX-3060)
- PipeWire / ALSA microphone recorder + faster-whisper local STT
- Non-blocking WAV audio player
"""

from __future__ import annotations

import ctypes
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import signal
import struct
import subprocess
import threading
import time
import urllib.request
from typing import Any
import wave
import requests

EDITOR_DIR = Path(__file__).resolve().parent
DATA_DIR = EDITOR_DIR / "data"
AUDIO_TTL_DIR = DATA_DIR / "audio_ttl"
AUDIO_ELEVEN_DIR = DATA_DIR / "audio_eleven"
AUDIO_MIC_DIR = DATA_DIR / "audio_mic"

ELEVEN_ENV_PATHS = (
    Path("/home/dylanmccapes/dev/star_learning/ant_explorer/tools/secrets/elevenlabs.env"),
    Path("/home/dylanmccapes/dev/REALITY_USER_MANUAL/.env"),
)
ELEVEN_VOICE_ID = "XrExE9yKIg1WjnnlVkGX"  # Matilda (multilingual v2 — clear Greek + English)
ELEVEN_MODEL_ID = "eleven_multilingual_v2"

OLLAMA_CHAT_URL = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/") + "/api/chat"
OLLAMA_MODELS = ("qwen3:8b", "llama3.2:3b")

# ─── TTL (libespeak-ng.so.1 via ctypes) ───────────────────────────────────────

_ESPEAK_LOCK = threading.Lock()
_ESPEAK_DATA = "/usr/lib/x86_64-linux-gnu/espeak-ng-data"
_ESPEAK_CHUNKS: list[bytes] = []
_ESPEAK_RATE_HZ = 22050

_ESPEAK_CB_TYPE = ctypes.CFUNCTYPE(
    ctypes.c_int,
    ctypes.POINTER(ctypes.c_short),
    ctypes.c_int,
    ctypes.c_void_p,
)


def _espeak_cb(wav_ptr, num_samples, _events) -> int:
    if num_samples > 0 and wav_ptr:
        _ESPEAK_CHUNKS.append(ctypes.string_at(wav_ptr, num_samples * 2))
    return 0


_ESPEAK_CB_REF = _ESPEAK_CB_TYPE(_espeak_cb)
_ESPEAK_LIB: ctypes.CDLL | None = None


def _get_espeak_lib() -> ctypes.CDLL:
    global _ESPEAK_LIB
    if _ESPEAK_LIB is None:
        lib = ctypes.CDLL("libespeak-ng.so.1")
        lib.espeak_Initialize.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        lib.espeak_Initialize.restype = ctypes.c_int
        lib.espeak_SetVoiceByName.argtypes = [ctypes.c_char_p]
        lib.espeak_SetParameter.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
        lib.espeak_Synth.argtypes = [
            ctypes.c_void_p,
            ctypes.c_size_t,
            ctypes.c_uint,
            ctypes.c_int,
            ctypes.c_uint,
            ctypes.c_uint,
            ctypes.POINTER(ctypes.c_uint),
            ctypes.c_void_p,
        ]
        lib.espeak_SetSynthCallback.argtypes = [_ESPEAK_CB_TYPE]
        lib.espeak_Synchronize.restype = ctypes.c_int
        lib.espeak_Terminate.restype = ctypes.c_int
        _ESPEAK_LIB = lib
    return _ESPEAK_LIB


def _pcm_to_wav_bytes(pcm: bytes, rate_hz: int) -> bytes:
    bio = io.BytesIO()
    with wave.open(bio, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate_hz)
        w.writeframes(pcm if pcm else struct.pack("<h", 0))
    return bio.getvalue()


def synthesize_ttl(speakable_text: str, greek_surface: str = "", dest: Path | None = None) -> Path:
    """Synthesize TTL (espeak-ng) WAV: speaks Ancient Greek phoneme voice (grc/el) + English phonetic cue."""
    AUDIO_TTL_DIR.mkdir(parents=True, exist_ok=True)
    key_str = f"{greek_surface}|{speakable_text}"
    digest = hashlib.sha256(key_str.encode("utf-8")).hexdigest()[:16]
    out_path = dest or (AUDIO_TTL_DIR / f"ttl_{digest}.wav")
    if out_path.exists() and out_path.stat().st_size > 400:
        return out_path

    with _ESPEAK_LOCK:
        lib = _get_espeak_lib()
        all_pcm: list[bytes] = []
        rate_hz = 22050

        # Pass 1: Speak the raw Greek letters/shape using espeak-ng's Ancient Greek ('grc') voice!
        if greek_surface.strip():
            _ESPEAK_CHUNKS.clear()
            r = lib.espeak_Initialize(1, 0, _ESPEAK_DATA.encode(), 0)
            if r > 0:
                rate_hz = r
            lib.espeak_SetSynthCallback(_ESPEAK_CB_REF)
            if lib.espeak_SetVoiceByName(b"grc") != 0:
                lib.espeak_SetVoiceByName(b"el")
            lib.espeak_SetParameter(1, 118, 0)  # RATE slower so syllables & breaths are crisp
            lib.espeak_SetParameter(3, 34, 0)   # PITCH
            lib.espeak_SetParameter(2, 92, 0)   # VOLUME
            raw_gr = greek_surface.encode("utf-8") + b"\x00"
            lib.espeak_Synth(raw_gr, len(raw_gr), 0, 0, 0, 1, None, None)
            lib.espeak_Synchronize()
            lib.espeak_Terminate()
            all_pcm.append(b"".join(_ESPEAK_CHUNKS))
            # 220ms pause between Greek phoneme pass and phonetic breakdown pass
            all_pcm.append(b"\x00\x00" * int(rate_hz * 0.22))

        # Pass 2: Speak the LLM phonetic breakdown using TTL 'en-us' voice
        if speakable_text.strip():
            _ESPEAK_CHUNKS.clear()
            r = lib.espeak_Initialize(1, 0, _ESPEAK_DATA.encode(), 0)
            if r > 0:
                rate_hz = r
            lib.espeak_SetSynthCallback(_ESPEAK_CB_REF)
            lib.espeak_SetVoiceByName(b"en-us")
            lib.espeak_SetParameter(1, 132, 0)
            lib.espeak_SetParameter(3, 30, 0)
            lib.espeak_SetParameter(4, 14, 0)
            lib.espeak_SetParameter(2, 88, 0)
            raw_en = speakable_text.encode("utf-8") + b"\x00"
            lib.espeak_Synth(raw_en, len(raw_en), 0, 0, 0, 1, None, None)
            lib.espeak_Synchronize()
            lib.espeak_Terminate()
            all_pcm.append(b"".join(_ESPEAK_CHUNKS))

        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(_pcm_to_wav_bytes(b"".join(all_pcm), rate_hz))
    return out_path


# ─── ElevenLabs Proper Narration ──────────────────────────────────────────────

def load_elevenlabs_key() -> str:
    env_val = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if env_val:
        return env_val
    for p in ELEVEN_ENV_PATHS:
        if p.is_file():
            for line in p.read_text(encoding="utf-8").splitlines():
                s = line.strip()
                if s.startswith("ELEVENLABS_API_KEY="):
                    return s.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def synthesize_elevenlabs(
    narration_text: str,
    dest: Path | None = None,
    voice_id: str = ELEVEN_VOICE_ID,
    speed: float = 0.90,
) -> Path:
    """Generate 48 kHz mono WAV via ElevenLabs eleven_multilingual_v2, cached on disk."""
    AUDIO_ELEVEN_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(f"{voice_id}|{speed}|{narration_text}".encode("utf-8")).hexdigest()[:16]
    out_wav = dest or (AUDIO_ELEVEN_DIR / f"eleven_{digest}.wav")
    if out_wav.exists() and out_wav.stat().st_size > 2000:
        return out_wav

    key = load_elevenlabs_key()
    if not key:
        raise RuntimeError("ELEVENLABS_API_KEY not found in environment or star_learning/REALITY_USER_MANUAL .env")

    payload = {
        "text": narration_text,
        "model_id": ELEVEN_MODEL_ID,
        "voice_settings": {
            "stability": 0.52,
            "similarity_boost": 0.78,
            "style": 0.14,
            "use_speaker_boost": True,
            "speed": speed,
        },
    }
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_128"
    resp = requests.post(
        url,
        headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
        json=payload,
        timeout=75,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"ElevenLabs HTTP {resp.status_code}: {resp.text[:180]}")

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    tmp_mp3 = out_wav.with_suffix(".mp3")
    tmp_mp3.write_bytes(resp.content)
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(tmp_mp3), "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(out_wav)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    tmp_mp3.unlink(missing_ok=True)
    return out_wav


# ─── Local Ollama Phonetics & Transcript Analyzer (RTX-3060) ──────────────────

def _call_ollama_json(system_prompt: str, user_prompt: str, timeout_sec: float = 55.0) -> dict[str, Any]:
    last_err: Exception | None = None
    for model in OLLAMA_MODELS:
        payload: dict[str, Any] = {
            "model": model,
            "format": "json",
            "stream": False,
            "keep_alive": "30m",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if model.startswith("qwen3"):
            payload["think"] = False
        try:
            req = urllib.request.Request(
                OLLAMA_CHAT_URL,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=timeout_sec) as r:
                body = json.loads(r.read().decode("utf-8"))
            raw_content = body.get("message", {}).get("content", "{}")
            parsed = json.loads(raw_content)
            if isinstance(parsed, dict):
                parsed["_model"] = model
                return parsed
        except Exception as exc:
            last_err = exc
            continue
    raise RuntimeError(f"Ollama call failed across {OLLAMA_MODELS}: {last_err}")


def analyze_greek_shape_ollama(target: str, unit_kind: str = "word", morph_hint: str = "") -> dict[str, Any]:
    """Break down ANY Greek word, invented shape, or single character via local RTX-3060 model."""
    sys_prompt = (
        "You are an Ancient (5th-c. BCE Attic) and 1st-c. Koine Greek phonetics and morphology tutor. "
        "The input may be a real Greek word, a single polytonic character, or an invented phonetic shape "
        "(the learner studies by visual/sound shapes and associations, so NEVER reject non-words). "
        "If an authoritative MorphGNT citation is supplied, strictly follow its gender, part of speech, and gloss. "
        "Return strict JSON with keys:\n"
        '  "syllables": list of Greek syllable strings (e.g. ["λό", "γος"]),\n'
        '  "phonetic_ancient": reconstructed Attic pronunciation with pitch contour note (e.g. "LÓ-gos (rising fifth on ló)"),\n'
        '  "phonetic_koine": 1st-c. CE Koine pronunciation (e.g. "LÓ-ghos"),\n'
        '  "ipa": IPA transcription (e.g. "/ˈlo.ɡos/"),\n'
        '  "ttl_speakable": plain English syllable respelling optimized for eSpeak TTS (e.g. "loh gohss"),\n'
        '  "diacritic_breakdown": concise explanation of every breathing, accent, diaeresis, or iota subscript present,\n'
        '  "grammar_ancient_koine": grammatical/morphological role of this ending/shape in Ancient vs Koine Greek (or shape association if coined).'
    )
    user_prompt = f"Analyze Greek {unit_kind}: {target}" + (f"\nAuthoritative MorphGNT: {morph_hint}" if morph_hint else "")
    try:
        data = _call_ollama_json(sys_prompt, user_prompt)
    except Exception as exc:
        data = {
            "syllables": [target],
            "phonetic_ancient": target,
            "phonetic_koine": target,
            "ipa": "",
            "ttl_speakable": target,
            "diacritic_breakdown": f"Local Ollama offline ({exc})",
            "grammar_ancient_koine": "",
            "_model": "fallback",
        }
    return {
        "syllables": data.get("syllables") if isinstance(data.get("syllables"), list) else [target],
        "phonetic_ancient": str(data.get("phonetic_ancient", target)),
        "phonetic_koine": str(data.get("phonetic_koine", target)),
        "ipa": str(data.get("ipa", "")),
        "ttl_speakable": str(data.get("ttl_speakable", target)),
        "diacritic_breakdown": str(data.get("diacritic_breakdown", "")),
        "grammar_ancient_koine": str(data.get("grammar_ancient_koine", "")),
        "model": str(data.get("_model", "qwen3:8b")),
    }


def analyze_spoken_transcript_ollama(transcript: str) -> dict[str, Any]:
    """Convert a spoken microphone transcript (English sound, transliteration, or meaning query)
    into polytonic Greek candidate spellings + diacritic variations.
    """
    sys_prompt = (
        "The user spoke into a microphone looking for Ancient/Koine Greek spellings and closest words. "
        "Their transcript may be a phonetic pronunciation attempt (like 'logos', 'agape', 'arche', 'hubris', 'charis') "
        "or an English meaning/phrase (like 'in the beginning', 'grace', 'authority'). "
        "Return strict JSON with keys:\n"
        '  "phonetic_greek_spellings": list of 2 to 5 polytonic Greek spellings matching the SOUND (with breathings/accents),\n'
        '  "semantic_greek_lemmas": list of 2 to 5 polytonic Greek dictionary headwords matching the MEANING or SOUND,\n'
        '  "variations_note": short explanation of how smooth/rough breathing, vowel length (ο/ω, ε/η), and cadence distinguish the candidates,\n'
        '  "ttl_speakable": plain English phonetic guide for the primary Greek candidate.'
    )
    data = _call_ollama_json(sys_prompt, f"Spoken microphone transcript: {transcript!r}")
    phon = [str(x) for x in data.get("phonetic_greek_spellings", []) if str(x).strip()]
    sem = [str(x) for x in data.get("semantic_greek_lemmas", []) if str(x).strip()]
    return {
        "phonetic_greek_spellings": phon,
        "semantic_greek_lemmas": sem,
        "variations_note": str(data.get("variations_note", "")),
        "ttl_speakable": str(data.get("ttl_speakable", transcript)),
        "model": str(data.get("_model", "qwen3:8b")),
    }


# ─── Microphone Recorder & Local Whisper STT ──────────────────────────────────

_WHISPER_MODEL = None
_WHISPER_LOCK = threading.Lock()


def transcribe_wav_local(wav_path: Path) -> str:
    """Transcribe recorded 16kHz WAV locally via faster_whisper."""
    global _WHISPER_MODEL
    from faster_whisper import WhisperModel

    with _WHISPER_LOCK:
        if _WHISPER_MODEL is None:
            try:
                _WHISPER_MODEL = WhisperModel("small.en", device="cpu", compute_type="int8", local_files_only=True)
            except Exception:
                _WHISPER_MODEL = WhisperModel("tiny.en", device="cpu", compute_type="int8", local_files_only=True)
        segments, _ = _WHISPER_MODEL.transcribe(str(wav_path), beam_size=3, vad_filter=True)
        text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
    return text


class MicRecorder:
    """Non-blocking PipeWire / ALSA 16kHz mono WAV microphone recorder."""

    def __init__(self) -> None:
        self._proc: subprocess.Popen | None = None
        self.current_wav: Path | None = None
        self.started_at: float = 0.0

    @property
    def is_recording(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def elapsed_sec(self) -> float:
        if not self.is_recording:
            return 0.0
        return max(0.0, time.time() - self.started_at)

    def start(self) -> Path:
        if self.is_recording:
            return self.current_wav  # type: ignore[return-value]
        AUDIO_MIC_DIR.mkdir(parents=True, exist_ok=True)
        ts = time.strftime("%Y%m%d_%H%M%S")
        out = AUDIO_MIC_DIR / f"mic_{ts}.wav"
        if shutil.which("pw-record"):
            cmd = ["pw-record", "--rate", "16000", "--channels", "1", "--format", "s16", str(out)]
        elif shutil.which("arecord"):
            cmd = ["arecord", "-f", "S16_LE", "-r", "16000", "-c", "1", str(out)]
        else:
            raise RuntimeError("Neither pw-record nor arecord found on PATH")
        self._proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.current_wav = out
        self.started_at = time.time()
        return out

    def stop(self) -> Path | None:
        if self._proc is None:
            return None
        out = self.current_wav
        if self._proc.poll() is None:
            self._proc.send_signal(signal.SIGINT)
            try:
                self._proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                self._proc.terminate()
        self._proc = None
        return out


# ─── Non-Blocking Audio Player ────────────────────────────────────────────────

class AudioPlayer:
    """Plays WAV files cleanly via PipeWire paplay / ffplay without blocking Pygame."""

    def __init__(self) -> None:
        self._proc: subprocess.Popen | None = None
        self.playing_path: Path | None = None

    def stop(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None
        self.playing_path = None

    def play(self, wav_path: Path | str | None) -> bool:
        if not wav_path:
            return False
        p = Path(wav_path)
        if not p.exists():
            return False
        self.stop()
        if shutil.which("paplay"):
            cmd = ["paplay", str(p)]
        elif shutil.which("ffplay"):
            cmd = ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", str(p)]
        else:
            return False
        self._proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.playing_path = p
        return True

    def is_playing(self) -> bool:
        return self._proc is not None and self._proc.poll() is None
