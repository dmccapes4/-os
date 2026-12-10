#!/usr/bin/env python3
"""gadget.dylanmccapes.systems/video — YouTube -> 640x480 MP4 service for GPi Case 2W.

Designed for Raspberry Pi Zero 2 W inside RetroFlag GPi Case 2W:
  - 640x480 IPS DPI display (max 640x480, even dimensions, <=30 fps)
  - VideoCore IV / ARM Cortex-A53 friendly H.264 (yuv420p, Main@L3.1) + stereo 44.1 kHz AAC
  - MP4 +faststart + HTTP 206 Partial Content Range support for instant Wi-Fi streaming
  - Strict YouTube ID extraction (no SSRF / no playlist bombs) + bounded LRU disk cache
"""

from __future__ import annotations

from dataclasses import dataclass, field
import html
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time
from urllib.parse import parse_qs, quote, urlparse
import urllib.error
import urllib.request

HOST = os.environ.get("GADGET_VIDEO_HOST", "127.0.0.1")
PORT = int(os.environ.get("GADGET_VIDEO_PORT", "8778"))
CACHE_DIR = Path(
    os.environ.get(
        "GADGET_VIDEO_CACHE_DIR",
        str(Path.home() / ".cache" / "gadget-video"),
    )
)
FILES_DIR = CACHE_DIR / "files"
MAX_CACHE_BYTES = int(
    os.environ.get("GADGET_VIDEO_MAX_CACHE_BYTES", str(4 * 1024 * 1024 * 1024))
)  # 4 GiB default cap
MAX_DURATION_SEC = int(os.environ.get("GADGET_VIDEO_MAX_DURATION_SEC", str(4 * 3600)))
SYNC_WAIT_SEC = float(os.environ.get("GADGET_VIDEO_SYNC_WAIT_SEC", "75.0"))
API_TOKEN = os.environ.get("GADGET_VIDEO_TOKEN", "").strip()

OLLAMA_BASE_URL = os.environ.get("GADGET_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
DEFAULT_CHAT_MODEL = os.environ.get("GADGET_CHAT_MODEL", "qwen3:8b").strip() or "qwen3:8b"
CHAT_TIMEOUT_SEC = float(os.environ.get("GADGET_CHAT_TIMEOUT_SEC", "180.0"))
MODEL_NAME_RE = re.compile(r"^[A-Za-z0-9._:/-]{1,80}$")

YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
ALLOWED_YT_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}


