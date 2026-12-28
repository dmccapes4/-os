"""Touch keys write either to the visible PTY or the visible draft, never both."""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

NORMAL = ["1234567890", "qwertyuiop", "asdfghjkl;", "zxcvbnm,./", "-=[]\\'\x60"]
SHIFT = ["!@#$%^&*()", "QWERTYUIOP", "ASDFGHJKL:", "ZXCVBNM<>?", '_+{}|"~']
SPECIAL = {"Esc": "\x1b", "Tab": "\t", "←": "\x1b[D", "→": "\x1b[C",
           "↑": "\x1b[A", "↓": "\x1b[B", "⌫": "\x7f", "Space": " ", "Enter": "\r"}


class Keyboard(Gtk.Grid):
    def __init__(self, sink):
        super().__init__(column_homogeneous=True, column_spacing=4, row_spacing=4)
        self.sink = sink
        self.shift = False
        self.ctrl = False
        self.buttons = []
        for row, values in enumerate(NORMAL):
            for col, value in enumerate(values):
                btn = self.add_key(value, col, row, 1)
                self.buttons.append((btn, value, SHIFT[row][col]))
        self.shift_btn = self.add_key("⇧", 7, 4, 1)
        self.add_key("⌫", 8, 4, 2)
        self.ctrl_btn = self.add_key("Ctrl", 0, 5, 1)
        for i, key in enumerate(("Esc", "Tab", "←", "↑", "↓", "→"), 1):
            self.add_key(key, i, 5, 1)
        self.add_key("Space", 7, 5, 2)
        self.add_key("↵", 9, 5, 1)

    def add_key(self, key, col, row, width):
        btn = Gtk.Button(label=key, name="key", can_focus=False)
        btn.connect("clicked", self.press)
        self.attach(btn, col, row, width, 1)
        return btn

    def reset(self):
        self.shift = self.ctrl = False
        self.refresh()

    def refresh(self):
        for btn, low, high in self.buttons:
            btn.set_label(high if self.shift else low)
        self.shift_btn.set_name("lit" if self.shift else "key")
        self.ctrl_btn.set_name("lit" if self.ctrl else "key")

    def press(self, btn):
        key = btn.get_label()
        if key == "⇧":
            self.shift = not self.shift
        elif key == "Ctrl":
            self.ctrl = not self.ctrl
        else:
            value = SPECIAL.get("Enter" if key == "↵" else key, key)
            if self.ctrl and len(value) == 1:
                value = chr(ord(value.upper()) & 31)
            self.sink(value)
            self.shift = self.ctrl = False
        self.refresh()
