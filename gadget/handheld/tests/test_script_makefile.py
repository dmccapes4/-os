"""Unit and make-execution tests for `/scripts` + `/scripts/Makefile` button bindings."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

PAD_DIR = Path(__file__).resolve().parents[1] / "pad"
if str(PAD_DIR) not in sys.path:
    sys.path.insert(0, str(PAD_DIR))

from script_deck import DeckState  # noqa: E402
from script_makefile import (  # noqa: E402
    bound_make_command,
    set_button_binding,
    sync_makefile,
)


class TestScriptMakefile(unittest.TestCase):
    def test_chmod_x_and_default_b_hello_gadget_binding(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sdir = Path(tmp)
            hello = sdir / "hello_gadget.sh"
            hello.write_text("#!/usr/bin/env bash\necho HELLO_FROM_B\n", encoding="utf-8")
            os.chmod(hello, 0o644)

            extra = sdir / "net_ping.sh"
            extra.write_text("#!/usr/bin/env bash\necho PING_OK\n", encoding="utf-8")
            os.chmod(extra, 0o600)

            entries, bindings = sync_makefile(sdir)
            self.assertEqual(entries, [("hello_gadget", "hello_gadget.sh"), ("net_ping", "net_ping.sh")])
            self.assertEqual(bindings["B"], "hello_gadget")
            self.assertEqual(bindings["A"], "")

            # Both scripts must be chmod +x
            self.assertTrue(hello.stat().st_mode & stat.S_IXUSR)
            self.assertTrue(extra.stat().st_mode & stat.S_IXUSR)

            cmd = bound_make_command("B", sdir)
            self.assertIsNotNone(cmd)
            self.assertIsNone(bound_make_command("A", sdir))

            if shutil.which("make"):
                proc = subprocess.run(["make", "-s", "-C", str(sdir), "btn-B"], capture_output=True, text=True, check=True)
                self.assertEqual(proc.stdout.strip(), "HELLO_FROM_B")

                # Rebind X -> net_ping and execute make -s -C <sdir> btn-X
                set_button_binding("X", "net_ping", sdir)
                proc_x = subprocess.run(["make", "-s", "-C", str(sdir), "btn-X"], capture_output=True, text=True, check=True)
                self.assertEqual(proc_x.stdout.strip(), "PING_OK")

    def test_deck_state_navigation_and_rebinding(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sdir = Path(tmp)
            (sdir / "hello_gadget.sh").write_text("#!/bin/sh\necho hi\n", encoding="utf-8")
            (sdir / "check_wifi.sh").write_text("#!/bin/sh\necho wifi\n", encoding="utf-8")

            st = DeckState(scripts_dir=sdir)
            st.refresh()
            self.assertEqual(st.current_slot(), "B")
            self.assertEqual(st.bindings["B"], "hello_gadget")

            # Move up to slot A, enter target pane, select check_wifi, apply
            st.move_dpad(0, -1)
            self.assertEqual(st.current_slot(), "A")
            st.focus_targets_for_current_slot()
            self.assertEqual(st.pane, 1)
            st.move_dpad(0, 1)  # index 1 -> check_wifi
            st.apply_selected_target()
            self.assertEqual(st.pane, 0)
            self.assertEqual(st.bindings["A"], "check_wifi")

            # Clear slot B
            st.move_dpad(0, 1)
            self.assertEqual(st.current_slot(), "B")
            st.clear_current_slot()
            self.assertEqual(st.bindings["B"], "")


if __name__ == "__main__":
    unittest.main()
