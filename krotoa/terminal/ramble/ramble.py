#!/usr/bin/python3
"""Krotoa Ramble — 100% offline voice-to-structured-JSON conversational bucketing app.

Launched via:
    make ramble new [name]
    make ramble [reference]
    make ramble list

Controls inside interactive TUI:
    [Space]     Start microphone recording / Stop, transcribe (whisper.cpp), & send to local Qwen
    [Bksp]      Cancel active recording without transcribing
    [t]         Type a statement, query, or opinion prompt directly
    [n]         Explicitly set or rename the session reference
    [- / +]     Adjust Qwen response Time-To-Live (TTL, 15s..300s)
    [v]         Inspect full live JSON document
    [Esc]       Finalize reference (auto-generated if unnamed), save JSON, & exit cleanly
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import re
import select
import shutil
import signal
import socket
import struct
import subprocess
import sys
import termios
import textwrap
import threading
import time
import tty
import urllib.error
import urllib.request
import wave

WHISPER_BIN = Path(os.environ.get("RAMBLE_WHISPER_BIN", "/usr/local/bin/whisper-cli"))
WHISPER_MODEL = Path(os.environ.get("RAMBLE_WHISPER_MODEL", "/var/lib/krotoa/models/ggml-base.en-q5_1.bin"))
LLAMA_SERVER_BIN = Path(os.environ.get("RAMBLE_LLAMA_SERVER", "/usr/local/bin/llama-server"))
QWEN_MODEL_PRIMARY = Path("/var/lib/krotoa/models/Qwen3-0.6B-Q4_K_M.gguf")
QWEN_MODEL_FALLBACK = Path("/var/lib/krotoa/models/Qwen3-1.7B-Q4_K_M.gguf")
MIC_ROUTE_BIN = Path("/usr/local/sbin/krotoa-mic-route")
ALSA_DEV = os.environ.get("RAMBLE_ALSA_DEV", "plughw:0,1")
DEFAULT_TTL_SEC = 60

STOPWORDS = {
    "a", "an", "and", "are", "about", "all", "also", "am", "as", "at", "be", "been",
    "but", "by", "can", "could", "did", "do", "does", "for", "from", "get", "got",
    "had", "has", "have", "how", "i", "if", "in", "into", "is", "it", "its", "just",
    "like", "make", "me", "my", "need", "new", "no", "not", "now", "of", "on", "or",
    "our", "out", "put", "right", "say", "should", "so", "some", "that", "the",
    "their", "them", "then", "there", "these", "they", "thing", "things", "think",
    "this", "to", "too", "up", "us", "use", "very", "want", "was", "we", "what",
    "when", "where", "which", "who", "why", "will", "with", "would", "you", "your",
}

WHISPER_NOISE_PATTERNS = re.compile(
    r"^\s*(\[.*?\]|\(.*?\)|\*.*?\*|you\.?|thank you\.?|thanks for watching\.?)\s*$",
    re.IGNORECASE,
)


def utc_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def local_stamp() -> str:
    return dt.datetime.now().strftime("%Y%m%d-%H%M")


def slugify(raw: str, max_len: int = 36) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", raw.strip().lower()).strip("-")
    s = re.sub(r"-{2,}", "-", s)
    return s[:max_len].strip("-")


def bucket_slug(raw: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", raw.strip().lower()).strip("_")
    s = re.sub(r"_{2,}", "_", s)
    return (s[:32].strip("_")) or "general"


def resolve_sessions_dir() -> Path:
    env_dir = os.environ.get("RAMBLE_DIR", "").strip()
    if env_dir:
        base = Path(env_dir).expanduser()
    else:
        base = Path.home() / "ramble" / "sessions"
    base.mkdir(parents=True, exist_ok=True)
    return base


def pick_qwen_model() -> Path:
    env_m = os.environ.get("RAMBLE_QWEN_MODEL", "").strip()
    if env_m:
        p = Path(env_m)
        if p.is_file():
            return p
    if QWEN_MODEL_PRIMARY.is_file():
        return QWEN_MODEL_PRIMARY
    return QWEN_MODEL_FALLBACK


def pick_free_port(preferred: int = 11439) -> int:
    for port in (preferred, preferred + 1, preferred + 2, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    return preferred


def set_mic_route(enable: bool) -> None:
    if not MIC_ROUTE_BIN.is_file():
        return
    act = "on" if enable else "off"
    cmd = [str(MIC_ROUTE_BIN), act] if os.geteuid() == 0 else ["sudo", "-n", str(MIC_ROUTE_BIN), act]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=4)


class LocalQwenEngine:
    """Manages a private loopback llama-server process pinned to Cortex-A73 big cores."""

    def __init__(self, model_path: Path) -> None:
        self.model_path = model_path
        self.port = pick_free_port(11439)
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.proc: subprocess.Popen[bytes] | None = None
        self.ready = threading.Event()
        self.failed_msg = ""
        self._stop = False

    def start_async(self) -> None:
        if not LLAMA_SERVER_BIN.is_file() or not self.model_path.is_file():
            self.failed_msg = f"Missing {LLAMA_SERVER_BIN.name} or {self.model_path.name}"
            self.ready.set()
            return

        cmd: list[str] = []
        if shutil.which("taskset"):
            cmd.extend(["taskset", "-c", "4-7"])
        cmd.extend([
            str(LLAMA_SERVER_BIN),
            "-m", str(self.model_path),
            "--host", "127.0.0.1",
            "--port", str(self.port),
            "-np", "1",
            "-t", "4",
            "-c", "2048",
            "--reasoning-budget", "0",
        ])
        self.proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        threading.Thread(target=self._wait_health, name="qwen-health", daemon=True).start()

    def _wait_health(self) -> None:
        deadline = time.monotonic() + 35.0
        while not self._stop and time.monotonic() < deadline:
            if self.proc is not None and self.proc.poll() is not None:
                self.failed_msg = f"llama-server exited ({self.proc.returncode})"
                self.ready.set()
                return
            try:
                with urllib.request.urlopen(f"{self.base_url}/health", timeout=0.6) as resp:
                    if resp.status == 200:
                        self.ready.set()
                        return
            except Exception:
                time.sleep(0.25)
        if not self.ready.is_set():
            self.failed_msg = "llama-server timed out warming up"
            self.ready.set()

    def wait_ready(self, timeout: float = 35.0) -> bool:
        self.ready.wait(timeout=timeout)
        return not bool(self.failed_msg)

    def stop(self) -> None:
        self._stop = True
        if self.proc is not None and self.proc.poll() is None:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=4.0)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
        self.proc = None

    def complete_json(self, messages: list[dict[str, str]], *, max_tokens: int = 200) -> dict:
        if not self.wait_ready():
            raise RuntimeError(self.failed_msg or "Local Qwen unavailable")
        payload = {
            "messages": messages,
            "temperature": 0.15,
            "max_tokens": max_tokens,
            "cache_prompt": True,
        }
        req = urllib.request.Request(
            f"{self.base_url}/v1/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=45.0) as resp:
            raw = json.loads(resp.read().decode("utf-8", errors="replace"))
        content = raw["choices"][0]["message"]["content"]
        content = re.sub(r"^(?:<think>)?[\s\S]*?</think>\s*", "", content).strip()
        content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content, flags=re.IGNORECASE).strip()
        start = content.find("{")
        end = content.rfind("}")
        if start != -1 and end != -1 and end > start:
            candidate = re.sub(r",\s*([\]}])", r"\1", content[start : end + 1])
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                pass
        return {}

    def stream_prose(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.45,
        max_tokens: int = 220,
        on_chunk=None,
    ) -> str:
        if not self.wait_ready():
            raise RuntimeError(self.failed_msg or "Local Qwen unavailable")
        payload = {
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "cache_prompt": True,
            "stream": True,
        }
        req = urllib.request.Request(
            f"{self.base_url}/v1/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
            method="POST",
        )
        pieces: list[str] = []
        with urllib.request.urlopen(req, timeout=60.0) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line.startswith("data:"):
                    continue
                data_s = line[5:].strip()
                if data_s == "[DONE]":
                    break
                try:
                    evt = json.loads(data_s)
                    delta = evt["choices"][0].get("delta", {}).get("content") or ""
                except Exception:
                    delta = ""
                if delta:
                    pieces.append(delta)
                    cleaned_so_far = re.sub(r"^(?:<think>)?[\s\S]*?</think>\s*", "", "".join(pieces)).lstrip()
                    if on_chunk is not None and cleaned_so_far:
                        on_chunk(cleaned_so_far)
        text = "".join(pieces)
        text = re.sub(r"^(?:<think>)?[\s\S]*?</think>\s*", "", text)
        text = re.sub(r"<think>[\s\S]*?</think>", "", text).strip()
        return text


ROUTER_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {
            "type": "string",
            "enum": ["classify", "clarify", "query", "opinion"],
        },
        "session_title": {"type": "string"},
        "explicit_name": {"type": "string"},
        "entries": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "category": {"type": "string"},
                    "category_description": {"type": "string"},
                    "statement": {"type": "string"},
                    "tags": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["category", "category_description", "statement", "tags"],
                "additionalProperties": False,
            },
        },
        "clarification_question": {"type": "string"},
        "search_keywords": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "intent",
        "session_title",
        "explicit_name",
        "entries",
        "clarification_question",
        "search_keywords",
    ],
    "additionalProperties": False,
}


def transcribe_wav(wav_path: Path) -> tuple[str, float]:
    """Run offline whisper-cli with dynamic audio_ctx sized to exact clip length."""
    if not wav_path.is_file():
        return "", 0.0
    try:
        with wave.open(str(wav_path), "rb") as wf:
            nframes = wf.getnframes()
            rate = wf.getframerate() or 16000
            raw = wf.readframes(nframes)
        dur = nframes / float(rate)
        if dur < 0.35 or len(raw) < 1600:
            return "", dur
        samples = struct.unpack(f"<{len(raw)//2}h", raw[: (len(raw) // 2) * 2])
        rms = math.sqrt(sum(x * x for x in samples) / max(1, len(samples)))
        if rms < 45.0:
            return "", dur
    except Exception:
        return "", 0.0

    # 1500 audio_ctx = 30.0s (50 frames/sec). Round up to multiple of 64 for clean conv/pool alignment.
    needed = int(math.ceil((dur * 50.0 + 40.0) / 64.0)) * 64
    audio_ctx = max(128, min(1500, needed))

    cmd: list[str] = []
    if shutil.which("taskset"):
        cmd.extend(["taskset", "-c", "4-7"])
    cmd.extend([
        str(WHISPER_BIN),
        "-m", str(WHISPER_MODEL),
        "-f", str(wav_path),
        "-nt", "-np",
        "-t", "4",
        "-bo", "1",
        "-bs", "1",
        "-ac", str(audio_ctx),
    ])
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    lines = []
    for ln in p.stdout.splitlines():
        s = ln.strip()
        if not s or WHISPER_NOISE_PATTERNS.match(s):
            continue
        s = re.sub(r"\[(?:BLANK_AUDIO|MUSIC|SILENCE|INAUDIBLE)\]", "", s, flags=re.IGNORECASE).strip()
        if s:
            lines.append(s)
    text = " ".join(lines).strip()
    return text, dur


def new_session_doc(explicit_ref: str | None, ttl_sec: int) -> dict:
    now = utc_iso()
    if explicit_ref:
        ref = slugify(explicit_ref) or f"{local_stamp()}-ramble"
        named = True
    else:
        short_hash = hashlib.sha1(f"{now}-{os.getpid()}".encode()).hexdigest()[:4]
        ref = f"draft-{local_stamp()}-{short_hash}"
        named = False
    return {
        "reference": ref,
        "named_explicitly": named,
        "title": explicit_ref.replace("-", " ").title() if explicit_ref else "Untitled Ramble",
        "created_at": now,
        "updated_at": now,
        "response_ttl_sec": ttl_sec,
        "total_items": 0,
        "categories": {},
        "pending_clarification": None,
        "active_responses": [],
        "turn_log": [],
    }


def save_session_atomic(sessions_dir: Path, doc: dict, *, update_latest: bool = True) -> Path:
    doc["updated_at"] = utc_iso()
    doc["total_items"] = sum(len(cat.get("items", [])) for cat in doc.get("categories", {}).values())
    target = sessions_dir / f"{doc['reference']}.json"
    tmp = sessions_dir / f".{doc['reference']}.json.tmp"
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, target)
    if update_latest:
        latest = sessions_dir / "latest.json"
        try:
            if latest.is_symlink() or latest.exists():
                latest.unlink()
            latest.symlink_to(target.name)
        except OSError:
            pass
    return target


def generate_final_reference(sessions_dir: Path, doc: dict) -> str:
    """Generate a coherent timestamped reference if the user never explicitly named the session."""
    stamp = local_stamp()
    tokens: list[str] = []
    title = doc.get("title", "")
    if title and title.lower() not in ("untitled ramble", "new ramble"):
        for w in re.findall(r"[a-z0-9]+", title.lower()):
            if w not in STOPWORDS and len(w) > 2 and w not in tokens:
                tokens.append(w)
    if len(tokens) < 2:
        ranked_cats = sorted(
            doc.get("categories", {}).items(),
            key=lambda kv: len(kv[1].get("items", [])),
            reverse=True,
        )
        for cat_key, _ in ranked_cats[:3]:
            for w in cat_key.split("_"):
                if w and w not in STOPWORDS and w not in tokens:
                    tokens.append(w)
    if tokens:
        slug = "-".join(tokens[:4])[:28].strip("-")
        base = f"{stamp}-{slug}"
    else:
        short_id = hashlib.sha1(doc.get("created_at", stamp).encode()).hexdigest()[:5]
        base = f"{stamp}-ramble-{short_id}"

    candidate = base
    idx = 2
    while (sessions_dir / f"{candidate}.json").exists() and candidate != doc.get("reference"):
        candidate = f"{base}-{idx}"
        idx += 1
    return candidate


def search_buckets(doc: dict, keywords: list[str], raw_query: str) -> list[dict]:
    """Rank bucketed items against search keywords and raw query tokens."""
    cats: dict = doc.get("categories", {})
    if not cats:
        return []

    q_terms = {
        w for w in re.findall(r"[a-z0-9]{2,}", " ".join([raw_query, *keywords]).lower())
        if w not in STOPWORDS
    }

    scored: list[tuple[int, str, dict, str]] = []
    all_rows: list[tuple[int, str, dict, str]] = []
    for cat_key, cat_obj in cats.items():
        desc = cat_obj.get("description", "")
        cat_words = set(re.findall(r"[a-z0-9]{2,}", f"{cat_key.replace('_', ' ')} {desc}".lower()))
        for item in cat_obj.get("items", []):
            stmt = item.get("statement", "")
            tags = item.get("tags", [])
            hay_words = cat_words | set(re.findall(r"[a-z0-9]{2,}", f"{stmt} {' '.join(tags)}".lower()))
            score = 0
            for qt in q_terms:
                if qt in cat_key.lower():
                    score += 5
                if qt in hay_words:
                    score += 3
                elif any(qt in hw or hw in qt for hw in hay_words if len(hw) >= 4):
                    score += 1
            row = (score, cat_key, item, desc)
            all_rows.append(row)
            if score > 0:
                scored.append(row)

    chosen = sorted(scored, key=lambda r: r[0], reverse=True)[:18]
    if not chosen:
        # When vault is compact or query is holistic ("summarize everything"), return recent items across buckets
        chosen = all_rows[-18:]

    return [
        {
            "category": ck,
            "category_description": desc,
            "id": it.get("id", ""),
            "statement": it.get("statement", ""),
            "tags": it.get("tags", []),
            "added_at": it.get("added_at", ""),
        }
        for _, ck, it, desc in chosen
    ]


OPINION_HINT_RE = re.compile(
    r"\b(your opinion|what do you think|how do you feel|do you think|your take|critique|"
    r"good idea|bad idea|honest|candid|rate this|poke holes|devil'?s advocate|thoughts on)\b",
    re.IGNORECASE,
)
QUERY_HINT_RE = re.compile(
    r"^(what|which|where|when|who|how many|list|show|find|search|summarize|recap|tell me|give me|report)\b|\?$",
    re.IGNORECASE,
)
NAME_CMD_RE = re.compile(
    r"^(?:name|call|rename|title)\s+(?:this\s+)?(?:ramble|session|file|project)\s+([a-zA-Z0-9 _-]+?)[\.\!\?]?$",
    re.IGNORECASE,
)
VAGUE_WORDS = {
    "put", "move", "add", "set", "change", "fix", "do", "file", "bucket", "keep", "place",
    "that", "this", "it", "those", "them", "other", "one", "thing", "stuff", "something",
    "in", "into", "on", "to", "next", "under", "with", "there", "here", "beside", "near",
    "the", "a", "an", "also", "too", "please",
}


def is_purely_vague_fragment(text: str) -> bool:
    words = re.findall(r"[a-z0-9]+", text.lower())
    if not words or len(words) > 10:
        return False
    concrete = [w for w in words if w not in VAGUE_WORDS]
    return len(concrete) == 0


def process_utterance(
    doc: dict,
    transcript: str,
    engine: LocalQwenEngine,
    live_cards: list[dict],
    sessions_dir: Path,
    on_ui_refresh=None,
) -> None:
    """Route transcript via local Qwen into classify / clarify / query / opinion and update live_cards."""
    now_mono = time.monotonic()
    ttl_sec = int(doc.get("response_ttl_sec", DEFAULT_TTL_SEC))

    # Direct explicit naming phrase shortcut
    m_name = NAME_CMD_RE.match(transcript.strip())
    if m_name:
        old_path = sessions_dir / f"{doc['reference']}.json"
        new_slug = slugify(m_name.group(1))
        if new_slug:
            doc["reference"] = new_slug
            doc["named_explicitly"] = True
            doc["title"] = m_name.group(1).strip().title()
            save_session_atomic(sessions_dir, doc)
            if old_path.exists() and old_path.stem != new_slug:
                try:
                    old_path.unlink()
                except OSError:
                    pass
            msg = f"PROC · SESSION REFERENCE SET -> {new_slug}.json"
            live_cards.append({
                "mode": "PROCEDURAL",
                "user": transcript,
                "text": msg,
                "created_mono": now_mono,
                "ttl_sec": ttl_sec,
            })
            return

    # Build compact bucket directory for prompt context
    cat_index = {
        ck: {
            "description": cv.get("description", ""),
            "item_count": len(cv.get("items", [])),
            "sample_items": [it.get("statement", "") for it in cv.get("items", [])[-2:]],
        }
        for ck, cv in doc.get("categories", {}).items()
    }

    # Include only UNEXPIRED recent responses in conversational context (respecting TTL!)
    unexpired_turns = [
        {"user": c["user"], "mode": c["mode"], "assistant": c["text"][:220]}
        for c in live_cards
        if (now_mono - c["created_mono"]) < c["ttl_sec"]
    ][-3:]

    pending = doc.get("pending_clarification")
    effective_input = transcript

    router_sys = (
        "Organize spoken ramble notes into specific topical JSON category buckets. "
        "Reply ONLY with raw JSON matching this structure:\n"
        '{"intent":"classify","session_title":"Field Rig Design",'
        '"entries":[{"category":"cooling_airflow","category_description":"Enclosure thermal & fan design","statement":"Install a 40mm exhaust fan near the top vent.","tags":["fan","thermal"]}],'
        '"clarification_question":"","search_keywords":[]}\n'
        "Rules:\n"
        "- intent='classify': For statements, requirements, ideas, or facts. NEVER use vague bucket names like 'notes' or 'general' — invent a specific snake_case topic bucket (or reuse an existing bucket ONLY when the topic matches). Split multi-topic sentences into multiple entries.\n"
        "- intent='clarify': ONLY when pronouns lack concrete nouns; set entries=[] and ask 1 short question in clarification_question.\n"
        "- intent='query': ONLY for questions asking what is stored in the buckets; set entries=[].\n"
        "- intent='opinion': ONLY when asked for your opinion or critique; set entries=[]."
    )
    router_user = (
        f"Current title: {doc.get('title', 'Untitled Ramble')}\n"
        f"Existing buckets: {json.dumps(list(cat_index.keys()))}\n"
        f"Input: {effective_input} /no_think"
    )

    decision = engine.complete_json(
        [
            {"role": "system", "content": router_sys},
            {"role": "user", "content": router_user},
        ],
        max_tokens=200,
    )

    intent = decision.get("intent", "classify")
    if intent not in ("classify", "clarify", "query", "opinion"):
        intent = "classify"
    stripped_in = transcript.strip()
    is_question = bool(QUERY_HINT_RE.search(stripped_in))
    if OPINION_HINT_RE.search(stripped_in):
        intent = "opinion"
    elif not pending and is_purely_vague_fragment(stripped_in):
        intent = "clarify"
    elif is_question and not pending:
        intent = "query"
    elif not is_question and intent in ("query", "opinion"):
        intent = "classify"
    elif pending and intent == "clarify" and not is_purely_vague_fragment(stripped_in):
        intent = "classify"

    if intent == "classify":
        cleaned_entries = []
        pending_stmt = (pending.get("statement") or "").strip().lower() if pending else ""
        for ent in (decision.get("entries") or []):
            ent = dict(ent)
            if pending_stmt and (ent.get("statement") or "").strip().lower() == pending_stmt:
                ent["statement"] = stripped_in
            ck = bucket_slug(ent.get("category") or "")
            if ck in ("", "notes", "general", "topic_name", "cooling_airflow") and "fan" not in stripped_in.lower():
                kws = [w for w in re.findall(r"[a-z0-9]{3,}", (ent.get("statement") or stripped_in).lower()) if w not in STOPWORDS and w not in VAGUE_WORDS]
                ck = "_".join(kws[:2]) if kws else "misc_notes"
            ent["category"] = ck
            cleaned_entries.append(ent)
        if not cleaned_entries:
            kws = [w for w in re.findall(r"[a-z0-9]{3,}", stripped_in.lower()) if w not in STOPWORDS and w not in VAGUE_WORDS]
            fb_cat = "_".join(kws[:2]) if kws else "misc_notes"
            cleaned_entries = [{
                "category": fb_cat,
                "category_description": f"Notes on {fb_cat.replace('_', ' ')}",
                "statement": stripped_in,
                "tags": kws[:4],
            }]
        decision["entries"] = cleaned_entries

    if decision.get("explicit_name"):
        new_slug = slugify(decision["explicit_name"])
        if new_slug:
            old_path = sessions_dir / f"{doc['reference']}.json"
            doc["reference"] = new_slug
            doc["named_explicitly"] = True
            if old_path.exists() and old_path.stem != new_slug:
                try:
                    old_path.unlink()
                except OSError:
                    pass

    new_title = (decision.get("session_title") or "").strip()
    if new_title and len(new_title) >= 3 and new_title.lower() not in ("untitled ramble", "field rig design", "short topic title"):
        doc["title"] = new_title[:64]

    if intent == "classify":
        doc["pending_clarification"] = None
        proc_lines: list[str] = []
        entries = decision.get("entries") or []
        for ent in entries:
            ck = bucket_slug(ent.get("category") or "general")
            stmt = (ent.get("statement") or transcript).strip()
            desc = (ent.get("category_description") or f"Items related to {ck.replace('_', ' ')}").strip()
            tags = [slugify(t, 20) for t in (ent.get("tags") or []) if slugify(t, 20)][:5]

            existed = ck in doc["categories"]
            if not existed:
                doc["categories"][ck] = {"description": desc, "items": []}
            elif desc and not doc["categories"][ck].get("description"):
                doc["categories"][ck]["description"] = desc

            bucket_items = doc["categories"][ck]["items"]
            item_num = sum(len(v.get("items", [])) for v in doc["categories"].values()) + 1
            item_id = f"itm-{item_num:03d}"
            bucket_items.append({
                "id": item_id,
                "statement": stmt,
                "raw": transcript,
                "tags": tags,
                "added_at": utc_iso(),
            })
            status_tag = f"existing · #{len(bucket_items)}" if existed else "new bucket · #1"
            proc_lines.append(f"+ [{ck}] ({status_tag} · {item_id}): {stmt}")

        if doc.get("title") in ("Untitled Ramble", "") and doc.get("categories"):
            top_names = [k.replace("_", " ").title() for k in list(doc["categories"].keys())[:3]]
            doc["title"] = " & ".join(top_names)[:64]

        header = f"PROC · COMMITTED {len(entries)} STATEMENT(S) TO JSON"
        reply_text = header + "\n" + "\n".join(proc_lines)
        mode = "PROCEDURAL"
        created_at_mono = time.monotonic()
        live_cards.append({
            "mode": mode,
            "user": transcript,
            "text": reply_text,
            "created_mono": created_at_mono,
            "ttl_sec": ttl_sec,
        })

    elif intent == "clarify":
        q = (decision.get("clarification_question") or "").strip()
        if not q:
            q = "Which category bucket should that go under, and can you clarify what specifically you mean?"
        doc["pending_clarification"] = {
            "statement": transcript,
            "question": q,
            "asked_at": utc_iso(),
        }
        reply_text = f"CLARIFICATION NEEDED: {q}"
        mode = "CLARIFY"
        created_at_mono = time.monotonic()
        live_cards.append({
            "mode": mode,
            "user": transcript,
            "text": reply_text,
            "created_mono": created_at_mono,
            "ttl_sec": ttl_sec,
        })

    elif intent == "query":
        matches = search_buckets(doc, decision.get("search_keywords") or [], transcript)
        card = {
            "mode": "REPORT",
            "user": transcript,
            "text": "Searching JSON buckets & compiling report...",
            "created_mono": time.monotonic(),
            "ttl_sec": ttl_sec,
            "streaming": True,
        }
        live_cards.append(card)
        if on_ui_refresh:
            on_ui_refresh()

        if not matches:
            reply_text = (
                "REPORT · 0 BUCKETS POPULATED\n"
                "No matching items are stored in the session JSON yet. "
                "Press Space and ramble a few notes first."
            )
        else:
            report_sys = (
                "You are generating a concise, structured REPORT from a JSON knowledge vault.\n"
                "Style rules: Write like a crisp executive/field report. Use short labeled lines or bullets "
                "(FINDINGS, BUCKETS, DETAILS). Cite bucket names and item IDs like [category/itm-001]. "
                "Only state facts grounded in the provided JSON records; if something is absent, say so plainly."
            )
            report_user = (
                f"Matched JSON records ({len(matches)} items across {len(doc.get('categories', {}))} total buckets):\n"
                f"{json.dumps(matches, ensure_ascii=False, indent=2)}\n\n"
                f"Query: {transcript} /no_think"
            )

            def _upd(partial: str) -> None:
                card["text"] = partial
                card["created_mono"] = time.monotonic()
                if on_ui_refresh:
                    on_ui_refresh()

            reply_text = engine.stream_prose(
                [{"role": "system", "content": report_sys}, {"role": "user", "content": report_user}],
                temperature=0.25,
                max_tokens=240,
                on_chunk=_upd,
            )
        card["text"] = reply_text
        card["streaming"] = False
        card["created_mono"] = time.monotonic()
        mode = "REPORT"

    else:  # opinion -> candid
        matches = search_buckets(doc, decision.get("search_keywords") or [], transcript)
        card = {
            "mode": "CANDID",
            "user": transcript,
            "text": "Weighing buckets for a candid take...",
            "created_mono": time.monotonic(),
            "ttl_sec": ttl_sec,
            "streaming": True,
        }
        live_cards.append(card)
        if on_ui_refresh:
            on_ui_refresh()

        candid_sys = (
            "The user is asking for your honest opinion on their ramble / bucketed notes.\n"
            "Style rules: Be genuinely CANDID, direct, and conversational. Zero flattery, zero corporate hedge words. "
            "Call out what holds up, where the blind spots or trade-offs are, and give a clear recommendation."
        )
        candid_user = (
            f"Session title: {doc.get('title')}\n"
            f"Relevant bucketed JSON items:\n{json.dumps(matches, ensure_ascii=False, indent=2)}\n\n"
            f"User asks: {transcript} /no_think"
        )

        def _upd_op(partial: str) -> None:
            card["text"] = partial
            card["created_mono"] = time.monotonic()
            if on_ui_refresh:
                on_ui_refresh()

        reply_text = engine.stream_prose(
            [{"role": "system", "content": candid_sys}, {"role": "user", "content": candid_user}],
            temperature=0.6,
            max_tokens=240,
            on_chunk=_upd_op,
        )
        card["text"] = reply_text
        card["streaming"] = False
        card["created_mono"] = time.monotonic()
        mode = "CANDID"

    # Sync unexpired responses & turn log into doc and checkpoint atomically
    now_epoch = time.time()
    doc["active_responses"] = [
        {
            "mode": c["mode"],
            "user": c["user"],
            "response": c["text"],
            "ttl_sec": c["ttl_sec"],
            "expires_at": dt.datetime.fromtimestamp(
                now_epoch + max(0.0, c["ttl_sec"] - (time.monotonic() - c["created_mono"])),
                tz=dt.timezone.utc,
            ).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        for c in live_cards
        if c.get("streaming") or (time.monotonic() - c["created_mono"]) < c["ttl_sec"]
    ]
    doc["turn_log"].append({
        "at": utc_iso(),
        "transcript": transcript,
        "intent": intent,
        "mode": mode,
        "ttl_sec": ttl_sec,
    })
    save_session_atomic(sessions_dir, doc)


def wav_live_rms(wav_path: Path) -> float:
    try:
        sz = wav_path.stat().st_size
        if sz <= 44 + 640:
            return 0.0
        with wav_path.open("rb") as f:
            f.seek(max(44, sz - 6400))
            buf = f.read(6400)
        n = len(buf) // 2
        if n <= 0:
            return 0.0
        vals = struct.unpack(f"<{n}h", buf[: n * 2])
        return math.sqrt(sum(v * v for v in vals) / n)
    except Exception:
        return 0.0


def vu_bar(rms: float, width: int = 10) -> str:
    # Map rms ~50..6000 logarithmically onto 0..width
    if rms <= 40:
        filled = 0
    else:
        norm = min(1.0, max(0.0, (math.log10(max(40.0, rms)) - 1.6) / 2.2))
        filled = int(round(norm * width))
    return "▰" * filled + "▱" * (width - filled)


def ttl_bar(rem: float, total: float, width: int = 8) -> str:
    ratio = min(1.0, max(0.0, rem / max(1.0, total)))
    filled = max(1 if rem > 0 else 0, int(round(ratio * width)))
    return "▰" * filled + "▱" * (width - filled)


MODE_ANSI = {
    "PROCEDURAL": "\033[1;32m",  # Green
    "CLARIFY": "\033[1;33m",     # Amber
    "REPORT": "\033[1;36m",      # Cyan
    "CANDID": "\033[1;35m",      # Magenta
}


def render_tui(
    doc: dict,
    live_cards: list[dict],
    engine: LocalQwenEngine,
    *,
    rec_started_at: float | None,
    rec_wav: Path | None,
    busy_stage: str,
) -> None:
    term = shutil.get_terminal_size((64, 38))
    cols = max(48, term.columns - 1)
    rows = max(22, term.lines)
    now_mono = time.monotonic()

    # Evict expired Qwen responses from live display
    live_cards[:] = [
        c for c in live_cards
        if c.get("streaming") or (now_mono - c["created_mono"]) < c["ttl_sec"]
    ]

    out: list[str] = ["\033[H"]
    rule = "─" * cols

    # Header
    ref_tag = doc["reference"] + ("" if doc.get("named_explicitly") else " [auto]")
    if engine.failed_msg:
        ai_badge = "\033[31mAI:ERR\033[0m"
    elif engine.ready.is_set():
        ai_badge = f"\033[32m{engine.model_path.stem[:10]}:WARM\033[0m"
    else:
        ai_badge = "\033[33mAI:WARMING\033[0m"

    ttl_s = doc.get("response_ttl_sec", DEFAULT_TTL_SEC)
    out.append(f"\033[1;37mRAMBLE\033[0m · \033[36m{ref_tag[:max(14, cols-30)]}\033[0m  {ai_badge}")
    ncats = len(doc.get("categories", {}))
    nitems = sum(len(v.get("items", [])) for v in doc.get("categories", {}).values())
    title_trunc = doc.get("title", "Untitled Ramble")[: max(16, cols - 28)]
    out.append(f"\033[2m{title_trunc}\033[0m  │ \033[1m{ncats}\033[0m bkts · \033[1m{nitems}\033[0m items · TTL \033[1m{ttl_s}s\033[0m")
    out.append(f"\033[90m{rule}\033[0m")

    # Growing JSON Buckets summary
    out.append("\033[1;34mGROWING JSON BUCKETS\033[0m")
    cats = doc.get("categories", {})
    if not cats:
        out.append("  \033[2m(empty — press Space, speak a thought, press Space again)\033[0m")
    else:
        ranked = sorted(cats.items(), key=lambda kv: kv[1].get("items", [{}])[-1].get("added_at", ""), reverse=True)
        max_bucket_lines = max(4, min(10, rows // 4))
        for ck, cv in ranked[:max_bucket_lines]:
            items = cv.get("items", [])
            latest_stmt = items[-1].get("statement", "") if items else ""
            prefix = f"  • {ck} ({len(items)}): "
            avail = max(12, cols - len(prefix))
            snip = (latest_stmt[: avail - 1] + "…") if len(latest_stmt) > avail else latest_stmt
            out.append(f"  \033[1;32m• {ck}\033[0m \033[90m({len(items)})\033[0m: {snip}")
        if len(ranked) > max_bucket_lines:
            out.append(f"  \033[90m… +{len(ranked) - max_bucket_lines} more buckets (press [v] to inspect JSON)\033[0m")

    if doc.get("pending_clarification"):
        pq = doc["pending_clarification"].get("question", "")
        out.append(f"\033[1;33m  ? Holding fragment — awaiting clarification:\033[0m")
        for wline in textwrap.wrap(pq, width=cols - 4)[:2]:
            out.append(f"    \033[33m{wline}\033[0m")

    out.append(f"\033[90m{rule}\033[0m")

    # Ephemeral Qwen Responses (TTL-governed)
    out.append(f"\033[1;37mQWEN RESPONSES\033[0m \033[90m(auto-expire after {ttl_s}s TTL)\033[0m")
    used_so_far = len(out)
    footer_reserve = 5
    avail_resp_rows = max(5, rows - used_so_far - footer_reserve)

    if not live_cards:
        out.append("  \033[2m(no active responses — expired or awaiting input)\033[0m")
    else:
        rendered_blocks: list[list[str]] = []
        for card in reversed(live_cards):
            block: list[str] = []
            c_mode = card["mode"]
            ansi = MODE_ANSI.get(c_mode, "\033[1;36m")
            if card.get("streaming"):
                badge = f"{ansi}[{c_mode} · STREAMING…]\033[0m"
            else:
                rem = max(0.0, card["ttl_sec"] - (now_mono - card["created_mono"]))
                bar = ttl_bar(rem, card["ttl_sec"])
                badge = f"{ansi}[{c_mode} · TTL {int(math.ceil(rem)):2d}s {bar}]\033[0m"
            u_snip = card["user"]
            if len(u_snip) > cols - 8:
                u_snip = u_snip[: cols - 9] + "…"
            block.append(f"  \033[90mYou:\033[0m {u_snip}")
            block.append(f"  {badge}")
            for raw_para in card["text"].splitlines():
                wrapped = textwrap.wrap(raw_para, width=cols - 4) or [""]
                for wl in wrapped:
                    block.append(f"    {wl}")
            rendered_blocks.append(block)

        chosen_lines: list[str] = []
        for blk in rendered_blocks:
            if len(chosen_lines) + len(blk) + 1 > avail_resp_rows and chosen_lines:
                break
            chosen_lines = blk + ([""] if chosen_lines else []) + chosen_lines
        out.extend(chosen_lines[:avail_resp_rows])

    # Pad down to footer
    while len(out) < rows - 4:
        out.append("")

    out.append(f"\033[90m{rule}\033[0m")
    if rec_started_at is not None:
        elapsed = int(now_mono - rec_started_at)
        rms = wav_live_rms(rec_wav) if rec_wav else 0.0
        meter = vu_bar(rms, 10)
        out.append(
            f"\033[1;41;97m ● REC {elapsed//60:02d}:{elapsed%60:02d} \033[0m "
            f"\033[1;31m{meter}\033[0m  \033[1m[Space]\033[0m Transcribe  \033[1m[Bksp]\033[0m Cancel"
        )
    elif busy_stage:
        out.append(f"\033[1;33m ⟳ {busy_stage[:cols-4]}\033[0m")
    else:
        out.append("\033[1;32m ● READY\033[0m  Press \033[1;37m[Space]\033[0m to record ramble / query / opinion")

    ctrl_line = "[Space] Mic  [t] Type  [n] Name  [-/+] TTL  [v] JSON  [Esc] Save&End"
    out.append(f"\033[90m{ctrl_line[:cols]}\033[0m")

    # Clear to end of each line & end of screen cleanly without flicker
    painted = "\033[K\n".join(out[: rows - 1]) + "\033[K\033[J"
    sys.stdout.write(painted)
    sys.stdout.flush()


def read_key_nonblocking(fd: int) -> str | None:
    r, _, _ = select.select([fd], [], [], 0.20)
    if not r:
        return None
    ch = os.read(fd, 1)
    if not ch:
        return "ESC"
    if ch == b"\x1b":
        # Distinguish lone Esc press from multi-byte escape sequences (arrows/F-keys)
        r2, _, _ = select.select([fd], [], [], 0.05)
        if not r2:
            return "ESC"
        # Drain escape sequence
        while select.select([fd], [], [], 0.01)[0]:
            os.read(fd, 16)
        return "SEQ"
    if ch in (b"\x7f", b"\x08"):
        return "BKSP"
    if ch == b"\x03":
        return "ESC"
    return ch.decode("utf-8", errors="ignore")


def prompt_line_cooked(fd: int, old_tio: list, label: str) -> str:
    termios.tcsetattr(fd, termios.TCSADRAIN, old_tio)
    sys.stdout.write("\033[?25h\n")
    sys.stdout.flush()
    try:
        val = input(f"\033[1;36m{label}\033[0m").strip()
    except (EOFError, KeyboardInterrupt):
        val = ""
    finally:
        tty.setcbreak(fd)
        sys.stdout.write("\033[?25l\033[2J")
        sys.stdout.flush()
    return val


def show_json_viewer(fd: int, doc: dict) -> None:
    term = shutil.get_terminal_size((64, 38))
    cols, rows = max(48, term.columns - 1), max(20, term.lines)
    pretty = json.dumps(
        {k: v for k, v in doc.items() if k != "turn_log"},
        indent=2,
        ensure_ascii=False,
    ).splitlines()
    offset = 0
    while True:
        sys.stdout.write("\033[H\033[1;36mJSON VAULT SNAPSHOT\033[0m  \033[90m([j/k] scroll · [q/Space/Esc] back)\033[0m\033[K\n")
        sys.stdout.write("\033[90m" + ("─" * cols) + "\033[0m\033[K\n")
        body_h = rows - 3
        for ln in pretty[offset : offset + body_h]:
            sys.stdout.write(ln[:cols] + "\033[K\n")
        sys.stdout.write("\033[J")
        sys.stdout.flush()

        k = read_key_nonblocking(fd)
        if k in ("q", " ", "v", "ESC"):
            sys.stdout.write("\033[2J")
            return
        if k in ("j", "n") and offset + body_h < len(pretty):
            offset += 3
        elif k in ("k", "p") and offset > 0:
            offset = max(0, offset - 3)


def cmd_list(sessions_dir: Path) -> int:
    files = sorted(
        [p for p in sessions_dir.glob("*.json") if p.name != "latest.json" and not p.name.startswith(".")],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not files:
        print(f"No saved ramble sessions yet in {sessions_dir}")
        print("Start one with: make ramble new")
        return 0

    print(f"Saved Ramble Vaults ({sessions_dir}):")
    for p in files:
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            ncats = len(d.get("categories", {}))
            nitems = sum(len(v.get("items", [])) for v in d.get("categories", {}).values())
            title = d.get("title", "")
            upd = d.get("updated_at", "")
            print(f"  • {p.stem:34s}  {ncats:2d} bkts  {nitems:3d} items  {upd}  ({title})")
        except Exception:
            print(f"  • {p.name}")
    return 0


def load_or_create_session(sessions_dir: Path, args: list[str], ttl_sec: int) -> dict:
    if not args:
        latest = sessions_dir / "latest.json"
        if latest.is_file():
            return json.loads(latest.resolve().read_text(encoding="utf-8"))
        return new_session_doc(None, ttl_sec)

    first = args[0]
    if first.lower() == "new":
        explicit_name = " ".join(args[1:]).strip() if len(args) > 1 else None
        return new_session_doc(explicit_name or None, ttl_sec)

    ref = slugify(" ".join(args))
    cand = sessions_dir / f"{ref}.json"
    if cand.is_file():
        return json.loads(cand.read_text(encoding="utf-8"))
    return new_session_doc(ref, ttl_sec)


def run_interactive(sessions_dir: Path, doc: dict, engine: LocalQwenEngine) -> int:
    fd = sys.stdin.fileno()
    old_tio = termios.tcgetattr(fd)
    rec_proc: subprocess.Popen[bytes] | None = None
    rec_wav = Path(f"/tmp/krotoa_ramble_{os.getpid()}.wav")
    rec_started_at: float | None = None
    live_cards: list[dict] = []

    set_mic_route(True)
    engine.start_async()

    def stop_rec_proc() -> None:
        nonlocal rec_proc, rec_started_at
        if rec_proc is not None and rec_proc.poll() is None:
            try:
                rec_proc.send_signal(signal.SIGINT)
                rec_proc.wait(timeout=2.5)
            except Exception:
                try:
                    rec_proc.kill()
                except Exception:
                    pass
        rec_proc = None
        rec_started_at = None

    sys.stdout.write("\033[?1049h\033[?25l\033[2J")
    sys.stdout.flush()
    tty.setcbreak(fd)

    try:
        while True:
            render_tui(
                doc,
                live_cards,
                engine,
                rec_started_at=rec_started_at,
                rec_wav=rec_wav if rec_started_at is not None else None,
                busy_stage="",
            )
            key = read_key_nonblocking(fd)
            if key is None:
                continue

            if key == "ESC":
                stop_rec_proc()
                break

            if key == "BKSP" and rec_started_at is not None:
                stop_rec_proc()
                rec_wav.unlink(missing_ok=True)
                continue

            if key == " ":
                if rec_started_at is None:
                    rec_wav.unlink(missing_ok=True)
                    set_mic_route(True)
                    rec_proc = subprocess.Popen(
                        [
                            "arecord", "-q",
                            "-D", ALSA_DEV,
                            "-f", "S16_LE",
                            "-r", "16000",
                            "-c", "1",
                            str(rec_wav),
                        ],
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    rec_started_at = time.monotonic()
                else:
                    stop_rec_proc()
                    render_tui(
                        doc, live_cards, engine,
                        rec_started_at=None, rec_wav=None,
                        busy_stage="Transcribing offline via whisper.cpp…",
                    )
                    transcript, dur = transcribe_wav(rec_wav)
                    rec_wav.unlink(missing_ok=True)
                    if not transcript:
                        live_cards.append({
                            "mode": "PROCEDURAL",
                            "user": f"({dur:.1f}s audio)",
                            "text": "PROC · NO SPEECH DETECTED (clip quiet or < 0.4s — skipped).",
                            "created_mono": time.monotonic(),
                            "ttl_sec": min(15, int(doc.get("response_ttl_sec", DEFAULT_TTL_SEC))),
                        })
                        continue

                    render_tui(
                        doc, live_cards, engine,
                        rec_started_at=None, rec_wav=None,
                        busy_stage=f"Qwen local routing: \"{transcript[:42]}\"…",
                    )
                    try:
                        process_utterance(
                            doc,
                            transcript,
                            engine,
                            live_cards,
                            sessions_dir,
                            on_ui_refresh=lambda: render_tui(
                                doc, live_cards, engine,
                                rec_started_at=None, rec_wav=None, busy_stage="",
                            ),
                        )
                    except Exception as exc:
                        live_cards.append({
                            "mode": "PROCEDURAL",
                            "user": transcript,
                            "text": f"PROC · ERROR: {exc}",
                            "created_mono": time.monotonic(),
                            "ttl_sec": int(doc.get("response_ttl_sec", DEFAULT_TTL_SEC)),
                        })
                continue

            if rec_started_at is not None:
                continue

            if key in ("t", "/"):
                typed = prompt_line_cooked(fd, old_tio, "Say / Ask Qwen > ")
                if typed:
                    render_tui(
                        doc, live_cards, engine,
                        rec_started_at=None, rec_wav=None,
                        busy_stage=f"Qwen local routing: \"{typed[:42]}\"…",
                    )
                    try:
                        process_utterance(
                            doc,
                            typed,
                            engine,
                            live_cards,
                            sessions_dir,
                            on_ui_refresh=lambda: render_tui(
                                doc, live_cards, engine,
                                rec_started_at=None, rec_wav=None, busy_stage="",
                            ),
                        )
                    except Exception as exc:
                        live_cards.append({
                            "mode": "PROCEDURAL",
                            "user": typed,
                            "text": f"PROC · ERROR: {exc}",
                            "created_mono": time.monotonic(),
                            "ttl_sec": int(doc.get("response_ttl_sec", DEFAULT_TTL_SEC)),
                        })

            elif key == "n":
                new_name = prompt_line_cooked(fd, old_tio, "Session reference name > ")
                slug = slugify(new_name)
                if slug:
                    old_file = sessions_dir / f"{doc['reference']}.json"
                    doc["reference"] = slug
                    doc["named_explicitly"] = True
                    doc["title"] = new_name.strip()
                    save_session_atomic(sessions_dir, doc)
                    if old_file.exists() and old_file.stem != slug:
                        old_file.unlink(missing_ok=True)

            elif key in ("-", "_", "["):
                doc["response_ttl_sec"] = max(15, int(doc.get("response_ttl_sec", DEFAULT_TTL_SEC)) - 15)

            elif key in ("+", "=", "]"):
                doc["response_ttl_sec"] = min(300, int(doc.get("response_ttl_sec", DEFAULT_TTL_SEC)) + 15)

            elif key == "v":
                show_json_viewer(fd, doc)

    finally:
        stop_rec_proc()
        rec_wav.unlink(missing_ok=True)
        termios.tcsetattr(fd, termios.TCSADRAIN, old_tio)
        sys.stdout.write("\033[?25h\033[?1049l")
        sys.stdout.flush()
        engine.stop()
        set_mic_route(False)

    # Finalize reference & save cleanly on Esc
    old_draft = sessions_dir / f"{doc['reference']}.json"
    if not doc.get("named_explicitly"):
        final_ref = generate_final_reference(sessions_dir, doc)
        doc["reference"] = final_ref
        if old_draft.exists() and old_draft.stem != final_ref:
            old_draft.unlink(missing_ok=True)

    # Prune expired TTL responses before final save
    now_mono = time.monotonic()
    now_epoch = time.time()
    doc["active_responses"] = [
        {
            "mode": c["mode"],
            "user": c["user"],
            "response": c["text"],
            "ttl_sec": c["ttl_sec"],
            "expires_at": dt.datetime.fromtimestamp(
                now_epoch + max(0.0, c["ttl_sec"] - (now_mono - c["created_mono"])),
                tz=dt.timezone.utc,
            ).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        for c in live_cards
        if (now_mono - c["created_mono"]) < c["ttl_sec"]
    ]
    saved_path = save_session_atomic(sessions_dir, doc, update_latest=True)

    ncats = len(doc.get("categories", {}))
    nitems = doc.get("total_items", 0)
    print(f"\033[1;32m✓ Ramble saved:\033[0m {saved_path}")
    print(f"  Reference : \033[1;36m{doc['reference']}\033[0m" + ("" if doc.get("named_explicitly") else " (generated)"))
    print(f"  Title     : {doc.get('title', 'Untitled Ramble')}")
    print(f"  Buckets   : {ncats} categories · {nitems} coherent statements")
    if ncats:
        for ck, cv in doc["categories"].items():
            print(f"    - {ck} ({len(cv.get('items', []))} items)")
    print(f"  Resume    : make ramble {doc['reference']}")
    return 0


def run_batch_test(sessions_dir: Path, doc: dict, prompts: list[str], engine: LocalQwenEngine) -> int:
    engine.start_async()
    live_cards: list[dict] = []
    try:
        for p in prompts:
            process_utterance(doc, p, engine, live_cards, sessions_dir)
            last = live_cards[-1]
            print(f"\n>>> INPUT: {p}")
            print(f"[{last['mode']} · TTL {last['ttl_sec']}s]\n{last['text']}")
    finally:
        engine.stop()
    old_draft = sessions_dir / f"{doc['reference']}.json"
    if not doc.get("named_explicitly"):
        final_ref = generate_final_reference(sessions_dir, doc)
        doc["reference"] = final_ref
        if old_draft.exists() and old_draft.stem != final_ref:
            old_draft.unlink(missing_ok=True)
    saved = save_session_atomic(sessions_dir, doc)
    print(f"\nSAVED -> {saved} (ref={doc['reference']})")
    return 0


def main() -> int:
    sessions_dir = resolve_sessions_dir()
    raw_ttl = os.environ.get("RAMBLE_TTL", "").strip()
    ttl_sec = int(raw_ttl) if raw_ttl.isdigit() and int(raw_ttl) > 0 else DEFAULT_TTL_SEC

    args = list(sys.argv[1:])
    if args and args[0] == "list":
        return cmd_list(sessions_dir)

    batch_prompts: list[str] = []
    clean_args: list[str] = []
    i = 0
    while i < len(args):
        if args[i] == "--batch" and i + 1 < len(args):
            batch_prompts.append(args[i + 1])
            i += 2
        else:
            clean_args.append(args[i])
            i += 1

    doc = load_or_create_session(sessions_dir, clean_args, ttl_sec)
    if raw_ttl.isdigit() and int(raw_ttl) > 0:
        doc["response_ttl_sec"] = ttl_sec

    engine = LocalQwenEngine(pick_qwen_model())
    if batch_prompts:
        return run_batch_test(sessions_dir, doc, batch_prompts, engine)

    if not sys.stdin.isatty():
        print("krotoa-ramble requires an interactive TTY (or --batch <text>).", file=sys.stderr)
        return 1

    return run_interactive(sessions_dir, doc, engine)


if __name__ == "__main__":
    raise SystemExit(main())
