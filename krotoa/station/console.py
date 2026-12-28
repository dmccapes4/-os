#!/usr/bin/python3
"""Portrait GTK console. VTE owns all interactive sessions and password prompts."""
import json
import math
import os
import subprocess
import threading
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Gdk, GLib, Gtk, Pango, Vte

import audio
import book
import engine
from keys import Keyboard


def label(value="", style="dim", align=0):
    return Gtk.Label(label=value, name=style, xalign=align)


def button(text, action, style=""):
    btn = Gtk.Button(label=text, name=style, can_focus=False)
    btn.connect("clicked", lambda _: action())
    return btn


def row(*children, equal=True):
    bar = Gtk.Box(spacing=6, homogeneous=equal)
    for item in children:
        bar.pack_start(item, True, True, 0)
    return bar


def column():
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)


def pack(box, widget, grow=False):
    box.pack_start(widget, grow, True, 0)
    return widget


def scroll(child, height=-1):
    pane = Gtk.ScrolledWindow()
    pane.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    pane.set_size_request(-1, height)
    pane.add(child)
    return pane


def antenna(area, cr):
    """Small wireframe parabolic antenna with a truss and a fixed horizon."""
    cr.translate(area.get_allocated_width() - 157, 0)
    cr.set_source_rgb(.5, .32, .08)
    cr.set_line_width(1)
    for i in range(0, 141, 14):
        cr.move_to(i, 4)
        cr.line_to(i, 88)
    for j in range(4, 90, 14):
        cr.move_to(0, j)
        cr.line_to(140, j)
    cr.stroke()
    cr.set_source_rgb(.99, .68, .13)
    cr.set_line_width(2)
    for x in (40, 78):
        cr.move_to(59, 49)
        cr.line_to(x, 86)
        cr.line_to(59, 86)
    cr.move_to(20, 86)
    cr.line_to(105, 86)
    cr.stroke()
    cr.translate(60, 49)
    cr.scale(.87, .79)
    cr.rotate(.56)
    cr.move_to(-44, -21)
    cr.curve_to(-25, 12, 25, 12, 44, -21)
    cr.line_to(0, -50)
    cr.line_to(-44, -21)
    cr.move_to(0, -50)
    cr.line_to(0, 3)
    cr.stroke()
    cr.scale(1, .19)
    cr.arc(0, -111, 44, 0, 2*math.pi)
    cr.stroke()
    cr.scale(1, 1/.19)
    cr.arc(0, -50, 4, 0, 2*math.pi)
    cr.fill()
    for radius in (10, 16):
        cr.arc(0, -50, radius, -2.35, -.79)
        cr.stroke()


