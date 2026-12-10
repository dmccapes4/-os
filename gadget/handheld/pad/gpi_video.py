#!/usr/bin/env python3
"""Gadget Video client, offline MP4 store, YouTube search & mpv gamepad bridge.

Interfaces with https://gadget.dylanmccapes.systems/video (<=640x480 H.264/AAC
+faststart MP4 transcoder & HTTP 206 Range server) on the RetroFlag GPi Case 2W.

CLI usage:
  gpi_video.py <youtube_url_or_11char_id> [--out FILE.mp4] [--server URL]
  gpi_video.py --list [--server URL]
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import html
import json
import os
from pathlib import Path
import re
import select
import shutil
import socket
import subprocess
import sys
import time
from typing import Callable
import urllib.error
import urllib.parse
import urllib.request

try:
    from evdev import InputDevice, ecodes, list_devices
except ImportError:  # pragma: no cover - host unit test environments without evdev
    InputDevice = None  # type: ignore[assignment]
    ecodes = None  # type: ignore[assignment]
    list_devices = None  # type: ignore[assignment]

DEFAULT_SERVER_URL = "https://gadget.dylanmccapes.systems/video"
DEFAULT_DOWNLOAD_DIRS: tuple[Path, ...] = (
    Path("/var/lib/gpi-video/downloads"),
    Path.home() / ".cache" / "gpi-video" / "downloads",
)
CONFIG_ENV_PATHS: tuple[Path, ...] = (
    Path("/etc/gpi-video/video.env"),
    Path.home() / ".config" / "gadget-video" / "config.env",
)

YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
ALLOWED_YT_HOSTS = frozenset({
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
})

# GPi Case 2W (045e:028e xpad) evdev keycodes -> faceplate labels on this unit:
EV_BTN_B = 304       # South ("B"): Quit playback
EV_BTN_A = 305       # East  ("A"): Play / Pause
EV_BTN_X = 307       # North ("X"): Cycle aspect ratio (Original <-> 4:3)
EV_BTN_Y = 308       # West  ("Y"): Restart from 0:00
EV_BTN_L = 310       # Left shoulder ("L"): Speed -0.25x
EV_BTN_R = 311       # Right shoulder ("R"): Speed +0.25x
EV_BTN_SELECT = 314  # Select: Toggle persistent OSD progress bar
EV_BTN_START = 315   # Start: Play / Pause
EV_BTN_FLAG = 316    # RetroFlag Home ("Flag"): Quit playback

ABS_HAT0X = 16
ABS_HAT0Y = 17

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)


@dataclass
class VideoEntry:
    video_id: str
    title: str = ""
    status: str = "unknown"
    duration: float = 0.0
    width: int = 0
    height: int = 0
    size_bytes: int = 0
    mp4_url: str = ""
    status_url: str = ""
    youtube_url: str = ""
    channel: str = ""
    error: str = ""
    local_path: str = ""

    @property
    def display_title(self) -> str:
        clean = (self.title or "").strip()
        if clean.endswith(" - YouTube"):
            clean = clean[:-10].strip()
        return clean or f"YouTube [{self.video_id}]"

    @property
    def is_ready(self) -> bool:
        return self.status == "ready" or bool(self.mp4_url) or bool(self.local_path)


def format_duration(seconds: float) -> str:
    if seconds <= 0:
        return "--:--"
    total = int(round(seconds))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs}:{mins:02d}:{secs:02d}"
    return f"{mins}:{secs:02d}"


def format_size_mb(size_bytes: int) -> str:
    if size_bytes <= 0:
        return ""
    mb = size_bytes / (1024 * 1024)
    if mb >= 100:
        return f"{mb:.0f} MB"
    return f"{mb:.1f} MB"


def parse_duration_text(text: str) -> float:
    parts = [p.strip() for p in text.strip().split(":") if p.strip()]
    if not parts or not all(p.isdigit() for p in parts):
        return 0.0
    acc = 0
    for p in parts:
        acc = acc * 60 + int(p)
    return float(acc)


def _read_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    try:
        for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.startswith("export "):
                line = line[7:].strip()
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
                v = v[1:-1]
            out[k] = v
    except OSError:
        pass
    return out


def load_video_config(env_paths: tuple[Path, ...] = CONFIG_ENV_PATHS) -> tuple[str, str]:
    """Return (server_url, shared_token) from environment or config files."""
    merged: dict[str, str] = {}
    for p in reversed(env_paths):
        merged.update(_read_env_file(p))
    url = (
        os.environ.get("GADGET_VIDEO_URL")
        or os.environ.get("GADGET_VIDEO_ENDPOINT")
        or merged.get("GADGET_VIDEO_URL")
        or merged.get("GADGET_VIDEO_ENDPOINT")
        or DEFAULT_SERVER_URL
    ).strip().rstrip("/")
    token = (
        os.environ.get("GADGET_VIDEO_TOKEN")
        or merged.get("GADGET_VIDEO_TOKEN")
        or ""
    ).strip()
    return url, token


def pick_downloads_dir(candidates: tuple[Path, ...] = DEFAULT_DOWNLOAD_DIRS) -> Path:
    for cand in candidates:
        try:
            cand.mkdir(parents=True, exist_ok=True)
            if os.access(cand, os.W_OK):
                return cand
        except OSError:
            continue
    fallback = Path("/tmp/gpi-video/downloads")
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def parse_youtube_id(raw: str) -> str:
    """Strictly extract an 11-character YouTube video ID or raise ValueError."""
    val = (raw or "").strip()
    if not val:
        raise ValueError("Enter a YouTube URL or 11-character Video ID.")
    if YT_ID_RE.match(val):
        return val

    if not re.match(r"^https?://", val, flags=re.IGNORECASE):
        if any( val.lower().startswith(h + "/") for h in ALLOWED_YT_HOSTS ):
            val = "https://" + val
        else:
            raise ValueError(f"Not a valid YouTube URL or 11-char ID: {raw!r}")

    parsed = urllib.parse.urlparse(val)
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_YT_HOSTS:
        raise ValueError(f"Unsupported video host '{host}' (YouTube only).")

    candidate = ""
    path_parts = [p for p in parsed.path.split("/") if p]
    if host in ("youtu.be", "www.youtu.be"):
        if path_parts:
            candidate = path_parts[0]
    elif path_parts:
        head = path_parts[0].lower()
        if head == "watch":
            qs = urllib.parse.parse_qs(parsed.query)
            v_list = qs.get("v") or []
            if v_list:
                candidate = v_list[0]
        elif head in ("shorts", "embed", "live", "v") and len(path_parts) >= 2:
            candidate = path_parts[1]
    else:
        qs = urllib.parse.parse_qs(parsed.query)
        v_list = qs.get("v") or []
        if v_list:
            candidate = v_list[0]

    if not YT_ID_RE.match(candidate):
        raise ValueError(f"Could not extract an 11-character YouTube ID from {raw!r}.")
    return candidate


def canonical_youtube_url(raw: str) -> tuple[str, str]:
    vid = parse_youtube_id(raw)
    return vid, f"https://www.youtube.com/watch?v={vid}"


def _auth_headers(token: str = "") -> dict[str, str]:
    headers = {
        "User-Agent": "GadgetVideo-GPiCase2W/1.0",
        "Accept": "application/json, text/html;q=0.8, */*;q=0.5",
    }
    if token:
        headers["X-Gadget-Token"] = token
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _entry_from_dict(data: dict[str, object]) -> VideoEntry:
    vid = str(data.get("video_id") or "").strip()
    return VideoEntry(
        video_id=vid,
        title=str(data.get("title") or "").strip(),
        status=str(data.get("status") or "unknown").strip(),
        duration=float(data.get("duration") or 0.0),
        width=int(data.get("width") or 0),
        height=int(data.get("height") or 0),
        size_bytes=int(data.get("size_bytes") or 0),
        mp4_url=str(data.get("mp4_url") or "").strip(),
        status_url=str(data.get("status_url") or "").strip(),
        youtube_url=str(data.get("youtube_url") or (f"https://www.youtube.com/watch?v={vid}" if vid else "")),
        channel=str(data.get("channel") or "").strip(),
        error=str(data.get("error") or data.get("detail") or "").strip(),
        local_path=str(data.get("local_path") or "").strip(),
    )


def resolve_mp4_url(entry: VideoEntry, base_url: str = DEFAULT_SERVER_URL, token: str = "") -> str:
    """Resolve an entry's relative or absolute MP4 stream URL."""
    base = base_url.rstrip("/")
    parsed_base = urllib.parse.urlparse(base)
    origin = f"{parsed_base.scheme}://{parsed_base.netloc}"

    raw_mp4 = (entry.mp4_url or "").strip()
    if raw_mp4.startswith("http://") or raw_mp4.startswith("https://"):
        full = raw_mp4
    elif raw_mp4.startswith("/"):
        full = origin + raw_mp4
    elif entry.video_id:
        full = f"{base}?{urllib.parse.urlencode({'url': f'https://www.youtube.com/watch?v={entry.video_id}'})}"
    else:
        raise ValueError("Video entry has neither mp4_url nor video_id.")

    if token and "token=" not in full:
        sep = "&" if "?" in full else "?"
        full = f"{full}{sep}{urllib.parse.urlencode({'token': token})}"
    return full


