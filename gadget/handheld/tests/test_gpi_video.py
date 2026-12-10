from __future__ import annotations

import http.server
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest

PAD_DIR = Path(__file__).resolve().parent.parent / "pad"
if str(PAD_DIR) not in sys.path:
    sys.path.insert(0, str(PAD_DIR))

from gpi_video import (  # noqa: E402
    VideoEntry,
    build_mpv_command,
    canonical_youtube_url,
    delete_local_video,
    download_video_mp4,
    fetch_server_recent,
    format_duration,
    format_size_mb,
    list_local_videos,
    load_video_config,
    merge_library,
    parse_duration_text,
    parse_recent_html,
    parse_youtube_id,
    parse_youtube_search_html,
    resolve_mp4_url,
    wait_until_ready,
)


class TestYoutubeParserAndFormatting(unittest.TestCase):
    def test_accepts_valid_youtube_urls_and_11char_ids(self) -> None:
        cases = [
            "jNQXAC9IVRw",
            "https://www.youtube.com/watch?v=jNQXAC9IVRw",
            "https://m.youtube.com/watch?v=jNQXAC9IVRw&t=5s",
            "https://youtu.be/jNQXAC9IVRw?si=abc",
            "https://www.youtube.com/shorts/jNQXAC9IVRw",
            "https://www.youtube.com/embed/jNQXAC9IVRw",
            "youtube.com/watch?v=jNQXAC9IVRw",
        ]
        for raw in cases:
            self.assertEqual(parse_youtube_id(raw), "jNQXAC9IVRw")
            vid, url = canonical_youtube_url(raw)
            self.assertEqual(vid, "jNQXAC9IVRw")
            self.assertEqual(url, "https://www.youtube.com/watch?v=jNQXAC9IVRw")

    def test_rejects_non_youtube_channels_and_invalid_ids(self) -> None:
        bad = [
            "",
            "short",
            "https://vimeo.com/12345678901",
            "https://www.youtube.com/@jawed",
            "https://www.youtube.com/playlist?list=PL1234567890",
            "file:///etc/passwd",
        ]
        for raw in bad:
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    parse_youtube_id(raw)

    def test_duration_and_size_helpers(self) -> None:
        self.assertEqual(parse_duration_text("0:19"), 19.0)
        self.assertEqual(parse_duration_text("1:02:03"), 3723.0)
        self.assertEqual(format_duration(19.06), "0:19")
        self.assertEqual(format_duration(3723), "1:02:03")
        self.assertEqual(format_size_mb(744413), "0.7 MB")


