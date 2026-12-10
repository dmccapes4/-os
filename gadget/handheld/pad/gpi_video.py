#!/usr/bin/env python3
"""GPi Case 2W client for https://gadget.dylanmccapes.systems/video.

Submits a YouTube URL or 11-char ID, polls /video/status/<id> so long transcodes
never hit Cloudflare timeouts, and plays (or downloads) the 640x480 H.264 MP4.

Usage on gadget (Pi Zero 2 W):
  python3 gpi_video.py "https://www.youtube.com/watch?v=jNQXAC9IVRw"
  python3 gpi_video.py "https://youtu.be/jNQXAC9IVRw" --out ~/video.mp4
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from urllib.parse import quote, urlencode
import urllib.request

DEFAULT_ENDPOINT = os.environ.get(
    "GADGET_VIDEO_ENDPOINT", "https://gadget.dylanmccapes.systems/video"
)


def api_get_json(url: str, token: str = "") -> dict[str, object]:
    headers = {"Accept": "application/json", "User-Agent": "GPiCase2W-VideoClient/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def resolve_mp4_url(yt_url: str, endpoint: str, token: str = "") -> tuple[str, dict[str, object]]:
    base = endpoint.rstrip("/")
    origin = base[: -len("/video")] if base.endswith("/video") else base
    q = urlencode({"url": yt_url, "format": "json", "async": "1"})
    job = api_get_json(f"{base}?{q}", token=token)

    vid = str(job.get("video_id") or "")
    if not vid:
        raise RuntimeError(f"Unexpected response: {job}")

    status_url = f"{origin}/video/status/{quote(vid)}"
    while job.get("status") not in ("ready", "error"):
        print(f"  [{vid}] {job.get('status')} — {job.get('title', '')}...", flush=True)
        time.sleep(2.5)
        job = api_get_json(status_url, token=token)

    if job.get("status") == "error":
        raise RuntimeError(f"Server conversion failed: {job.get('error')}")

    mp4_rel = str(job.get("mp4_url") or f"/video/files/{vid}.mp4")
    full_mp4 = mp4_rel if mp4_rel.startswith("http") else f"{origin}{mp4_rel}"
    if token:
        sep = "&" if "?" in full_mp4 else "?"
        full_mp4 = f"{full_mp4}{sep}token={quote(token)}"
    return full_mp4, job


def main() -> int:
    ap = argparse.ArgumentParser(description="Play or fetch YouTube MP4 via gadget.dylanmccapes.systems/video")
    ap.add_argument("url", help="YouTube URL or 11-character video ID")
    ap.add_argument("--endpoint", default=DEFAULT_ENDPOINT, help="Server /video endpoint")
    ap.add_argument("--token", default=os.environ.get("GADGET_VIDEO_TOKEN", ""), help="Optional bearer token")
    ap.add_argument("--out", help="Download MP4 to path instead of streaming")
    args = ap.parse_args()

    mp4_url, info = resolve_mp4_url(args.url, args.endpoint, token=args.token)
    sz_mb = float(info.get("size_bytes") or 0) / (1024 * 1024)
    print(
        f"Ready: {info.get('title')} ({info.get('width')}x{info.get('height')}, {sz_mb:.1f} MB)\n  -> {mp4_url}",
        flush=True,
    )

    if args.out:
        out_path = Path(args.out).expanduser()
        req = urllib.request.Request(mp4_url, headers={"User-Agent": "GPiCase2W-VideoClient/1.0"})
        with urllib.request.urlopen(req, timeout=300) as resp, out_path.open("wb") as fh:
            shutil.copyfileobj(resp, fh)
        print(f"Saved to {out_path}")
        return 0

    for player, cmd in (
        ("mpv", ["mpv", "--fs", "--hwdec=auto", "--cache=yes", mp4_url]),
        ("ffplay", ["ffplay", "-fs", "-autoexit", "-loglevel", "warning", mp4_url]),
        ("vlc", ["cvlc", "--fullscreen", "--play-and-exit", mp4_url]),
    ):
        if shutil.which(player):
            return subprocess.call(cmd)

    print(f"No player (mpv/ffplay/vlc) found; download with: curl -fL '{mp4_url}' -o video.mp4")
    return 0


if __name__ == "__main__":
    sys.exit(main())