class Station(Gtk.Window):
    def __init__(self):
        super().__init__(title="Krotoa")
        provider = Gtk.CssProvider()
        provider.load_from_path(str(engine.BOOK / "station.css"))
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, 800)
        self.set_default_size(720, 1600)
        self.set_decorated(False)
        self.connect("destroy", lambda *_: Gtk.main_quit())
        self.set_border_width(14)
        self.fullscreen()
        self.page = "voice"
        self.busy = False
        self.recording = None
        self.stop = threading.Event()
        self.history = []
        self.pending = self.preview = None
        self.shell = self.app = None
        box = column()
        self.add(box)

        self.clock = label("", "clock", 1)
        self.health = label("QWEN  /  WAIT")
        self.preview_session = os.environ.get("KROTOA_PREVIEW") == "1"
        status = row(self.health, self.clock)
        if self.preview_session:
            self.leave = button("EXIT", self.leave_preview, "small")
            status.pack_start(self.leave, False, False, 0)
            status.set_homogeneous(False)
        pack(box, status)
        ident = column()
        pack(ident, label("KROTOA", "title"))
        pack(ident, label("ARCH  //  LIVE PREVIEW" if self.preview_session
                          else "ARCH  //  STATION TERMINAL"))
        dish = Gtk.DrawingArea()
        dish.set_size_request(160, 93)
        dish.connect("draw", antenna)
        self.banner = pack(box, row(ident, dish, equal=False))
        self.banner.set_name("banner")
        self.tabs = {page: button(title, lambda p=page: self.show_page(p)) for page, title in
                     (("voice", "VOICE"), ("book", "BOOK"), ("phone", "COMMS"), ("shell", "SHELL"))}
        pack(box, row(*self.tabs.values()))
        self.pages = pack(box, Gtk.Stack(), True)
        self.voice_page()
        self.menu("phone", ["call", "sms", "answer", "hangup", "calls", "inbox", "voicemail",
                            "tone", "browser", "email", "ssh", "blessh"])
        self.menu("book", list(engine.catalog()))
        self.pages.add_named(column(), "shell")
        self.pages.add_named(column(), "app")
        self.keys = pack(box, Keyboard(self.key))
        self.clear = button("CLEAR", self.reset, "small")
        self.copy = button("COPY", self.copy_text, "small")
        self.paste = button("PASTE", self.paste_text, "small")
        self.toggle = button("KEYS ↑", self.toggle_keys, "small")
        self.action = button("TASK", lambda: self.show_page("app"), "small")
        pack(box, row(self.clear, self.copy, self.paste, self.action, self.toggle))
        self.show_all()
        self.keys.hide()
        self.show_page("voice")
        self.mode("TASK")
        self.reset()
        self.tick()
        GLib.timeout_add(500, self.tick)
        self.probe()
        GLib.timeout_add_seconds(10, self.probe)

    def leave_preview(self):
        if self.busy:
            return
        if self.leave.get_label() == "CONFIRM":
            self.destroy()
            return
        self.leave.set_label("CONFIRM")
        GLib.timeout_add_seconds(5, lambda: self.leave.set_label("EXIT"))

    def voice_page(self):
        page = column()
        self.pages.add_named(page, "voice")
        self.state = label("STANDBY")
        self.count = label("", "dim", 1)
        pack(page, row(self.state, self.count))
        self.meter = pack(page, Gtk.ProgressBar())
        self.log = Gtk.TextView(editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                pixels_above_lines=3, pixels_below_lines=4)
        self.feed = self.log.get_buffer()
        self.feed.create_tag("tag", foreground="#e79a22", weight=Pango.Weight.BOLD)
        self.feed.create_tag("ok", foreground="#8ddd9d")
        self.feed.create_tag("err", foreground="#ff784c")
        self.log_pane = pack(page, scroll(self.log), True)
        self.log_pane.set_name("panel")
        self.review = pack(page, button("", self.review_task, "lit"))
        self.modes = {name: button(name, lambda n=name: self.mode(n), "small")
                      for name in ("TASK", "CHAT", "SCRIPT")}
        pack(page, row(*self.modes.values()))
        self.hint = pack(page, label())
        self.draft = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, name="prompt")
        self.draft.connect("button-release-event", lambda *_: self.keyboard(True))
        self.draft.get_buffer().connect("changed", self.changed)
        self.editor = pack(page, scroll(self.draft, 144))
        self.editor.set_name("frame")
        self.mic = button("●  RECORD", self.record)
        self.send = button("SUBMIT  →", self.submit, "lit")
        pack(page, row(self.mic, self.send))

    def menu(self, name, items):
        grid = Gtk.Grid(column_homogeneous=True, column_spacing=8, row_spacing=9)
        for i, action in enumerate(items):
            btn = button(action.upper(), lambda task=action: self.open_task(task))
            btn.set_size_request(-1, 92)
            grid.attach(btn, i % 2, i // 2, 1, 1)
        page = column()
        pack(page, label("MAKE  /  TAP A TARGET" if name == "book" else "COMMS  /  MANUAL CONTROLS"))
        pack(page, scroll(grid), True)
        self.pages.add_named(page, name)

    def tick(self):
        self.clock.set_text(book.battery().upper() + time.strftime("  %H:%M"))
        if self.recording:
            elapsed = int(time.monotonic() - self.recording)
            self.mic.set_label(f"■ STOP  {elapsed:02d}/{audio.SECONDS}s")
        return True

    def probe(self):
        def check():
            try:
                ready = engine.api("/health", timeout=1)["status"] == "ok"
            except Exception:
                ready = False
            GLib.idle_add(self.indicator, ready)
        threading.Thread(target=check, daemon=True).start()
        return True

    def indicator(self, ready):
        self.health.set_text("● LOCAL-QWEN  /  1.7B" if ready else "○ LOCAL-QWEN  /  DOWN")
        self.health.set_name("live" if ready else "warning")

    def show_page(self, name):
        if self.recording and name != "voice":
            self.stop.set()
            return
        if name == "app" and not self.app:
            return
        if name == "shell" and not self.shell:
            self.spawn("shell", ["/bin/bash", "-i"])
        self.page = name
        self.pages.set_visible_child_name(name)
        for page, tab in self.tabs.items():
            tab.set_name("lit" if name == page else "")
        self.action.set_sensitive(self.app is not None)
        self.action.set_name("lit" if name == "app" else "small")
        self.keyboard(name in ("app", "shell"))
        for btn in (self.copy, self.clear, self.paste, self.toggle):
            btn.set_sensitive(name in ("voice", "app", "shell"))
        self.clear.set_sensitive(name == "voice" and not self.busy)

    def mode(self, selection):
        self.current = selection
        for name, btn in self.modes.items():
            btn.set_name("lit" if name == selection else "small")
        self.hint.set_text({"TASK": "Request  /  review speech before submitting",
                            "CHAT": "Ramble  /  reply using this local session",
                            "SCRIPT": "Preview only  /  filename.sh: change to make"}[selection])
        self.send.set_label("PREVIEW  →" if selection == "SCRIPT" else "SUBMIT  →")
        self.changed()

    def changed(self, *_):
        self.pending = None
        self.review.hide()
        self.preview = None
        self.copy.set_label("COPY")
        self.send.set_sensitive(not self.busy and bool(self.text().strip()))

    def text(self):
        buf = self.draft.get_buffer()
        return buf.get_text(*buf.get_bounds(), False)

    def log_line(self, tag, body, style=None):
        self.feed.insert_with_tags_by_name(self.feed.get_end_iter(), tag + "\n", "tag")
        self.feed.insert_with_tags_by_name(self.feed.get_end_iter(), body + "\n\n", *([style] if style else []))
        GLib.idle_add(self.bottom)

    def bottom(self):
        self.log.scroll_to_iter(self.feed.get_end_iter(), 0, False, 0, 1)

    def reset(self):
        if self.busy:
            return
        self.history.clear()
        self.feed.set_text("")
        self.draft.get_buffer().set_text("")
        self.changed()
        self.usage({"tokens": 0, "dropped": 0})
        self.state.set_text("STANDBY")
        self.log_line("// 01   VOICE LINK", f"Whisper.cpp  ·  English  ·  {audio.SECONDS}s limit\n"
                      "Tap RECORD, speak, then STOP.\nEdit the transcript before submitting.")
        self.log_line("// 02   MAKEFILEBOOK", f"{len(engine.catalog())} tools  /  make help\n"
                      "Try “Check the disk space.”")
        self.log_line("// 03   PRIVATE INPUT", "Use SHELL and KEYS for sudo.\nKeep credentials out of voice input.")

    def usage(self, stats):
        self.count.set_text(f"CTX  {stats['tokens']:04d} / {engine.CTX}")
        self.meter.set_fraction(min(stats["tokens"] / engine.CTX, 1))
        if stats["dropped"]:
            self.log_line("// CONTEXT", f"Released {stats['dropped']} oldest chat turns.")

    def keyboard(self, on):
        self.keys.reset()
        self.keys.set_visible(on)
        self.banner.set_visible(not on)
        self.toggle.set_label("KEYS ↓" if on else "KEYS ↑")
        self.editor.set_size_request(-1, 95 if on else 144)
        target = self.terminal() or self.draft
        if self.page in ("voice", "app", "shell"):
            target.grab_focus()
        return False

    def toggle_keys(self):
        self.keyboard(not self.keys.get_visible())

    def terminal(self):
        return self.shell if self.page == "shell" else self.app if self.page == "app" else None

    def key(self, value):
        term = self.terminal()
        if term:
            term.feed_child(value.encode())
            return
        if self.page != "voice" or self.busy:
            return
        buf = self.draft.get_buffer()
        caret = buf.get_iter_at_mark(buf.get_insert())
        if value == "\x7f":
            if not buf.delete_selection(True, True):
                buf.backspace(caret, True, True)
        elif value in ("\x1b[D", "\x1b[C", "\x1b[A", "\x1b[B"):
            move = {"D": caret.backward_char, "C": caret.forward_char,
                    "A": caret.backward_line, "B": caret.forward_line}
            move[value[-1]]()
            buf.place_cursor(caret)
        elif value == "\r" or value.isprintable():
            buf.delete_selection(True, True)
            buf.insert_at_cursor("\n" if value == "\r" else value)
        self.draft.scroll_mark_onscreen(buf.get_insert())

    def copy_text(self):
        term = self.terminal()
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        if term:
            term.copy_clipboard_format(Vte.Format.TEXT)
        elif self.page == "voice":
            if self.preview:
                clipboard.set_text(self.preview, -1)
                self.copy.set_label("COPIED")
            elif self.feed.get_has_selection():
                self.feed.copy_clipboard(clipboard)
            elif self.text():
                clipboard.set_text(self.text(), -1)

    def paste_text(self):
        term = self.terminal()
        if term:
            term.paste_clipboard()
        elif self.page == "voice" and not self.busy:
            self.draft.paste_clipboard()

    def spawn(self, page, args):
        box = self.pages.get_child_by_name(page)
        for child in box.get_children():
            box.remove(child)
        term = Vte.Terminal()
        term.set_font(Pango.FontDescription("DejaVu Sans Mono 15"))
        term.set_scrollback_lines(4000)
        term.set_size(40, 12)
        bg, fg = Gdk.RGBA(), Gdk.RGBA()
        bg.parse("#0b0905")
        fg.parse("#ffbd54")
        term.set_colors(fg, bg, [])
        pack(box, term, True)
        setattr(self, page, term)
        if page == "app":
            pack(box, button("CLOSE TASK", self.close_task, "small"))
        def exited(tty, code):
            if page == "shell":
                self.shell = None
                if self.page == "shell":
                    self.show_page("voice")
            else:
                tty.finished = True
        term.finished = False
        term.connect("child-exited", exited)
        box.show_all()
        def spawned(tty, pid, error, *_):
            if error:
                tty.feed(str(error).encode())
                tty.finished = True
        term.spawn_async(Vte.PtyFlags.DEFAULT, str(engine.WORK), args, None,
                         GLib.SpawnFlags.SEARCH_PATH, None, None, -1, None, spawned, None)

    def close_task(self):
        if self.app and not self.app.finished:
            self.app.feed_child(b"\x03")
            return
        if self.app:
            self.app.destroy()
            self.app = None
        self.show_page("voice")

    def open_task(self, name):
        if self.app and not self.app.finished:
            self.show_page("app")
            return
        self.spawn("app", book.make_command(name))
        self.show_page("app")

    def review_task(self):
        task = self.pending
        if task:
            self.pending = None
            self.review.hide()
            self.open_task(task)

    def work(self, state, action, callback):
        self.busy = True
        if self.preview_session:
            self.leave.set_sensitive(False)
        self.state.set_text(state)
        self.clear.set_sensitive(False)
        self.draft.set_editable(False)
        self.send.set_sensitive(False)
        self.mic.set_sensitive(False)
        for btn in self.modes.values():
            btn.set_sensitive(False)

        def finish(result, error):
            self.busy = False
            if self.preview_session:
                self.leave.set_sensitive(True)
            self.state.set_text("STANDBY")
            self.clear.set_sensitive(self.page == "voice")
            self.mic.set_sensitive(True)
            self.draft.set_editable(True)
            self.send.set_sensitive(bool(self.text().strip()))
            for btn in self.modes.values():
                btn.set_sensitive(True)
            if error:
                self.log_line("// CHECK", str(error), "err")
            else:
                callback(result)

        def thread():
            try:
                GLib.idle_add(finish, action(), None)
            except Exception as exc:
                GLib.idle_add(finish, None, exc)
        threading.Thread(target=thread, daemon=True).start()

    def record(self):
        if self.recording:
            self.stop.set()
            self.mic.set_sensitive(False)
            return
        self.stop.clear()
        self.changed()
        for btn in (*self.tabs.values(), self.action):
            btn.set_sensitive(False)
        def tracking(start):
            self.recording = start
            self.mic.set_sensitive(bool(start))
            self.state.set_text("RECORDING" if start else "TRANSCRIBING")
            self.mic.set_name("rec" if start else "")
            self.mic.set_label("■ STOP" if start else "●  RECORD")
        def insert(text):
            buf = self.draft.get_buffer()
            buf.insert(buf.get_end_iter(), (" " if self.text() else "") + text)
            self.draft.scroll_mark_onscreen(buf.get_insert())
            self.state.set_text("REVIEW TRANSCRIPT")
        def capture():
            try:
                return audio.record(self.stop, lambda t: GLib.idle_add(tracking, t))
            finally:
                GLib.idle_add(unlock)
        def unlock():
            for btn in self.tabs.values():
                btn.set_sensitive(True)
            self.action.set_sensitive(self.app is not None)
        self.work("ARMING MIC", capture, insert)

    def submit(self):
        text = self.text().strip()
        if self.busy or not text:
            return
        self.keyboard(False)
        self.changed()
        self.log_line("// INPUT", text)
        mode = self.current
        def compute():
            if mode == "SCRIPT":
                name, _, task = text.partition(":")
                preview, stats = engine.script(name.strip(), task.strip())
                return "script", preview, stats
            if mode == "TASK":
                info = json.loads(subprocess.check_output(
                    ["make", "-s", "--no-print-directory", "-f", str(engine.BOOK / "Makefile"), "plan"],
                    input=text, text=True, stderr=subprocess.PIPE, timeout=200))
                name = info["tool"]
                if name != "chat":
                    if engine.catalog()[name][0] == "review":
                        return "review", name, info
                    output = subprocess.check_output(book.make_command(name), text=True, timeout=30)
                    return "make " + name, output.strip(), info
            reply, stats = engine.complete(text, self.history)
            return "chat", reply, stats

        def done(result):
            kind, output, stats = result
            self.draft.get_buffer().set_text("")
            self.usage(stats)
            if kind == "review":
                self.pending = output
                self.review.set_label("OPEN  /  make " + output)
                self.review.show()
                self.log_line("// REVIEW", engine.catalog()[output][1])
            elif kind == "script":
                self.preview = output
                self.copy.set_label("COPY CMD")
                self.log_line("// PREVIEW ONLY", output)
            elif kind == "chat":
                self.history = self.history[stats["dropped"] * 2:] + [
                    {"role": "user", "content": text}, {"role": "assistant", "content": output}]
                self.log_line("// QWEN", output)
            else:
                self.log_line("// " + kind, output, "ok")
        self.work("LOCAL INFERENCE", compute, done)


if __name__ == "__main__":
    engine.WORK.mkdir(exist_ok=True, parents=True, mode=0o700)
    window = Station()
    Gtk.main()