class TestParsersAndMpvCommand(unittest.TestCase):
    def test_recent_html_fallback_and_mp4_url_resolution(self) -> None:
        sample_html = (
            '<ul class="recent"><li>'
            '<a href="/video/files/jNQXAC9IVRw.mp4">Me at the zoo</a> '
            '<span class="meta">(320x240 · 19s · 0.7 MB · <code>jNQXAC9IVRw</code>)</span>'
            "</li></ul>"
        )
        rows = parse_recent_html(sample_html)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].video_id, "jNQXAC9IVRw")
        self.assertEqual(rows[0].title, "Me at the zoo")
        self.assertEqual(rows[0].width, 320)
        self.assertEqual(rows[0].height, 240)
        self.assertEqual(
            resolve_mp4_url(rows[0], "https://gadget.dylanmccapes.systems/video", token="sec123"),
            "https://gadget.dylanmccapes.systems/video/files/jNQXAC9IVRw.mp4?token=sec123",
        )

    def test_youtube_initial_data_parser_extracts_video_renderers(self) -> None:
        payload = {
            "contents": {
                "sectionListRenderer": {
                    "contents": [
                        {
                            "videoRenderer": {
                                "videoId": "jNQXAC9IVRw",
                                "title": {"runs": [{"text": "Me at the zoo"}]},
                                "lengthText": {"simpleText": "0:19"},
                                "ownerText": {"runs": [{"text": "jawed"}]},
                            }
                        }
                    ]
                }
            }
        }
        fake_page = f"<script>var ytInitialData = {json.dumps(payload)};</script>"
        hits = parse_youtube_search_html(fake_page)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].video_id, "jNQXAC9IVRw")
        self.assertEqual(hits[0].display_title, "Me at the zoo")
        self.assertEqual(hits[0].duration, 19.0)
        self.assertEqual(hits[0].channel, "jawed")

    def test_mpv_command_uses_pi_zero_profile_and_token_header(self) -> None:
        cmd = build_mpv_command(
            "https://gadget.dylanmccapes.systems/video/files/jNQXAC9IVRw.mp4",
            Path("/tmp/test-mpv.sock"),
            title="Me at the zoo",
            token="tok_abc",
        )
        self.assertIn("--hwdec=v4l2m2m-copy", cmd)
        self.assertIn("--demuxer-max-bytes=16MiB", cmd)
        self.assertIn("--input-ipc-server=/tmp/test-mpv.sock", cmd)
        self.assertIn("--http-header-fields=X-Gadget-Token: tok_abc", cmd)

    def test_config_env_loading(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config.env"
            cfg.write_text(
                'GADGET_VIDEO_URL="https://gadget.dylanmccapes.systems/video/"\n'
                "GADGET_VIDEO_TOKEN=my_secret\n",
                encoding="utf-8",
            )
            url, tok = load_video_config((cfg,))
            self.assertEqual(url, "https://gadget.dylanmccapes.systems/video")
            self.assertEqual(tok, "my_secret")


class TestAsyncBackendAndOfflineStore(unittest.TestCase):
    def test_async_poll_download_and_offline_merge(self) -> None:
        polls = {"count": 0}
        mp4_bytes = b"\x00\x00\x00\x18ftypmp42fake_h264_aac_payload"

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: object) -> None:  # silence test logs
                return

            def do_GET(self) -> None:  # noqa: N802
                if self.path == "/video?format=json":
                    body = json.dumps({
                        "recent": [{
                            "video_id": "jNQXAC9IVRw",
                            "title": "Me at the zoo",
                            "status": "ready",
                            "duration": 19.0,
                            "width": 320,
                            "height": 240,
                            "size_bytes": len(mp4_bytes),
                            "mp4_url": "/video/files/jNQXAC9IVRw.mp4",
                        }]
                    }).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)
                elif self.path.startswith("/video?url="):
                    body = json.dumps({
                        "video_id": "jNQXAC9IVRw",
                        "title": "Me at the zoo",
                        "status": "transcoding",
                        "status_url": "/video/status/jNQXAC9IVRw",
                    }).encode()
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(body)
                elif self.path == "/video/status/jNQXAC9IVRw":
                    polls["count"] += 1
                    st = "ready" if polls["count"] >= 2 else "transcoding"
                    body = json.dumps({
                        "video_id": "jNQXAC9IVRw",
                        "title": "Me at the zoo",
                        "status": st,
                        "duration": 19.0,
                        "width": 320,
                        "height": 240,
                        "size_bytes": len(mp4_bytes),
                        "mp4_url": "/video/files/jNQXAC9IVRw.mp4" if st == "ready" else "",
                    }).encode()
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(body)
                elif self.path == "/video/files/jNQXAC9IVRw.mp4":
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(mp4_bytes)))
                    self.end_headers()
                    self.wfile.write(mp4_bytes)
                else:
                    self.send_response(404)
                    self.end_headers()

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        base = f"http://127.0.0.1:{port}/video"

        try:
            ready = wait_until_ready("jNQXAC9IVRw", base_url=base, poll_interval=0.05)
            self.assertEqual(ready.status, "ready")
            self.assertGreaterEqual(polls["count"], 2)

            with tempfile.TemporaryDirectory() as tmp:
                dl_dir = Path(tmp)
                dest = download_video_mp4(ready, dl_dir / "jNQXAC9IVRw.mp4", base_url=base)
                self.assertEqual(dest.read_bytes(), mp4_bytes)

                locals_list = list_local_videos(dl_dir)
                self.assertEqual(len(locals_list), 1)
                self.assertEqual(locals_list[0].display_title, "Me at the zoo")

                recent = fetch_server_recent(base_url=base)
                merged = merge_library(recent, locals_list)
                self.assertEqual(len(merged), 1)
                self.assertTrue(merged[0].local_path.endswith("jNQXAC9IVRw.mp4"))

                self.assertTrue(delete_local_video("jNQXAC9IVRw", dl_dir))
                self.assertEqual(list_local_videos(dl_dir), [])
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