def _http_get_json(url: str, token: str = "", timeout: float = 10.0) -> dict[str, object]:
    req = urllib.request.Request(url, headers=_auth_headers(token), method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return json.loads(body)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace")
            err_json = json.loads(err_body)
            detail = str(err_json.get("error") or err_json.get("detail") or err_body[:160])
        except Exception:
            detail = f"HTTP {exc.code}: {exc.reason}"
        raise RuntimeError(detail) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Server unreachable: {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError("Invalid JSON response from video server.") from exc


_RECENT_HTML_RE = re.compile(
    r'<a\s+href="(?P<mp4>/video/files/(?P<id>[A-Za-z0-9_-]{11})\.mp4)"[^>]*>(?P<title>.*?)</a>'
    r'(?:\s*<span\s+class="meta">\((?P<meta>.*?)\)</span>)?',
    flags=re.DOTALL,
)


def parse_recent_html(raw_html: str) -> list[VideoEntry]:
    out: list[VideoEntry] = []
    for m in _RECENT_HTML_RE.finditer(raw_html):
        vid = m.group("id")
        title = html.unescape(re.sub(r"<[^>]+>", "", m.group("title"))).strip()
        meta = html.unescape(re.sub(r"<[^>]+>", "", m.group("meta") or "")).strip()
        w, h, dur, sz = 0, 0, 0.0, 0
        for part in [p.strip() for p in meta.split("·")]:
            res_m = re.match(r"^(\d+)x(\d+)$", part)
            if res_m:
                w, h = int(res_m.group(1)), int(res_m.group(2))
            elif part.endswith("s") and part[:-1].replace(".", "", 1).isdigit():
                dur = float(part[:-1])
            elif part.endswith("MB"):
                num = part[:-2].strip()
                try:
                    sz = int(float(num) * 1024 * 1024)
                except ValueError:
                    pass
        out.append(
            VideoEntry(
                video_id=vid,
                title=title,
                status="ready",
                duration=dur,
                width=w,
                height=h,
                size_bytes=sz,
                mp4_url=m.group("mp4"),
                youtube_url=f"https://www.youtube.com/watch?v={vid}",
            )
        )
    return out


def fetch_server_recent(
    base_url: str = DEFAULT_SERVER_URL,
    token: str = "",
    timeout: float = 8.0,
) -> list[VideoEntry]:
    """Fetch ready cached MP4s from GET /video?format=json (with HTML fallback)."""
    base = base_url.rstrip("/")
    url = f"{base}?format=json"
    req = urllib.request.Request(url, headers=_auth_headers(token), method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code} from {base}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Offline or unreachable ({exc.reason})") from exc

    try:
        payload = json.loads(raw)
        items = payload.get("recent") or []
        if isinstance(items, list):
            return [_entry_from_dict(it) for it in items if isinstance(it, dict) and it.get("video_id")]
    except json.JSONDecodeError:
        pass
    return parse_recent_html(raw)


def submit_async_job(
    target: str,
    base_url: str = DEFAULT_SERVER_URL,
    token: str = "",
    timeout: float = 15.0,
) -> VideoEntry:
    """Submit ?url=<youtube_url>&async=1&format=json and return initial VideoEntry."""
    _, yt_url = canonical_youtube_url(target)
    base = base_url.rstrip("/")
    qs = urllib.parse.urlencode({"url": yt_url, "async": "1", "format": "json"})
    data = _http_get_json(f"{base}?{qs}", token=token, timeout=timeout)
    entry = _entry_from_dict(data)
    if entry.status == "error":
        raise RuntimeError(entry.error or f"Transcode error for {entry.video_id}")
    return entry


def poll_job_status(
    video_id: str,
    base_url: str = DEFAULT_SERVER_URL,
    token: str = "",
    timeout: float = 10.0,
) -> VideoEntry:
    """Query GET /video/status/<video_id>."""
    vid = parse_youtube_id(video_id)
    base = base_url.rstrip("/")
    data = _http_get_json(f"{base}/status/{vid}", token=token, timeout=timeout)
    return _entry_from_dict(data)


def wait_until_ready(
    target: str,
    base_url: str = DEFAULT_SERVER_URL,
    token: str = "",
    poll_interval: float = 1.2,
    max_wait: float = 600.0,
    on_tick: Callable[[VideoEntry, float], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> VideoEntry:
    """Submit async transcode/remux job and poll /video/status/<id> until ready."""
    t0 = time.monotonic()
    entry = submit_async_job(target, base_url=base_url, token=token)
    if on_tick is not None:
        on_tick(entry, 0.0)
    if entry.status == "ready" and entry.mp4_url:
        return entry

    vid = entry.video_id or parse_youtube_id(target)
    while True:
        if should_cancel is not None and should_cancel():
            raise InterruptedError("Cancelled by operator.")
        elapsed = time.monotonic() - t0
        if elapsed > max_wait:
            raise TimeoutError(f"Timed out after {int(max_wait)}s waiting for {vid}.")

        deadline = time.monotonic() + poll_interval
        while time.monotonic() < deadline:
            if should_cancel is not None and should_cancel():
                raise InterruptedError("Cancelled by operator.")
            time.sleep(0.08)

        entry = poll_job_status(vid, base_url=base_url, token=token)
        if on_tick is not None:
            on_tick(entry, time.monotonic() - t0)
        if entry.status == "ready" and entry.mp4_url:
            return entry
        if entry.status == "error":
            raise RuntimeError(entry.error or f"Backend failed transcoding {vid}.")


# --- Offline Local MP4 Store (/var/lib/gpi-video/downloads) ---


def list_local_videos(downloads_dir: Path) -> list[VideoEntry]:
    if not downloads_dir.is_dir():
        return []
    items: list[tuple[float, VideoEntry]] = []
    for mp4 in downloads_dir.glob("*.mp4"):
        vid = mp4.stem
        if not YT_ID_RE.match(vid):
            continue
        try:
            st = mp4.stat()
        except OSError:
            continue
        meta_path = downloads_dir / f"{vid}.json"
        meta: dict[str, object] = {}
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        entry = VideoEntry(
            video_id=vid,
            title=str(meta.get("title") or vid),
            status="ready",
            duration=float(meta.get("duration") or 0.0),
            width=int(meta.get("width") or 0),
            height=int(meta.get("height") or 0),
            size_bytes=st.st_size,
            mp4_url=str(meta.get("mp4_url") or ""),
            youtube_url=f"https://www.youtube.com/watch?v={vid}",
            channel=str(meta.get("channel") or ""),
            local_path=str(mp4),
        )
        items.append((st.st_mtime, entry))
    items.sort(key=lambda pair: pair[0], reverse=True)
    return [entry for _, entry in items]


def merge_library(server_items: list[VideoEntry], local_items: list[VideoEntry]) -> list[VideoEntry]:
    """Merge local saved MP4s and server-cached MP4s without duplicates."""
    local_by_id = {it.video_id: it for it in local_items}
    merged: list[VideoEntry] = []
    seen: set[str] = set()

    for srv in server_items:
        loc = local_by_id.get(srv.video_id)
        if loc is not None:
            srv.local_path = loc.local_path
            if not srv.size_bytes:
                srv.size_bytes = loc.size_bytes
        merged.append(srv)
        seen.add(srv.video_id)

    for loc in local_items:
        if loc.video_id not in seen:
            merged.append(loc)
            seen.add(loc.video_id)
    return merged


def download_video_mp4(
    entry: VideoEntry,
    dest_path: Path,
    base_url: str = DEFAULT_SERVER_URL,
    token: str = "",
    on_progress: Callable[[int, int], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> Path:
    """Download ready MP4 atomically to dest_path (+ sidecar JSON if in downloads dir)."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    part_path = dest_path.with_suffix(dest_path.suffix + ".part")
    stream_url = resolve_mp4_url(entry, base_url=base_url, token=token)
    headers = _auth_headers(token)
    req = urllib.request.Request(stream_url, headers=headers, method="GET")

    downloaded = 0
    try:
        with urllib.request.urlopen(req, timeout=25.0) as resp:
            total = int(resp.headers.get("Content-Length") or entry.size_bytes or 0)
            with open(part_path, "wb") as out_f:
                while True:
                    if should_cancel is not None and should_cancel():
                        raise InterruptedError("Download cancelled.")
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out_f.write(chunk)
                    downloaded += len(chunk)
                    if on_progress is not None:
                        on_progress(downloaded, total)
        part_path.replace(dest_path)
    except BaseException:
        try:
            part_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise

    if YT_ID_RE.match(dest_path.stem):
        meta_path = dest_path.with_suffix(".json")
        meta = {
            "video_id": entry.video_id,
            "title": entry.display_title,
            "duration": entry.duration,
            "width": entry.width,
            "height": entry.height,
            "size_bytes": downloaded,
            "mp4_url": entry.mp4_url,
            "channel": entry.channel,
            "saved_at": int(time.time()),
        }
        try:
            meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        except OSError:
            pass
    return dest_path


def delete_local_video(video_id: str, downloads_dir: Path) -> bool:
    vid = parse_youtube_id(video_id)
    mp4 = downloads_dir / f"{vid}.mp4"
    meta = downloads_dir / f"{vid}.json"
    existed = mp4.is_file()
    mp4.unlink(missing_ok=True)
    meta.unlink(missing_ok=True)
    return existed


# --- Keyless YouTube Search (ytInitialData + ddgr fallback) ---


def _extract_runs_text(node: object) -> str:
    if not isinstance(node, dict):
        return ""
    if "simpleText" in node:
        return str(node["simpleText"])
    runs = node.get("runs")
    if isinstance(runs, list):
        return "".join(str(r.get("text", "")) for r in runs if isinstance(r, dict))
    return ""


def _walk_video_renderers(obj: object, out: list[VideoEntry], seen: set[str], limit: int) -> None:
    if len(out) >= limit:
        return
    if isinstance(obj, dict):
        vr = obj.get("videoRenderer")
        if isinstance(vr, dict):
            vid = str(vr.get("videoId") or "")
            if YT_ID_RE.match(vid) and vid not in seen:
                title = _extract_runs_text(vr.get("title")).strip()
                dur_txt = _extract_runs_text(vr.get("lengthText")).strip()
                channel = _extract_runs_text(vr.get("ownerText") or vr.get("longBylineText")).strip()
                if title:
                    seen.add(vid)
                    out.append(
                        VideoEntry(
                            video_id=vid,
                            title=title,
                            status="remote",
                            duration=parse_duration_text(dur_txt),
                            youtube_url=f"https://www.youtube.com/watch?v={vid}",
                            channel=channel,
                        )
                    )
                    if len(out) >= limit:
                        return
        for val in obj.values():
            _walk_video_renderers(val, out, seen, limit)
    elif isinstance(obj, list):
        for item in obj:
            _walk_video_renderers(item, out, seen, limit)


_YT_INIT_RE = re.compile(r"var\s+ytInitialData\s*=\s*(\{.*?\});\s*</script>", flags=re.DOTALL)


def parse_youtube_search_html(raw_html: str, max_results: int = 12) -> list[VideoEntry]:
    m = _YT_INIT_RE.search(raw_html)
    if not m:
        return []
    try:
        data = json.loads(m.group(1))
    except json.JSONDecodeError:
        return []
    results: list[VideoEntry] = []
    _walk_video_renderers(data, results, set(), max_results)
    return results


def search_youtube(query: str, max_results: int = 12, timeout: float = 8.0) -> list[VideoEntry]:
    """Search YouTube by topic/keywords (or direct URL/ID) with zero API keys."""
    q = (query or "").strip()
    if not q:
        return []

    # If the operator typed a direct 11-char ID or YouTube URL in search, return it directly!
    try:
        vid, yt_url = canonical_youtube_url(q)
        return [VideoEntry(video_id=vid, title=f"Direct Video [{vid}]", status="remote", youtube_url=yt_url)]
    except ValueError:
        pass

    # 1. Primary: direct YouTube results ytInitialData JSON
    qs = urllib.parse.urlencode({"search_query": q, "hl": "en"})
    req = urllib.request.Request(
        f"https://www.youtube.com/results?{qs}",
        headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw_html = resp.read().decode("utf-8", errors="replace")
        found = parse_youtube_search_html(raw_html, max_results=max_results)
        if found:
            return found
    except Exception:
        pass

    # 2. Fallback: ddgr --json filtered strictly to valid YouTube watch/short IDs
    ddgr_bin = shutil.which("ddgr")
    if ddgr_bin:
        try:
            proc = subprocess.run(
                [ddgr_bin, "--json", "--noprompt", "-n", str(min(max_results + 5, 20)), f"site:youtube.com/watch {q}"],
                capture_output=True,
                text=True,
                timeout=timeout + 4.0,
                check=False,
            )
            if proc.stdout.strip().startswith("["):
                rows = json.loads(proc.stdout)
                out: list[VideoEntry] = []
                seen: set[str] = set()
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    try:
                        vid = parse_youtube_id(str(row.get("url") or ""))
                    except ValueError:
                        continue
                    if vid in seen:
                        continue
                    seen.add(vid)
                    title = str(row.get("title") or vid).strip()
                    if title.endswith(" - YouTube"):
                        title = title[:-10].strip()
                    out.append(
                        VideoEntry(
                            video_id=vid,
                            title=title,
                            status="remote",
                            youtube_url=f"https://www.youtube.com/watch?v={vid}",
                        )
                    )
                    if len(out) >= max_results:
                        break
                return out
        except Exception:
            pass
    return []


# --- Fullscreen mpv Player with GPi Case 2W Gamepad IPC Controller ---


def _find_gamepad_evdev() -> object | None:
    if list_devices is None or InputDevice is None:
        return None
    for path in list_devices():
        try:
            dev = InputDevice(path)
            name = (dev.name or "").lower()
            if "x-box" in name or "xbox" in name or "gamepad" in name or "retroflag" in name:
                return dev
        except Exception:
            continue
    return None


def _mpv_ipc_send(sock_path: Path, command: list[object]) -> None:
    if not sock_path.exists():
        return
    payload = (json.dumps({"command": command}) + "\n").encode("utf-8")
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.settimeout(0.25)
        s.connect(str(sock_path))
        s.sendall(payload)
    except OSError:
        pass
    finally:
        try:
            s.close()
        except OSError:
            pass


def build_mpv_command(
    source: str,
    ipc_sock: Path,
    title: str = "",
    token: str = "",
) -> list[str]:
    cmd = [
        "mpv",
        "--no-config",
        "--fs",
        "--keep-open=no",
        "--ao=alsa",
        "--hwdec=v4l2m2m-copy",
        "--vd-lavc-threads=4",
        "--cache=yes",
        "--demuxer-max-bytes=16MiB",
        "--demuxer-max-back-bytes=4MiB",
        "--osd-level=1",
        "--osd-bar=yes",
        "--osd-font-size=26",
        "--osd-duration=1800",
        f"--input-ipc-server={ipc_sock}",
    ]
    if title:
        cmd.append(f"--force-media-title={title}")
    if token and (source.startswith("http://") or source.startswith("https://")):
        cmd.append(f"--http-header-fields=X-Gadget-Token: {token}")
    cmd.append(source)
    return cmd


def play_video_mpv(source: str, title: str = "", token: str = "") -> int:
    """Launch fullscreen mpv (or ffplay fallback) with live GPi Case 2W gamepad controls."""
    mpv_bin = shutil.which("mpv")
    if not mpv_bin:
        ffplay_bin = shutil.which("ffplay")
        if not ffplay_bin:
            raise RuntimeError("Neither mpv nor ffplay is installed on this device.")
        cmd = [ffplay_bin, "-fs", "-autoexit", "-loglevel", "warning"]
        if title:
            cmd.extend(["-window_title", title])
        cmd.append(source)
        return subprocess.run(cmd, check=False).returncode

    ipc_sock = Path(f"/tmp/gpi-mpv-{os.getpid()}-{int(time.monotonic() * 1000)}.sock")
    ipc_sock.unlink(missing_ok=True)
    cmd = build_mpv_command(source=source, ipc_sock=ipc_sock, title=title, token=token)
    cmd[0] = mpv_bin

    pad = _find_gamepad_evdev()
    proc = subprocess.Popen(cmd)

    speed = 1.0
    aspect_fill = False
    osd_pinned = False
    hat_x = 0
    hat_y = 0
    next_hat_ms = 0.0

    def _handle_dpad(dx: int, dy: int) -> None:
        if dx < 0:
            _mpv_ipc_send(ipc_sock, ["seek", -10, "relative"])
            _mpv_ipc_send(ipc_sock, ["show-progress"])
        elif dx > 0:
            _mpv_ipc_send(ipc_sock, ["seek", 10, "relative"])
            _mpv_ipc_send(ipc_sock, ["show-progress"])
        elif dy < 0:
            _mpv_ipc_send(ipc_sock, ["seek", 60, "relative"])
            _mpv_ipc_send(ipc_sock, ["show-progress"])
        elif dy > 0:
            _mpv_ipc_send(ipc_sock, ["seek", -60, "relative"])
            _mpv_ipc_send(ipc_sock, ["show-progress"])

    try:
        while proc.poll() is None:
            if pad is None:
                time.sleep(0.15)
                pad = _find_gamepad_evdev()
                continue

            rlist, _, _ = select.select([pad.fd], [], [], 0.06)
            now_ms = time.monotonic() * 1000.0
            if rlist:
                try:
                    events = list(pad.read())
                except OSError:
                    try:
                        pad.close()
                    except Exception:
                        pass
                    pad = None
                    continue

                for ev in events:
                    if ev.type == ecodes.EV_ABS:
                        if ev.code == ABS_HAT0X:
                            hat_x = int(ev.value)
                            if hat_x != 0:
                                _handle_dpad(hat_x, 0)
                                next_hat_ms = now_ms + 320.0
                        elif ev.code == ABS_HAT0Y:
                            hat_y = int(ev.value)
                            if hat_y != 0:
                                _handle_dpad(0, hat_y)
                                next_hat_ms = now_ms + 320.0
                    elif ev.type == ecodes.EV_KEY and ev.value == 1:
                        if ev.code in (EV_BTN_B, EV_BTN_FLAG):
                            _mpv_ipc_send(ipc_sock, ["quit"])
                        elif ev.code in (EV_BTN_A, EV_BTN_START):
                            _mpv_ipc_send(ipc_sock, ["cycle", "pause"])
                            _mpv_ipc_send(ipc_sock, ["show-progress"])
                        elif ev.code == EV_BTN_SELECT:
                            osd_pinned = not osd_pinned
                            _mpv_ipc_send(ipc_sock, ["set", "osd-level", "3" if osd_pinned else "1"])
                            _mpv_ipc_send(ipc_sock, ["show-progress"])
                        elif ev.code == EV_BTN_L:
                            speed = max(0.5, round(speed - 0.25, 2))
                            _mpv_ipc_send(ipc_sock, ["set", "speed", speed])
                            _mpv_ipc_send(ipc_sock, ["show-text", f"Speed: {speed:.2f}x", 1400])
                        elif ev.code == EV_BTN_R:
                            speed = min(2.0, round(speed + 0.25, 2))
                            _mpv_ipc_send(ipc_sock, ["set", "speed", speed])
                            _mpv_ipc_send(ipc_sock, ["show-text", f"Speed: {speed:.2f}x", 1400])
                        elif ev.code == EV_BTN_X:
                            aspect_fill = not aspect_fill
                            _mpv_ipc_send(
                                ipc_sock,
                                ["set", "video-aspect-override", "4:3" if aspect_fill else "-1"],
                            )
                            _mpv_ipc_send(
                                ipc_sock,
                                ["show-text", "Aspect: 4:3 Fill" if aspect_fill else "Aspect: Original", 1400],
                            )
                        elif ev.code == EV_BTN_Y:
                            _mpv_ipc_send(ipc_sock, ["seek", 0, "absolute"])
                            _mpv_ipc_send(ipc_sock, ["show-text", "Restarted (0:00)", 1400])

            if (hat_x != 0 or hat_y != 0) and now_ms >= next_hat_ms:
                _handle_dpad(hat_x, hat_y)
                next_hat_ms = now_ms + 180.0
    finally:
        if pad is not None:
            try:
                pad.close()
            except Exception:
                pass
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                proc.kill()
        ipc_sock.unlink(missing_ok=True)

    return int(proc.returncode or 0)


# --- CLI Entry Point ---


def main(argv: list[str] | None = None) -> int:
    default_url, default_token = load_video_config()
    parser = argparse.ArgumentParser(
        description="Stream or download GPi Case 2W <=640x480 MP4s from gadget.dylanmccapes.systems/video."
    )
    parser.add_argument("target", nargs="?", help="YouTube URL or 11-character Video ID")
    parser.add_argument("--out", "-o", help="Save transcoded MP4 to file instead of launching mpv")
    parser.add_argument("--list", action="store_true", help="List ready MP4s in the server cache")
    parser.add_argument("--search", "-s", help="Search YouTube and print matching video IDs")
    parser.add_argument(
        "--server",
        "--endpoint",
        dest="server",
        default=default_url,
        help=f"Backend URL (default: {default_url})",
    )
    parser.add_argument("--token", default=default_token, help="Optional GADGET_VIDEO_TOKEN")
    args = parser.parse_args(argv)

    if args.list:
        recent = fetch_server_recent(base_url=args.server, token=args.token)
        if not recent:
            print("Server cache is currently empty.")
            return 0
        for it in recent:
            res = f"{it.width}x{it.height}" if it.width and it.height else "mp4"
            print(
                f"{it.video_id}  {format_duration(it.duration):>6}  {res:>7}  "
                f"{format_size_mb(it.size_bytes):>7}  {it.display_title}"
            )
        return 0

    if args.search:
        hits = search_youtube(args.search)
        for it in hits:
            ch = f" ({it.channel})" if it.channel else ""
            print(f"{it.video_id}  {format_duration(it.duration):>6}  {it.display_title}{ch}")
        return 0

    if not args.target:
        parser.print_help()
        return 2

    last_status = ""

    def _cli_tick(entry: VideoEntry, elapsed: float) -> None:
        nonlocal last_status
        st = f"{entry.status} ({entry.display_title})"
        if st != last_status:
            print(f"[{elapsed:5.1f}s] {entry.video_id}: {entry.status} — {entry.display_title}", flush=True)
            last_status = st

    try:
        ready = wait_until_ready(args.target, base_url=args.server, token=args.token, on_tick=_cli_tick)
    except (ValueError, RuntimeError, TimeoutError, InterruptedError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.out:
        dest = Path(args.out).expanduser()
        if dest.is_dir():
            dest = dest / f"{ready.video_id}.mp4"
        print(f"Downloading -> {dest} ...", flush=True)
        download_video_mp4(ready, dest, base_url=args.server, token=args.token)
        print(f"Saved {dest} ({format_size_mb(dest.stat().st_size)})")
        return 0

    stream_url = resolve_mp4_url(ready, base_url=args.server, token=args.token)
    print(f"Streaming {ready.display_title} -> {stream_url}", flush=True)
    return play_video_mpv(stream_url, title=ready.display_title, token=args.token)


if __name__ == "__main__":
    raise SystemExit(main())
