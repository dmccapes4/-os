"""End-to-end unit tests for gadget.dylanmccapes.systems/chat and Y-bound qwen_chat.py."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.request

os.environ.setdefault("GADGET_VIDEO_CACHE_DIR", tempfile.mkdtemp(prefix="gadget_test_cache_"))

GADGET_DIR = Path(__file__).resolve().parents[2]
PAD_DIR = GADGET_DIR / "handheld" / "pad"
SCRIPTS_DIR = GADGET_DIR / "handheld" / "scripts"
VIDEO_SVC_DIR = GADGET_DIR / "video_service"

for p in (PAD_DIR, SCRIPTS_DIR, VIDEO_SVC_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import clipboard_io  # noqa: E402
import osk_popup  # noqa: E402
import qwen_chat  # noqa: E402
from script_makefile import sync_makefile  # noqa: E402
import server as gadget_server  # noqa: E402


class _MockOllamaHandler(BaseHTTPRequestHandler):
    last_payload: dict[str, object] = {}

    def log_message(self, fmt: str, *args: object) -> None:
        return

    def do_GET(self) -> None:
        if self.path == "/api/tags":
            body = json.dumps({"models": [{"name": "qwen3:8b"}]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self) -> None:
        if self.path != "/api/chat":
            self.send_response(404)
            self.end_headers()
            return
        n = int(self.headers.get("Content-Length") or "0")
        payload = json.loads(self.rfile.read(n).decode("utf-8"))
        _MockOllamaHandler.last_payload = payload
        user_last = payload["messages"][-1]["content"]
        if payload.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.end_headers()
            for part in ("Echo: ", user_last):
                pkt = json.dumps({"model": payload["model"], "message": {"role": "assistant", "content": part}, "done": False})
                self.wfile.write((pkt + "\n").encode("utf-8"))
                self.wfile.flush()
            done_pkt = json.dumps({"model": payload["model"], "message": {"role": "assistant", "content": ""}, "done": True})
            self.wfile.write((done_pkt + "\n").encode("utf-8"))
            self.wfile.flush()
        else:
            out = json.dumps(
                {
                    "model": payload["model"],
                    "message": {"role": "assistant", "content": f"Echo: {user_last}"},
                    "done": True,
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)


class TestChatEndpointAndQwenScript(unittest.TestCase):
    def setUp(self) -> None:
        self.ollama_srv = ThreadingHTTPServer(("127.0.0.1", 0), _MockOllamaHandler)
        self.ollama_thread = threading.Thread(target=self.ollama_srv.serve_forever, daemon=True)
        self.ollama_thread.start()
        ollama_port = self.ollama_srv.server_address[1]

        self._orig_ollama = gadget_server.OLLAMA_BASE_URL
        gadget_server.OLLAMA_BASE_URL = f"http://127.0.0.1:{ollama_port}"

        self.api_srv = ThreadingHTTPServer(("127.0.0.1", 0), gadget_server.GadgetVideoHandler)
        self.api_thread = threading.Thread(target=self.api_srv.serve_forever, daemon=True)
        self.api_thread.start()
        self.base_url = f"http://127.0.0.1:{self.api_srv.server_address[1]}"

    def tearDown(self) -> None:
        gadget_server.OLLAMA_BASE_URL = self._orig_ollama
        self.api_srv.shutdown()
        self.api_srv.server_close()
        self.ollama_srv.shutdown()
        self.ollama_srv.server_close()

    def test_chat_health_and_sync_and_streaming(self) -> None:
        with urllib.request.urlopen(f"{self.base_url}/chat/health", timeout=5) as r:
            health = json.loads(r.read().decode("utf-8"))
        self.assertTrue(health["ok"])
        self.assertEqual(health["default_model"], "qwen3:8b")
        self.assertTrue(health["model_ready"])

        # Quick GET completion
        with urllib.request.urlopen(f"{self.base_url}/chat?q=ping", timeout=5) as r:
            quick = json.loads(r.read().decode("utf-8"))
        self.assertTrue(quick["ok"])
        self.assertEqual(quick["reply"], "Echo: ping")
        self.assertFalse(_MockOllamaHandler.last_payload["think"])

        # Default invocation (`qwen_chat.main([])`): waits for ONE message, streams reply, and IMMEDIATELY returns 0
        single_buf = io.StringIO()
        single_inputs = iter(["list files command"])
        with (
            patch.dict(os.environ, {"GADGET_CHAT_URL": f"{self.base_url}/chat"}, clear=False),
            patch("builtins.input", side_effect=lambda _prompt="": next(single_inputs)) as mock_in,
            patch("sys.stdout", single_buf),
        ):
            rc_single = qwen_chat.main([])
        self.assertEqual(rc_single, 0)
        self.assertEqual(mock_in.call_count, 1)
        self.assertIn("\nEcho: list files command\n", single_buf.getvalue())

        # Optional --repl mode (`run_repl`): multi-turn + '/copy' + 'exit'
        with tempfile.TemporaryDirectory() as ctmp:
            cfile = Path(ctmp) / "clip.txt"
            with patch.object(clipboard_io, "CLIPBOARD_PATH", cfile):
                buf = io.StringIO()
                inputs = iter(["first turn", "second turn", "/copy", "exit"])
                with patch("builtins.input", side_effect=lambda _prompt="": next(inputs)), patch("sys.stdout", buf):
                    rc = qwen_chat.run_repl(url=f"{self.base_url}/chat", model="qwen3:8b")
                self.assertEqual(rc, 0)
                rendered = buf.getvalue()
                self.assertIn("Echo: first turn", rendered)
                self.assertIn("Echo: second turn", rendered)
                self.assertEqual(clipboard_io.read_clipboard(cfile), "Echo: second turn")

    def test_osk_paste_button_and_wheel_copy_clip(self) -> None:
        with tempfile.TemporaryDirectory() as ctmp:
            cfile = Path(ctmp) / "clip.txt"
            with patch.object(clipboard_io, "CLIPBOARD_PATH", cfile):
                clipboard_io.write_clipboard("ls -la /scripts")
                st = osk_popup.PopupState(clipboard_text=clipboard_io.read_clipboard(cfile))
                # Move to row 4, col 9 (PASTE / PST) and press A
                st.row = 4
                st.col = 9
                st.activate_primary()
                self.assertEqual(st.text, "ls -la /scripts")

                # Edit text, switch to wheel right drum, trigger COPY (index 1 when CLIP is index 0)
                st.insert(" && pwd")
                st.toggle_mode()
                st.drum = 1
                toks = st.tokens()
                self.assertEqual(toks[0][0], "CLIP")
                self.assertEqual(toks[1][0], "COPY")
                st.token_idx = 1
                st.activate_primary()
                self.assertEqual(clipboard_io.read_clipboard(cfile), "ls -la /scripts && pwd")

    def test_default_y_binding_and_shell_tokens(self) -> None:
        self.assertIn("su -", osk_popup.SHELL_QUICK_TOKENS)
        self.assertIn("sudo -i", osk_popup.SHELL_QUICK_TOKENS)
        self.assertIn("^C", osk_popup.SHELL_QUICK_TOKENS)

        # Verify PopupState(quick_tokens=SHELL_QUICK_TOKENS) + tokens() + run_popup_on_evdev entry path
        st = osk_popup.PopupState(mode="wheel", quick_tokens=osk_popup.SHELL_QUICK_TOKENS)
        tok_vals = [val for _badge, val in st.tokens()]
        self.assertIn("su -", tok_vals)
        self.assertIn("^C", tok_vals)
        if osk_popup.pygame is not None:
            os.environ["SDL_VIDEODRIVER"] = "dummy"
            scr = osk_popup.open_popup_window()
            try:
                osk_popup.render_popup(scr, st)
            finally:
                osk_popup.close_popup_window()

        with tempfile.TemporaryDirectory() as tmp:
            sdir = Path(tmp)
            (sdir / "hello_gadget.sh").write_text("#!/bin/sh\necho hi\n", encoding="utf-8")
            (sdir / "qwen_chat.py").write_text("#!/usr/bin/env python3\nprint('ok')\n", encoding="utf-8")
            _entries, bindings = sync_makefile(sdir)
            self.assertEqual(bindings["B"], "hello_gadget")
            self.assertEqual(bindings["Y"], "qwen_chat")


if __name__ == "__main__":
    unittest.main()
