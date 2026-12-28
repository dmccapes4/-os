import contextlib
import io
import json
import os
from pathlib import Path
import string
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave

import audio
import book
import engine
import keys
import phone
from arch.board import add_board


class StationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.enterContext(patch.object(engine, "WORK", self.work))
        self.enterContext(patch.object(book, "WORK", self.work))

    def test_catalog(self):
        tools = engine.catalog()
        self.assertTrue({"call", "sms", "email", "browser", "voicemail", "blessh", "read_file"} <= tools.keys())
        self.assertTrue(all(tools[t][0] == "review" for t in
                            ("call", "sms", "voicemail", "ssh", "curl", "wget", "email", "browser")))
        for target in tools:
            out = subprocess.check_output(["make", "-n", *book.make_command(target)[1:]], text=True)
            self.assertIn("tool " + target, out)

    def test_makefile_symlink_and_parallel_setup(self):
        (self.work / "Makefile").symlink_to(engine.BOOK / "Makefile")
        out = subprocess.check_output(["make", "-s", "-j4", "status", "storage"], cwd=self.work,
                                      env={**os.environ, "KROTOA_WORK": str(self.work / "work")}, text=True)
        self.assertIn("GiB", out)
        self.assertIn("Uptime", out)

    def test_only_static_target_names(self):
        for task in ("script", "serve", "--eval=bad", "status;ls", "image", "$(shell touch pwn)"):
            with self.assertRaises(ValueError):
                book.make_command(task)
            with patch.object(engine, "complete", return_value=({"tool": task}, {})):
                with self.assertRaises(ValueError):
                    engine.plan("untrusted words")

    def test_chat_rolls_off_whole_pairs(self):
        calls = []
        def fake_api(path, data):
            if path == "/apply-template":
                calls.append(len(data["messages"]))
                return {"prompt": "template"}
            if path == "/tokenize":
                return {"tokens": [0] * (4000 if len(calls) == 1 else 100)}
            return {"choices": [{"message": {"content": "reply"}, "finish_reason": "stop"}],
                    "usage": {"total_tokens": 104}}
        with patch.object(engine, "api", side_effect=fake_api):
            out, stats = engine.complete("hello", [{"role": "user"}, {"role": "assistant"}])
        self.assertEqual((out, calls, stats), ("reply", [4, 2], {"dropped": 1, "tokens": 104}))

    def test_no_silent_truncation(self):
        with patch.object(engine, "api", side_effect=[{"prompt": "x"}, {"tokens": [1] * engine.CTX}]):
            with self.assertRaisesRegex(ValueError, "Split"):
                engine.complete("text")
        with patch.object(engine, "api", side_effect=[
                {"prompt": "x"}, {"tokens": []},
                {"choices": [{"message": {"content": "partial"}, "finish_reason": "length"}]}]):
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                engine.complete("text")

    def test_script_preview_is_inert(self):
        body = "#!/bin/sh\necho $HOME\nEOF\nEOF_\n"
        with patch.object(engine, "complete", return_value=({"source": body}, {})):
            preview, _ = engine.script("a.sh", "write source")
        self.assertIn("<<'EOF__'", preview)
        self.assertIn("set -C", preview)
        self.assertFalse((self.work / "a.sh").exists())
        subprocess.run(["bash", "-n"], input=preview, text=True, check=True)

    def test_literal_sed(self):
        path = self.work / "example.sh"
        path.write_text("echo old\n")
        answer = {"line": "1", "replacement": "echo 'a&b|c\\d'"}
        with patch.object(engine, "complete", return_value=(answer, {})):
            preview, _ = engine.script("example.sh", "replace line")
        self.assertIn("sed -i.bak", preview)
        self.assertIn("sha256sum -c", preview)
        self.assertEqual(path.read_text(), "echo old\n")
        self.assertFalse((self.work / "example.sh.bak").exists())
        subprocess.run(["bash", "-n"], input=preview, text=True, check=True)

    def test_reject_invalid_edits(self):
        (self.work / "a").write_text("original line\n")
        for line, new in (("1", "bad\nextra"), ("0", "oops"), ("1", "original line")):
            with patch.object(engine, "complete", return_value=({"line": line, "replacement": new}, {})):
                with self.assertRaises(ValueError):
                    engine.script("a", "change")

    def test_workspace(self):
        (self.work / "link").symlink_to("/etc/passwd")
        for name in ("link", ".env", "/etc/passwd", "../escape", "a/b", "$(whoami)", "-bad"):
            with self.assertRaises(ValueError):
                engine.local_file(name, allow_new=True)

    def test_no_terminal_control(self):
        self.assertNotIn("\x1b", engine.clean("a\x1b[2J"))
        self.assertEqual(engine.clean("ab\u202ecd"), "abcd")

    def test_https(self):
        for item in ("http://site", "https://foo:bar@host", "file:///tmp", "-K", "https://localhost:1234"):
            with self.assertRaises(ValueError):
                book.https(item)
        self.assertEqual(book.https("https://example.org"), "https://example.org")

    def test_keyboard(self):
        layout = set("".join(keys.NORMAL + keys.SHIFT) + keys.SPECIAL["Space"])
        self.assertEqual(layout, set(string.ascii_letters + string.digits + string.punctuation + " "))

    def test_whisper_rejects_silence(self):
        path = self.work / "silence.wav"
        with wave.open(str(path), "wb") as output:
            output.setparams((1, 2, 16000, 0, "NONE", ""))
            output.writeframes(bytes(32000))
        with patch.object(audio, "check"), patch.object(audio.subprocess, "run") as run:
            with self.assertRaisesRegex(ValueError, "signal"):
                audio.transcribe(path)
            run.assert_not_called()

    def test_wrong_phone(self):
        (self.work / "etc/krotoa").mkdir(parents=True)
        (self.work / "etc/krotoa/modules.json").write_text(json.dumps({"serial": "another-phone"}))
        with self.assertRaisesRegex(ValueError, "serial"):
            add_board(self.work, None, None)

    def test_bad_recipient(self):
        for value in ("", "--start", "111,text=inject", "55512*34", "+1\n2"):
            with self.assertRaises(ValueError):
                phone.number(value)

    def test_cancel_sms_or_call(self):
        for action in ("sms", "call", "voicemail"):
            with patch.object(phone, "mm", return_value=phone.BASE + "Modem/1") as mm, \
                 patch("builtins.input", side_effect=["5550100", "no", "no"]), \
                 patch("pathlib.Path.home", return_value=self.work):
                with self.assertRaisesRegex(ValueError, "Cancelled"):
                    phone.run(action)
                mm.assert_called_once_with("-L")

    def test_sms_body_not_in_argv(self):
        seen = []
        def modem(*args):
            seen.append(args)
            if args[0] == "-L":
                return phone.BASE + "Modem/2"
            if args[0] == "-m":
                path = Path(args[-1].split("=")[1])
                self.assertEqual(path.read_text(), "hello, world")
                self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
                return phone.BASE + "SMS/4"
            return "sent"
        with patch.object(phone, "mm", side_effect=modem), contextlib.redirect_stdout(io.StringIO()), \
             patch("builtins.input", side_effect=["+1 (202) 555-0100", "hello, world", "yes"]):
            phone.run("sms")
        self.assertNotIn("hello, world", str(seen))
        self.assertEqual(seen[-1], ("-s", phone.BASE + "SMS/4", "--send"))

    def test_voice_call(self):
        for action in ("call", "voicemail"):
            with patch.object(phone, "mm", side_effect=[phone.BASE+"Modem/1", phone.BASE+"Call/3", "ok"]) as mm, \
                 patch("pathlib.Path.home", return_value=self.work), contextlib.redirect_stdout(io.StringIO()), \
                 patch("builtins.input", side_effect=["5550100", "yes"]):
                phone.run(action)
                mm.assert_called_with("-o", phone.BASE + "Call/3", "--start")

    def test_numbers_never_imply_consent(self):
        with patch.object(engine, "plan", return_value={"tool": "sms", "tokens": 1, "dropped": 0}), \
             patch("builtins.input", return_value=""), patch("subprocess.run") as run, \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(ValueError, "Cancelled"):
                book.execute("send +12025550100 an SMS")
            run.assert_not_called()