def find_yt_dlp() -> str:
    env_bin = os.environ.get("YT_DLP_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return env_bin
    local_bin = Path.home() / ".local" / "bin" / "yt-dlp"
    if local_bin.is_file():
        return str(local_bin)
    found = shutil.which("yt-dlp")
    if found:
        return found
    raise RuntimeError("yt-dlp binary not found in ~/.local/bin/yt-dlp or PATH")


def find_bin(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f"{name} binary not found in PATH")
    return found


def extract_youtube_id(raw: str) -> str | None:
    """Strictly parse a YouTube URL or 11-char video ID. Rejects non-YouTube URLs."""
    s = (raw or "").strip()
    if not s:
        return None
    if YT_ID_RE.fullmatch(s):
        return s

    # Add https:// if user passed bare youtube.com/watch?v=... or youtu.be/...
    if re.match(r"^(www\.|m\.|music\.)?(youtube\.com|youtu\.be)/", s, re.I):
        s = "https://" + s

    try:
        u = urlparse(s)
    except Exception:
        return None

    if u.scheme not in ("http", "https"):
        return None
    host = (u.hostname or "").lower()
    if host not in ALLOWED_YT_HOSTS:
        return None

    if host in ("youtu.be", "www.youtu.be"):
        seg = u.path.strip("/").split("/")[0] if u.path.strip("/") else ""
        return seg if YT_ID_RE.fullmatch(seg) else None

    qs = parse_qs(u.query)
    if "v" in qs and qs["v"]:
        cand = qs["v"][0].strip()
        if YT_ID_RE.fullmatch(cand):
            return cand

    parts = [p for p in u.path.split("/") if p]
    if len(parts) >= 2 and parts[0] in ("shorts", "embed", "live", "v"):
        cand = parts[1].strip()
        if YT_ID_RE.fullmatch(cand):
            return cand

    return None


def probe_media(path: Path) -> dict[str, object]:
    ffprobe = find_bin("ffprobe")
    proc = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration,size:stream=index,codec_type,codec_name,pix_fmt,width,height,r_frame_rate,channels",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return json.loads(proc.stdout)


def parse_fps(rate_str: str) -> float:
    if not rate_str or rate_str == "0/0":
        return 0.0
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        try:
            d = float(den)
            return float(num) / d if d else 0.0
        except ValueError:
            return 0.0
    try:
        return float(rate_str)
    except ValueError:
        return 0.0


def is_gpi_ready(probe: dict[str, object]) -> tuple[bool, int, int, float]:
    """Check if stream is already <=640x480 <=31fps H.264 yuv420p + AAC stereo."""
    streams = probe.get("streams", [])
    if not isinstance(streams, list):
        return (False, 0, 0, 0.0)

    v_streams = [s for s in streams if isinstance(s, dict) and s.get("codec_type") == "video"]
    a_streams = [s for s in streams if isinstance(s, dict) and s.get("codec_type") == "audio"]
    if not v_streams:
        return (False, 0, 0, 0.0)

    v = v_streams[0]
    width = int(v.get("width") or 0)
    height = int(v.get("height") or 0)
    fps = parse_fps(str(v.get("r_frame_rate") or "0/1"))
    v_ok = (
        v.get("codec_name") == "h264"
        and v.get("pix_fmt") == "yuv420p"
        and 0 < width <= 640
        and 0 < height <= 480
        and (fps <= 31.0 or fps == 0.0)
    )

    a_ok = True
    if a_streams:
        a = a_streams[0]
        ch = int(a.get("channels") or 0)
        a_ok = a.get("codec_name") == "aac" and 0 < ch <= 2

    fmt = probe.get("format", {})
    dur = float((fmt.get("duration") if isinstance(fmt, dict) else 0.0) or 0.0)
    return (v_ok and a_ok, width, height, dur)


@dataclass
class VideoJob:
    video_id: str
    status: str = "queued"  # queued | downloading | transcoding | ready | error
    title: str = ""
    duration: float = 0.0
    width: int = 0
    height: int = 0
    size_bytes: int = 0
    error: str = ""
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    done_event: threading.Event = field(default_factory=threading.Event, repr=False)

    def to_dict(self, base_prefix: str = "/video") -> dict[str, object]:
        d: dict[str, object] = {
            "video_id": self.video_id,
            "youtube_url": f"https://www.youtube.com/watch?v={self.video_id}",
            "status": self.status,
            "title": self.title or self.video_id,
            "duration": round(self.duration, 2) if self.duration else 0,
            "width": self.width,
            "height": self.height,
            "size_bytes": self.size_bytes,
            "status_url": f"{base_prefix}/status/{self.video_id}",
            "mp4_url": f"{base_prefix}/files/{self.video_id}.mp4",
        }
        if self.error:
            d["error"] = self.error
        return d


class JobManager:
    def __init__(self) -> None:
        FILES_DIR.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._jobs: dict[str, VideoJob] = {}
        self._sem = threading.Semaphore(2)

    def mp4_path(self, video_id: str) -> Path:
        return FILES_DIR / f"{video_id}.mp4"

    def meta_path(self, video_id: str) -> Path:
        return FILES_DIR / f"{video_id}.json"

    def _load_cached_job(self, video_id: str) -> VideoJob | None:
        mp4 = self.mp4_path(video_id)
        if not mp4.is_file() or mp4.stat().st_size == 0:
            return None
        st = mp4.stat()
        meta: dict[str, object] = {}
        mp = self.meta_path(video_id)
        if mp.is_file():
            try:
                meta = json.loads(mp.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        job = VideoJob(
            video_id=video_id,
            status="ready",
            title=str(meta.get("title") or video_id),
            duration=float(meta.get("duration") or 0.0),
            width=int(meta.get("width") or 0),
            height=int(meta.get("height") or 0),
            size_bytes=st.st_size,
            created_at=st.st_mtime,
            updated_at=time.time(),
        )
        job.done_event.set()
        return job

    def get_or_start(self, video_id: str, force: bool = False) -> VideoJob:
        with self._lock:
            existing = self._jobs.get(video_id)
            if existing and existing.status in ("queued", "downloading", "transcoding"):
                return existing
            if not force:
                cached = self._load_cached_job(video_id)
                if cached:
                    # Touch mtime for LRU freshness
                    try:
                        os.utime(self.mp4_path(video_id), None)
                    except OSError:
                        pass
                    self._jobs[video_id] = cached
                    return cached

            job = VideoJob(video_id=video_id, status="queued")
            self._jobs[video_id] = job
            t = threading.Thread(target=self._run_job, args=(job,), daemon=True)
            t.start()
            return job

    def get_status(self, video_id: str) -> VideoJob | None:
        with self._lock:
            job = self._jobs.get(video_id)
            if job:
                if job.status == "ready" and not self.mp4_path(video_id).is_file():
                    self._jobs.pop(video_id, None)
                else:
                    return job
            cached = self._load_cached_job(video_id)
            if cached:
                self._jobs[video_id] = cached
            return cached

    def list_recent(self, limit: int = 12) -> list[dict[str, object]]:
        items: list[tuple[float, VideoJob]] = []
        for mp4 in FILES_DIR.glob("*.mp4"):
            vid = mp4.stem
            if not YT_ID_RE.fullmatch(vid):
                continue
            job = self._load_cached_job(vid)
            if job:
                items.append((mp4.stat().st_mtime, job))
        items.sort(key=lambda x: x[0], reverse=True)
        return [j.to_dict() for _, j in items[:limit]]

    def cache_stats(self) -> dict[str, object]:
        files = list(FILES_DIR.glob("*.mp4"))
        total = sum(f.stat().st_size for f in files if f.is_file())
        return {
            "cached_videos": len(files),
            "cache_bytes": total,
            "max_cache_bytes": MAX_CACHE_BYTES,
        }

    def evict_lru(self, keep_video_id: str | None = None) -> None:
        mp4s = []
        for f in FILES_DIR.glob("*.mp4"):
            try:
                st = f.stat()
                mp4s.append((st.st_mtime, st.st_size, f))
            except OSError:
                continue
        total = sum(sz for _, sz, _ in mp4s)
        if total <= MAX_CACHE_BYTES:
            return
        mp4s.sort(key=lambda x: x[0])  # oldest first
        for _, sz, f in mp4s:
            if total <= MAX_CACHE_BYTES:
                break
            if keep_video_id and f.stem == keep_video_id:
                continue
            try:
                f.unlink(missing_ok=True)
                self.meta_path(f.stem).unlink(missing_ok=True)
                total -= sz
            except OSError:
                continue

    def _run_job(self, job: VideoJob) -> None:
        with self._sem:
            tmp_dir = Path(tempfile.mkdtemp(prefix=f"gpi_{job.video_id}_", dir=str(CACHE_DIR)))
            try:
                job.status = "downloading"
                job.updated_at = time.time()

                yt_dlp = find_yt_dlp()
                ffmpeg = find_bin("ffmpeg")
                yt_url = f"https://www.youtube.com/watch?v={job.video_id}"

                # 1. Fetch metadata first to enforce duration ceiling & capture title
                meta_proc = subprocess.run(
                    [
                        yt_dlp,
                        "--no-playlist",
                        "--no-warnings",
                        "--dump-single-json",
                        yt_url,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                if meta_proc.returncode != 0:
                    err_tail = (meta_proc.stderr or meta_proc.stdout or "yt-dlp metadata failed").strip().splitlines()[-1]
                    raise RuntimeError(err_tail[:240])

                info = json.loads(meta_proc.stdout.strip().splitlines()[-1])
                job.title = str(info.get("title") or job.video_id)
                dur = float(info.get("duration") or 0.0)
                job.duration = dur
                if dur > MAX_DURATION_SEC:
                    raise RuntimeError(
                        f"Video duration ({int(dur)}s) exceeds max allowed ({MAX_DURATION_SEC}s)"
                    )

                # 2. Download <=480p stream (preferring <=640x480 H.264+AAC when available)
                raw_tpl = str(tmp_dir / "source.%(ext)s")
                fmt_selector = (
                    "bestvideo[width<=640][height<=480][vcodec^=avc1][fps<=30]+bestaudio[acodec^=mp4a]/"
                    "best[width<=640][height<=480][ext=mp4]/"
                    "18/"
                    "bestvideo[height<=480]+bestaudio/"
                    "best[height<=480]/"
                    "best"
                )
                dl_proc = subprocess.run(
                    [
                        yt_dlp,
                        "--no-playlist",
                        "--no-warnings",
                        "--max-filesize",
                        "1500M",
                        "--ffmpeg-location",
                        str(Path(ffmpeg).parent),
                        "-f",
                        fmt_selector,
                        "-o",
                        raw_tpl,
                        yt_url,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=900,
                )
                if dl_proc.returncode != 0:
                    err_tail = (dl_proc.stderr or dl_proc.stdout or "yt-dlp download failed").strip().splitlines()[-1]
                    raise RuntimeError(err_tail[:240])

                candidates = [p for p in tmp_dir.glob("source.*") if p.is_file() and not p.name.endswith(".part")]
                if not candidates:
                    raise RuntimeError("Downloaded media file missing after yt-dlp")
                src_file = max(candidates, key=lambda p: p.stat().st_size)

                # 3. Inspect & either fast-remux or transcode to GPi Case 2W 640x480 H.264 + AAC
                job.status = "transcoding"
                job.updated_at = time.time()

                probe = probe_media(src_file)
                ready, w, h, probed_dur = is_gpi_ready(probe)
                out_tmp = tmp_dir / "gpi_out.mp4"

                if ready:
                    ff_cmd = [
                        ffmpeg,
                        "-y",
                        "-hide_banner",
                        "-loglevel",
                        "error",
                        "-i",
                        str(src_file),
                        "-map",
                        "0:v:0",
                        "-map",
                        "0:a:0?",
                        "-c",
                        "copy",
                        "-movflags",
                        "+faststart",
                        str(out_tmp),
                    ]
                else:
                    vf = (
                        "scale=640:480:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                        "fps=fps='min(30,source_fps)'"
                    )
                    ff_cmd = [
                        ffmpeg,
                        "-y",
                        "-hide_banner",
                        "-loglevel",
                        "error",
                        "-i",
                        str(src_file),
                        "-map",
                        "0:v:0",
                        "-map",
                        "0:a:0?",
                        "-vf",
                        vf,
                        "-c:v",
                        "libx264",
                        "-profile:v",
                        "main",
                        "-level",
                        "3.1",
                        "-pix_fmt",
                        "yuv420p",
                        "-preset",
                        "veryfast",
                        "-crf",
                        "23",
                        "-c:a",
                        "aac",
                        "-ac",
                        "2",
                        "-ar",
                        "44100",
                        "-b:a",
                        "128k",
                        "-movflags",
                        "+faststart",
                        str(out_tmp),
                    ]

                tx_proc = subprocess.run(ff_cmd, capture_output=True, text=True, timeout=1800)
                if tx_proc.returncode != 0 or not out_tmp.is_file():
                    err_tail = (tx_proc.stderr or "ffmpeg failed").strip().splitlines()[-1]
                    raise RuntimeError(err_tail[:240])

                final_probe = probe_media(out_tmp)
                _, fw, fh, fdur = is_gpi_ready(final_probe)

                dest_mp4 = self.mp4_path(job.video_id)
                atomic_tmp = FILES_DIR / f".{job.video_id}.mp4.tmp"
                shutil.move(str(out_tmp), str(atomic_tmp))
                os.replace(atomic_tmp, dest_mp4)

                job.width = fw or w
                job.height = fh or h
                job.duration = fdur or probed_dur or job.duration
                job.size_bytes = dest_mp4.stat().st_size

                self.meta_path(job.video_id).write_text(
                    json.dumps(
                        {
                            "video_id": job.video_id,
                            "title": job.title,
                            "duration": job.duration,
                            "width": job.width,
                            "height": job.height,
                            "size_bytes": job.size_bytes,
                            "saved_at": time.time(),
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                    + "\n",
                    encoding="utf-8",
                )

                job.status = "ready"
                job.updated_at = time.time()
                self.evict_lru(keep_video_id=job.video_id)
            except Exception as exc:
                job.status = "error"
                job.error = str(exc)
                job.updated_at = time.time()
            finally:
                job.done_event.set()
                shutil.rmtree(tmp_dir, ignore_errors=True)


JOBS = JobManager()

BYTE_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")


def render_landing_html(recent: list[dict[str, object]], err_msg: str = "") -> bytes:
    err_block = (
        f'<div class="err">{html.escape(err_msg)}</div>' if err_msg else ""
    )
    rows = []
    for it in recent:
        vid = html.escape(str(it["video_id"]))
        title = html.escape(str(it["title"]))
        sz_mb = float(it.get("size_bytes") or 0) / (1024 * 1024)
        dur = int(float(it.get("duration") or 0))
        dims = f"{it.get('width') or '?'}x{it.get('height') or '?'}"
        mp4_url = html.escape(str(it["mp4_url"]))
        rows.append(
            f'<li><a href="{mp4_url}">{title}</a> '
            f'<span class="meta">({dims} · {dur}s · {sz_mb:.1f} MB · <code>{vid}</code>)</span></li>'
        )
    recent_html = (
        f'<h2>Recent GPi MP4 Cache</h2><ul class="recent">{"".join(rows)}</ul>'
        if rows
        else ""
    )
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Gadget Video — GPi Case 2W MP4 Transcoder</title>
<style>
  :root {{
    color-scheme: dark;
    --bg: #0d121c;
    --panel: #192234;
    --border: #384c6e;
    --gold: #f0bc54;
    --teal: #44c6be;
    --fg: #eef2f9;
    --muted: #94a5c2;
    --err: #ff6b7a;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 16px;
    background: var(--bg); color: var(--fg);
    font: 14px/1.45 "DejaVu Sans", system-ui, sans-serif;
  }}
  main {{ max-width: 608px; margin: 0 auto; }}
  h1 {{ font-size: 18px; margin: 0 0 4px; color: var(--gold); }}
  h2 {{ font-size: 14px; margin: 20px 0 8px; color: var(--teal); text-transform: uppercase; letter-spacing: 0.06em; }}
  p.sub {{ margin: 0 0 14px; color: var(--muted); font-size: 12px; }}
  form {{
    background: var(--panel); border: 1px solid var(--border);
    border-radius: 6px; padding: 12px;
  }}
  label {{ display: block; font-size: 12px; color: var(--muted); margin-bottom: 6px; }}
  .row {{ display: flex; gap: 8px; }}
  input[type="text"] {{
    flex: 1; min-width: 0; padding: 8px 10px;
    background: var(--bg); color: var(--fg);
    border: 1px solid var(--border); border-radius: 4px;
    font-size: 14px;
  }}
  button {{
    padding: 8px 14px; background: var(--gold); color: #101520;
    border: 0; border-radius: 4px; font-weight: 700; cursor: pointer;
  }}
  .err {{
    margin: 0 0 12px; padding: 8px 10px;
    border: 1px solid var(--err); color: var(--err); border-radius: 4px; font-size: 13px;
  }}
  .usage {{
    margin-top: 14px; padding: 10px 12px;
    background: var(--panel); border: 1px solid var(--border); border-radius: 6px;
    font-size: 12px; color: var(--muted);
  }}
  code {{ color: var(--teal); font-family: "DejaVu Sans Mono", monospace; font-size: 12px; }}
  ul.recent {{ list-style: none; padding: 0; margin: 0; display: grid; gap: 6px; }}
  ul.recent li {{
    padding: 8px 10px; background: var(--panel); border: 1px solid var(--border); border-radius: 4px;
  }}
  ul.recent a {{ color: var(--fg); text-decoration: none; font-weight: 600; }}
  ul.recent a:hover {{ color: var(--gold); }}
  .meta {{ color: var(--muted); font-size: 12px; display: block; margin-top: 2px; }}
</style>
</head>
<body>
<main>
  <h1>GADGET · VIDEO (640×480 MP4)</h1>
  <p class="sub">RetroFlag GPi Case 2W (Pi Zero 2 W) YouTube → H.264/AAC MP4 stream &amp; download endpoint</p>
  {err_block}
  <form method="GET" action="/video">
    <label for="url">Paste YouTube URL or 11-char Video ID:</label>
    <div class="row">
      <input id="url" name="url" type="text" placeholder="https://www.youtube.com/watch?v=..." required autofocus>
      <button type="submit">Get MP4</button>
    </div>
  </form>
  <div class="usage">
    <div><strong>Direct stream / GPi CLI:</strong></div>
    <div><code>mpv "https://gadget.dylanmccapes.systems/video?url=YOUTUBE_URL"</code></div>
    <div style="margin-top:4px"><code>curl -fL "https://gadget.dylanmccapes.systems/video?url=YOUTUBE_URL" -o clip.mp4</code></div>
    <div style="margin-top:4px"><strong>JSON job API:</strong> <code>GET /video?url=YOUTUBE_URL&amp;format=json</code></div>
  </div>
  {recent_html}
</main>
</body>
</html>
"""
    return page.encode("utf-8")


def render_wait_html(job: VideoJob) -> bytes:
    vid = html.escape(job.video_id)
    st = html.escape(job.status)
    title = html.escape(job.title or job.video_id)
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="3;url=/video/watch/{vid}">
<title>Preparing {title}…</title>
<style>
  body {{ background:#0d121c; color:#eef2f9; font:14px/1.5 sans-serif; padding:24px; max-width:560px; margin:0 auto; }}
  .box {{ background:#192234; border:1px solid #384c6e; border-radius:6px; padding:16px; }}
  h1 {{ font-size:16px; color:#f0bc54; margin:0 0 8px; }}
  code {{ color:#44c6be; }}
</style>
</head>
<body>
  <div class="box">
    <h1>Preparing 640×480 MP4 for Gadget…</h1>
    <p><strong>Video:</strong> {title} (<code>{vid}</code>)</p>
    <p><strong>Stage:</strong> <code>{st}</code> — auto-refreshing every 3 seconds.</p>
  </div>
</body>
</html>
"""
    return page.encode("utf-8")


class GadgetVideoHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "GadgetVideo/1.0"

    def log_message(self, fmt: str, *args: object) -> None:
        print(f"[gadget-video] {self.address_string()} - {fmt % args}", flush=True)

    def _check_auth(self, qs: dict[str, list[str]]) -> bool:
        if not API_TOKEN:
            return True
        auth = (self.headers.get("Authorization") or "").strip()
        if auth == f"Bearer {API_TOKEN}":
            return True
        if (self.headers.get("X-Gadget-Token") or "").strip() == API_TOKEN:
            return True
        q_tok = (qs.get("token") or [""])[0].strip()
        return q_tok == API_TOKEN

    def _wants_json(self, qs: dict[str, list[str]]) -> bool:
        fmt = (qs.get("format") or [""])[0].lower()
        if fmt == "json":
            return True
        accept = (self.headers.get("Accept") or "").lower()
        return "application/json" in accept and "text/html" not in accept

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
        head_only: bool = False,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        if not head_only:
            self.wfile.write(body)

    def _send_json(self, status: int, payload: dict[str, object], head_only: bool = False) -> None:
        raw = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        self._send_bytes(status, raw, "application/json; charset=utf-8", head_only=head_only)

    def _send_redirect(self, location: str, status: int = HTTPStatus.SEE_OTHER) -> None:
        self.send_response(status)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def _serve_mp4_file(self, video_id: str, qs: dict[str, list[str]], head_only: bool = False) -> None:
        mp4 = JOBS.mp4_path(video_id)
        if not mp4.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "MP4 not found", "video_id": video_id}, head_only=head_only)
            return

        st = mp4.stat()
        file_size = st.st_size
        etag = f'"{int(st.st_mtime):x}-{file_size:x}"'

        if self.headers.get("If-None-Match") == etag:
            self.send_response(HTTPStatus.NOT_MODIFIED)
            self.send_header("ETag", etag)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        dl_flag = (qs.get("download") or ["0"])[0] in ("1", "true", "yes")
        disp = "attachment" if dl_flag else "inline"
        filename = f"{video_id}.mp4"

        range_hdr = (self.headers.get("Range") or "").strip()
        start = 0
        end = file_size - 1
        status = HTTPStatus.OK

        if range_hdr:
            m = BYTE_RANGE_RE.match(range_hdr)
            if not m:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{file_size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            s_str, e_str = m.group(1), m.group(2)
            if s_str == "" and e_str != "":
                suffix = int(e_str)
                start = max(0, file_size - suffix)
                end = file_size - 1
            elif s_str != "":
                start = int(s_str)
                end = int(e_str) if e_str != "" else file_size - 1
            if start >= file_size or start > end:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{file_size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            end = min(end, file_size - 1)
            status = HTTPStatus.PARTIAL_CONTENT

        length = (end - start) + 1
        self.send_response(status)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", "public, max-age=3600")
        self.send_header("Content-Disposition", f'{disp}; filename="{filename}"')
        if status == HTTPStatus.PARTIAL_CONTENT:
            self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
        self.end_headers()

        if head_only:
            return

        chunk_sz = 256 * 1024
        try:
            with mp4.open("rb") as fh:
                fh.seek(start)
                remaining = length
                while remaining > 0:
                    buf = fh.read(min(chunk_sz, remaining))
                    if not buf:
                        break
                    self.wfile.write(buf)
                    remaining -= len(buf)
        except (BrokenPipeError, ConnectionResetError):
            return

    def _handle_video_request(
        self, raw_url: str, qs: dict[str, list[str]], head_only: bool = False
    ) -> None:
        vid = extract_youtube_id(raw_url)
        if not vid:
            if self._wants_json(qs):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "Provide a valid YouTube URL or 11-character video ID in 'url'."},
                    head_only=head_only,
                )
            else:
                body = render_landing_html(
                    JOBS.list_recent(),
                    err_msg="Invalid YouTube link. Please paste a youtube.com/watch?v=... or youtu.be/... link.",
                )
                self._send_bytes(HTTPStatus.BAD_REQUEST, body, "text/html; charset=utf-8", head_only=head_only)
            return

        force = (qs.get("force") or ["0"])[0] in ("1", "true")
        async_only = (qs.get("async") or ["0"])[0] in ("1", "true")
        job = JOBS.get_or_start(vid, force=force)

        if not async_only and job.status != "ready":
            job.done_event.wait(timeout=SYNC_WAIT_SEC)

        if self._wants_json(qs):
            code = (
                HTTPStatus.OK
                if job.status == "ready"
                else (HTTPStatus.BAD_GATEWAY if job.status == "error" else HTTPStatus.ACCEPTED)
            )
            self._send_json(code, job.to_dict(), head_only=head_only)
            return

        if job.status == "ready":
            dl_suffix = "?download=1" if (qs.get("download") or ["0"])[0] in ("1", "true") else ""
            self._send_redirect(f"/video/files/{quote(vid)}.mp4{dl_suffix}")
            return

        if job.status == "error":
            body = render_landing_html(JOBS.list_recent(), err_msg=f"Conversion failed: {job.error}")
            self._send_bytes(HTTPStatus.BAD_GATEWAY, body, "text/html; charset=utf-8", head_only=head_only)
            return

        # Still processing after SYNC_WAIT_SEC: return browser auto-refresh page
        self._send_bytes(HTTPStatus.ACCEPTED, render_wait_html(job), "text/html; charset=utf-8", head_only=head_only)

    def _handle_chat_health(self, head_only: bool = False) -> None:
        try:
            req = urllib.request.Request(f"{OLLAMA_BASE_URL}/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=4.0) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            models = [
                str(m.get("name") or "")
                for m in (data.get("models") or [])
                if isinstance(m, dict) and m.get("name")
            ]
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "service": "gadget-chat",
                    "default_model": DEFAULT_CHAT_MODEL,
                    "model_ready": DEFAULT_CHAT_MODEL in models,
                    "models": models,
                },
                head_only=head_only,
            )
        except Exception as exc:
            self._send_json(
                HTTPStatus.BAD_GATEWAY,
                {
                    "ok": False,
                    "service": "gadget-chat",
                    "default_model": DEFAULT_CHAT_MODEL,
                    "error": f"Ollama unreachable: {exc}",
                },
                head_only=head_only,
            )

    def _handle_chat_post(self, qs: dict[str, list[str]]) -> None:
        length = int(self.headers.get("Content-Length") or "0")
        if length > 256 * 1024:
            self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "Chat request body too large (max 256 KiB)"})
            return

        raw_body = self.rfile.read(length).decode("utf-8", errors="replace") if length > 0 else ""
        ctype = (self.headers.get("Content-Type") or "").lower()

        model = (qs.get("model") or [DEFAULT_CHAT_MODEL])[0].strip() or DEFAULT_CHAT_MODEL
        stream = (qs.get("stream") or ["0"])[0].lower() in ("1", "true", "yes")
        think = (qs.get("think") or ["0"])[0].lower() in ("1", "true", "yes")
        plain_text = (qs.get("format") or [""])[0].lower() == "text"
        system_prompt = (qs.get("system") or [""])[0].strip()
        options: dict[str, object] | None = None
        messages: list[dict[str, str]] = []

        if raw_body:
            if "application/json" in ctype or raw_body.lstrip().startswith("{"):
                try:
                    data = json.loads(raw_body)
                except Exception:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body"})
                    return
                if not isinstance(data, dict):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "JSON body must be an object"})
                    return
                if data.get("model"):
                    model = str(data["model"]).strip()
                if "stream" in data:
                    stream = bool(data["stream"])
                if "think" in data:
                    think = bool(data["think"])
                if data.get("format") == "text":
                    plain_text = True
                if isinstance(data.get("options"), dict):
                    options = data["options"]
                if data.get("system") and isinstance(data["system"], str):
                    system_prompt = data["system"].strip()

                raw_msgs = data.get("messages")
                if isinstance(raw_msgs, list):
                    for item in raw_msgs:
                        if isinstance(item, dict):
                            role = str(item.get("role") or "user").strip().lower()
                            content = str(item.get("content") or "")
                            if role in ("system", "user", "assistant", "tool") and content != "":
                                messages.append({"role": role, "content": content})

                if not messages:
                    prompt = str(data.get("prompt") or data.get("q") or data.get("message") or "").strip()
                    if prompt:
                        if system_prompt:
                            messages.append({"role": "system", "content": system_prompt})
                        messages.append({"role": "user", "content": prompt})
            elif "application/x-www-form-urlencoded" in ctype:
                fqs = parse_qs(raw_body)
                prompt = (fqs.get("prompt") or fqs.get("q") or [""])[0].strip()
                if fqs.get("model"):
                    model = fqs["model"][0].strip() or model
                if fqs.get("think"):
                    think = fqs["think"][0].lower() in ("1", "true", "yes")
                if prompt:
                    if system_prompt:
                        messages.append({"role": "system", "content": system_prompt})
                    messages.append({"role": "user", "content": prompt})
            else:
                prompt = raw_body.strip()
                if prompt:
                    if system_prompt:
                        messages.append({"role": "system", "content": system_prompt})
                    messages.append({"role": "user", "content": prompt})

        if not messages:
            q_fallback = (qs.get("q") or qs.get("prompt") or [""])[0].strip()
            if q_fallback:
                if system_prompt:
                    messages.append({"role": "system", "content": system_prompt})
                messages.append({"role": "user", "content": q_fallback})

        if not messages:
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "Provide 'messages' list or 'prompt' string in POST /chat."},
            )
            return

        if not MODEL_NAME_RE.fullmatch(model):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid model name"})
            return

        self._proxy_ollama_chat(
            model=model,
            messages=messages,
            stream=stream,
            think=think,
            options=options,
            plain_text=plain_text,
            head_only=False,
        )

    def _proxy_ollama_chat(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        stream: bool,
        think: bool,
        options: dict[str, object] | None,
        plain_text: bool = False,
        head_only: bool = False,
    ) -> None:
        if not MODEL_NAME_RE.fullmatch(model):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid model name"}, head_only=head_only)
            return

        payload: dict[str, object] = {
            "model": model,
            "messages": messages,
            "stream": bool(stream and not head_only),
            "think": bool(think),
        }
        if options:
            payload["options"] = options

        body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"{OLLAMA_BASE_URL}/api/chat",
            data=body_bytes,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            upstream = urllib.request.urlopen(req, timeout=CHAT_TIMEOUT_SEC)
        except urllib.error.HTTPError as exc:
            err_raw = ""
            try:
                err_raw = exc.read().decode("utf-8", errors="replace")[:500]
            except Exception:
                pass
            self._send_json(
                HTTPStatus.BAD_GATEWAY,
                {"ok": False, "error": f"Ollama HTTP {exc.code}", "detail": err_raw},
                head_only=head_only,
            )
            return
        except Exception as exc:
            self._send_json(
                HTTPStatus.BAD_GATEWAY,
                {"ok": False, "error": f"Ollama request failed: {exc}"},
                head_only=head_only,
            )
            return

        with upstream:
            if stream and not head_only:
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Accel-Buffering", "no")
                self.end_headers()
                try:
                    for raw_line in upstream:
                        if not raw_line:
                            continue
                        self.wfile.write(raw_line if raw_line.endswith(b"\n") else raw_line + b"\n")
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    return
                return

            raw_resp = upstream.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw_resp)
            except Exception:
                self._send_json(
                    HTTPStatus.BAD_GATEWAY,
                    {"ok": False, "error": "Invalid JSON returned from Ollama"},
                    head_only=head_only,
                )
                return

            msg = parsed.get("message") if isinstance(parsed, dict) else {}
            if not isinstance(msg, dict):
                msg = {}
            reply = str(msg.get("content") or "")

            if plain_text:
                out = (reply + ("\n" if not reply.endswith("\n") else "")).encode("utf-8")
                self._send_bytes(HTTPStatus.OK, out, "text/plain; charset=utf-8", head_only=head_only)
                return

            result: dict[str, object] = {
                "ok": True,
                "model": parsed.get("model") or model,
                "reply": reply,
                "message": msg,
                "done": bool(parsed.get("done", True)),
            }
            for k in ("done_reason", "total_duration", "eval_count", "eval_duration"):
                if isinstance(parsed, dict) and k in parsed:
                    result[k] = parsed[k]
            self._send_json(HTTPStatus.OK, result, head_only=head_only)

    def _dispatch(self, head_only: bool = False) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        qs = parse_qs(parsed.query)

        if not self._check_auth(qs):
            self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Unauthorized"}, head_only=head_only)
            return

        if path in ("/health", "/video/health"):
            self._send_json(
                HTTPStatus.OK,
                {"ok": True, "service": "gadget-video", **JOBS.cache_stats()},
                head_only=head_only,
            )
            return

        if path in ("/chat/health", "/video/chat/health"):
            self._handle_chat_health(head_only=head_only)
            return

        if path in ("/chat", "/video/chat"):
            raw_prompt = (qs.get("q") or qs.get("prompt") or [""])[0].strip()
            if raw_prompt:
                model = (qs.get("model") or [DEFAULT_CHAT_MODEL])[0].strip() or DEFAULT_CHAT_MODEL
                think = (qs.get("think") or ["0"])[0].lower() in ("1", "true", "yes")
                system_prompt = (qs.get("system") or [""])[0].strip()
                msgs: list[dict[str, str]] = []
                if system_prompt:
                    msgs.append({"role": "system", "content": system_prompt})
                msgs.append({"role": "user", "content": raw_prompt})
                self._proxy_ollama_chat(
                    model=model,
                    messages=msgs,
                    stream=False,
                    think=think,
                    options=None,
                    plain_text=(qs.get("format") or [""])[0].lower() == "text",
                    head_only=head_only,
                )
            else:
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "service": "gadget.dylanmccapes.systems/chat",
                        "default_model": DEFAULT_CHAT_MODEL,
                        "usage": {
                            "post_json": 'POST /chat {"messages":[{"role":"user","content":"..."}], "model":"qwen3:8b", "stream":false}',
                            "post_prompt": 'POST /chat {"prompt":"...", "model":"qwen3:8b"}',
                            "get_quick": "GET /chat?q=hello",
                        },
                    },
                    head_only=head_only,
                )
            return

        if path in ("/", "/video"):
            raw_url = (qs.get("url") or qs.get("v") or [""])[0].strip()
            if raw_url:
                self._handle_video_request(raw_url, qs, head_only=head_only)
            else:
                if self._wants_json(qs):
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "service": "gadget.dylanmccapes.systems/video",
                            "usage": "GET /video?url=<youtube_url> or POST /video {\"url\": \"...\"}",
                            "recent": JOBS.list_recent(),
                        },
                        head_only=head_only,
                    )
                else:
                    self._send_bytes(
                        HTTPStatus.OK,
                        render_landing_html(JOBS.list_recent()),
                        "text/html; charset=utf-8",
                        head_only=head_only,
                    )
            return

        m_status = re.fullmatch(r"/video/status/([A-Za-z0-9_-]{11})", path)
        if m_status:
            vid = m_status.group(1)
            job = JOBS.get_status(vid)
            if not job:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown video_id", "video_id": vid}, head_only=head_only)
            else:
                self._send_json(HTTPStatus.OK, job.to_dict(), head_only=head_only)
            return

        m_watch = re.fullmatch(r"/video/watch/([A-Za-z0-9_-]{11})", path)
        if m_watch:
            vid = m_watch.group(1)
            job = JOBS.get_status(vid)
            if not job:
                self._send_redirect("/video")
                return
            if job.status == "ready":
                self._send_redirect(f"/video/files/{vid}.mp4")
                return
            if job.status == "error":
                body = render_landing_html(JOBS.list_recent(), err_msg=f"Conversion failed: {job.error}")
                self._send_bytes(HTTPStatus.BAD_GATEWAY, body, "text/html; charset=utf-8", head_only=head_only)
                return
            self._send_bytes(HTTPStatus.ACCEPTED, render_wait_html(job), "text/html; charset=utf-8", head_only=head_only)
            return

        m_file = re.fullmatch(r"/video/files/([A-Za-z0-9_-]{11})\.mp4", path)
        if m_file:
            self._serve_mp4_file(m_file.group(1), qs, head_only=head_only)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found", "path": path}, head_only=head_only)

    def do_GET(self) -> None:
        self._dispatch(head_only=False)

    def do_HEAD(self) -> None:
        self._dispatch(head_only=True)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        qs = parse_qs(parsed.query)

        if not self._check_auth(qs):
            self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Unauthorized"})
            return

        if path in ("/chat", "/video/chat"):
            self._handle_chat_post(qs)
            return

        if path not in ("/", "/video"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "POST only supported on /video or /chat"})
            return

        length = int(self.headers.get("Content-Length") or "0")
        if length > 64 * 1024:
            self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "Request body too large"})
            return
        raw_body = self.rfile.read(length).decode("utf-8", errors="replace") if length > 0 else ""
        ctype = (self.headers.get("Content-Type") or "").lower()

        raw_url = (qs.get("url") or [""])[0].strip()
        if not raw_url and raw_body:
            if "application/json" in ctype:
                try:
                    data = json.loads(raw_body)
                    if isinstance(data, dict):
                        raw_url = str(data.get("url") or data.get("v") or "").strip()
                        if "async" in data:
                            qs["async"] = ["1" if data["async"] else "0"]
                except Exception:
                    raw_url = ""
            elif "application/x-www-form-urlencoded" in ctype:
                fqs = parse_qs(raw_body)
                raw_url = (fqs.get("url") or fqs.get("v") or [""])[0].strip()
            else:
                raw_url = raw_body.strip()

        self._handle_video_request(raw_url, qs, head_only=False)


def main() -> None:
    FILES_DIR.mkdir(parents=True, exist_ok=True)
    JOBS.evict_lru()
    srv = ThreadingHTTPServer((HOST, PORT), GadgetVideoHandler)
    print(
        f"[gadget-video] listening on http://{HOST}:{PORT}/video "
        f"(cache={FILES_DIR}, cap={MAX_CACHE_BYTES // (1024**2)} MiB)",
        flush=True,
    )
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
