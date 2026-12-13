"""NetworkManager Wi-Fi profiles for the GPi system screen.

Commands are argument lists. A password is one argument, never a shell string,
and callers should not print the returned commands.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import os
import subprocess


SSID_MAX = 32
PSK_MIN = 8
PSK_MAX = 63

# Boot and disconnect order. Higher autoconnect-priority wins when several
# of these are visible. Numbers are reassigned from the list order.
# Home is Breakdown (Twinkle removed). Hotspots stay below home.
CANONICAL = ("Breakdown", "Dylan McCapes's iPhone", "Krotoa")

GRID: tuple[tuple[str, ...], ...] = (
    ("1", "2", "3", "4", "5", "6", "7", "8", "9", "0"),
    ("q", "w", "e", "r", "t", "y", "u", "i", "o", "p"),
    ("a", "s", "d", "f", "g", "h", "j", "k", "l", "'"),
    ("z", "x", "c", "v", "b", "n", "m", "-", ".", "?"),
    ("SPACE", "BKSP", "SHIFT"),
)


class WifiInputError(ValueError):
    pass


@dataclass(frozen=True)
class SavedWifi:
    name: str
    ssid: str
    autoconnect: bool
    priority: int


def validate_wifi(ssid: str, psk: str) -> tuple[str, str]:
    ssid_clean = ssid.strip()
    if not ssid_clean:
        raise WifiInputError("SSID is empty")
    if len(ssid_clean) > SSID_MAX:
        raise WifiInputError(f"SSID is longer than {SSID_MAX} characters")
    if len(psk) < PSK_MIN:
        raise WifiInputError(f"Password must be at least {PSK_MIN} characters")
    if len(psk) > PSK_MAX:
        raise WifiInputError(f"Password is longer than {PSK_MAX} characters")
    return ssid_clean, psk


def priorities_from_top(count: int) -> list[int]:
    return [100 - 10 * index for index in range(count)]


def insert_saved(existing: list[str], ssid: str) -> list[str]:
    """Place a saved SSID. Breakdown, the iPhone, then Krotoa stay in that order."""
    names = [item for item in existing if item != ssid]
    if ssid in CANONICAL:
        head = [item for item in CANONICAL if item == ssid or item in names]
        tail = [item for item in names if item not in CANONICAL]
        return head + tail
    return names + [ssid]


def split_terse(line: str) -> list[str]:
    """Split one `nmcli -t` line. Colons inside fields are escaped as \\:."""
    parts: list[str] = []
    buf: list[str] = []
    i = 0
    while i < len(line):
        if line[i] == "\\" and i + 1 < len(line):
            buf.append(line[i + 1])
            i += 2
            continue
        if line[i] == ":":
            parts.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(line[i])
        i += 1
    parts.append("".join(buf))
    return parts


def parse_connection_rows(text: str) -> list[tuple[str, str, bool, int]]:
    """Parse `NAME,TYPE,AUTOCONNECT,AUTOCONNECT-PRIORITY` terse rows."""
    rows: list[tuple[str, str, bool, int]] = []
    for line in text.splitlines():
        if not line:
            continue
        parts = split_terse(line)
        if len(parts) < 4 or not parts[0]:
            continue
        try:
            priority = int(parts[3])
        except ValueError:
            priority = 0
        rows.append((parts[0], parts[1], parts[2] == "yes", priority))
    return rows


def boot_list(items: list[SavedWifi]) -> list[SavedWifi]:
    saved = [item for item in items if item.autoconnect and item.ssid]
    return sorted(saved, key=lambda item: (-item.priority, item.ssid))


def best_visible(items: list[SavedWifi], seen: set[str]) -> SavedWifi | None:
    for item in boot_list(items):
        if item.ssid in seen:
            return item
    return None


def parse_scan(text: str) -> list[str]:
    found: list[str] = []
    for line in text.splitlines():
        parts = split_terse(line)
        ssid = parts[0].strip() if parts else ""
        if ssid and ssid not in found:
            found.append(ssid)
    return found


def move_items(items: list[SavedWifi], index: int, delta: int) -> tuple[list[SavedWifi], int]:
    if not items or delta == 0:
        return items, index
    target = index + delta
    if target < 0 or target >= len(items):
        return items, index
    ordered = list(items)
    ordered[index], ordered[target] = ordered[target], ordered[index]
    prios = priorities_from_top(len(ordered))
    return [replace(item, priority=prio) for item, prio in zip(ordered, prios)], target


def once_name(ssid: str) -> str:
    return f"once:{ssid}"


def nmcli_save_commands(
    ssid: str,
    psk: str,
    *,
    existing_name: str | None = None,
    connection_name: str | None = None,
    ifname: str = "wlan0",
    priority: int = 0,
    autoconnect: bool = True,
    activate: bool = False,
) -> list[list[str]]:
    """Save a WPA profile. `activate` adds the command that brings it up."""
    ssid_clean, psk_clean = validate_wifi(ssid, psk)
    name = existing_name or connection_name or ssid_clean
    common = [
        "802-11-wireless.ssid",
        ssid_clean,
        "802-11-wireless.band",
        "bg",
        "wifi-sec.key-mgmt",
        "wpa-psk",
        "wifi-sec.psk",
        psk_clean,
        "connection.autoconnect",
        "yes" if autoconnect else "no",
        "connection.autoconnect-priority",
        str(priority),
    ]
    if existing_name:
        save = ["nmcli", "connection", "modify", name, *common]
    else:
        save = [
            "nmcli",
            "connection",
            "add",
            "type",
            "wifi",
            "ifname",
            ifname,
            "con-name",
            name,
            *common,
        ]
    commands = [save]
    if activate:
        commands.append(["nmcli", "connection", "up", name, "ifname", ifname])
    return commands


def nmcli_priority_command(name: str, priority: int) -> list[str]:
    return [
        "nmcli",
        "connection",
        "modify",
        name,
        "connection.autoconnect",
        "yes",
        "connection.autoconnect-priority",
        str(priority),
    ]


def nmcli_password_command(name: str, psk: str) -> list[str]:
    if len(psk) < PSK_MIN or len(psk) > PSK_MAX:
        raise WifiInputError(f"Password must be {PSK_MIN} to {PSK_MAX} characters")
    return [
        "nmcli",
        "connection",
        "modify",
        name,
        "wifi-sec.key-mgmt",
        "wpa-psk",
        "wifi-sec.psk",
        psk,
    ]


def nmcli_delete_command(name: str) -> list[str]:
    return ["nmcli", "connection", "delete", name]


def nmcli_scan_command() -> list[str]:
    return ["nmcli", "-t", "-f", "SSID", "dev", "wifi", "list", "--rescan", "yes"]


def nmcli_active_command() -> list[str]:
    return ["nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi", "list", "--rescan", "no"]


def plan_add(items: list[SavedWifi], ssid: str, psk: str) -> list[list[str]]:
    """Save an autoconnect profile and renumber the boot list. Does not connect."""
    ssid_clean, psk_clean = validate_wifi(ssid, psk)
    saved = boot_list(items)
    existing = next((item for item in saved if item.ssid == ssid_clean), None)
    name = existing.name if existing else ssid_clean
    ordered = insert_saved([item.ssid for item in saved], ssid_clean)
    by_ssid = {item.ssid: item for item in saved}
    prios = priorities_from_top(len(ordered))
    priority = prios[ordered.index(ssid_clean)]
    commands = nmcli_save_commands(
        ssid_clean,
        psk_clean,
        existing_name=existing.name if existing else None,
        priority=priority,
        autoconnect=True,
        activate=False,
    )
    for other_ssid, prio in zip(ordered, prios):
        if other_ssid == ssid_clean:
            continue
        other = by_ssid.get(other_ssid)
        if other is not None and other.priority != prio:
            commands.append(nmcli_priority_command(other.name, prio))
    return commands


def plan_once(ssid: str, psk: str, *, existing_name: str | None = None) -> list[list[str]]:
    """Connect now, and keep the profile out of the boot list."""
    ssid_clean, _psk = validate_wifi(ssid, psk)
    return nmcli_save_commands(
        ssid_clean,
        psk,
        existing_name=existing_name,
        connection_name=once_name(ssid_clean),
        priority=0,
        autoconnect=False,
        activate=True,
    )


def plan_reorder(
    items: list[SavedWifi], index: int, delta: int
) -> tuple[list[SavedWifi], int, list[list[str]]]:
    ordered, new_index = move_items(items, index, delta)
    if ordered == items:
        return items, index, []
    previous = {item.name: item.priority for item in items}
    commands = [
        nmcli_priority_command(item.name, item.priority)
        for item in ordered
        if previous.get(item.name) != item.priority
    ]
    return ordered, new_index, commands


def plan_delete(items: list[SavedWifi], index: int) -> list[list[str]]:
    if not items:
        return []
    target = items[index]
    remaining = [item for item in items if item.name != target.name]
    prios = priorities_from_top(len(remaining))
    commands = [nmcli_delete_command(target.name)]
    for item, prio in zip(remaining, prios):
        if item.priority != prio:
            commands.append(nmcli_priority_command(item.name, prio))
    return commands


def privilege_wrap(argv: list[str]) -> list[str]:
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return argv
    return ["sudo", "-n", *argv]


def scrub(text: str, secret: str) -> str:
    if secret and secret in text:
        return text.replace(secret, "••••")
    return text


def run_nmcli(argv: list[str], *, root: bool = False, timeout: float = 20) -> subprocess.CompletedProcess[str]:
    command = privilege_wrap(argv) if root else argv
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
        timeout=timeout,
    )


def _fail(result: subprocess.CompletedProcess[str], secret: str = "") -> None:
    if result.returncode == 0:
        return
    err = scrub((result.stderr or result.stdout or "").strip(), secret)
    detail = err.splitlines()[-1] if err else f"nmcli exited {result.returncode}"
    raise WifiInputError(detail[:90])


def list_saved() -> list[SavedWifi]:
    listed = run_nmcli(
        ["nmcli", "-t", "-f", "NAME,TYPE,AUTOCONNECT,AUTOCONNECT-PRIORITY", "connection", "show"],
        timeout=8,
    )
    _fail(listed)
    items: list[SavedWifi] = []
    for name, kind, autoconnect, priority in parse_connection_rows(listed.stdout):
        if kind != "802-11-wireless":
            continue
        ssid_result = run_nmcli(["nmcli", "-g", "802-11-wireless.ssid", "connection", "show", name], timeout=8)
        _fail(ssid_result)
        items.append(SavedWifi(name, ssid_result.stdout.strip(), autoconnect, priority))
    return items


def active_ssid() -> str:
    """Current SSID without asking NetworkManager to scan."""
    try:
        result = run_nmcli(nmcli_active_command(), timeout=4)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    for line in result.stdout.splitlines():
        parts = split_terse(line)
        if len(parts) >= 2 and parts[0] == "yes":
            return parts[1]
    return ""


def scan_ssids() -> list[str]:
    result = run_nmcli(nmcli_scan_command(), timeout=25)
    _fail(result)
    return parse_scan(result.stdout)


def apply_commands(commands: list[list[str]], secret: str = "") -> None:
    for argv in commands:
        result = run_nmcli(argv, root=True, timeout=30)
        _fail(result, secret)


@dataclass
class WifiKeyboard:
    """D-pad keyboard for one SSID field and one password field."""

    ssid: str = ""
    password: str = ""
    field: int = 0
    row: int = 1
    col: int = 0
    shifted: bool = False
    reveal: bool = False
    ssid_locked: bool = False

    def active_text(self) -> str:
        return self.ssid if self.field == 0 else self.password

    def _set_active(self, value: str) -> None:
        limit = SSID_MAX if self.field == 0 else PSK_MAX
        value = value[:limit]
        if self.field == 0:
            self.ssid = value
        else:
            self.password = value

    def move(self, dx: int, dy: int) -> None:
        if dy:
            self.row = (self.row + dy) % len(GRID)
            self.col = min(self.col, len(GRID[self.row]) - 1)
        if dx:
            width = len(GRID[self.row])
            self.col = (self.col + dx) % width

    def backspace(self) -> None:
        self._set_active(self.active_text()[:-1])

    def switch_field(self, delta: int) -> None:
        if self.ssid_locked:
            self.field = 1
            return
        self.field = (self.field + delta) % 2

    def current_label(self) -> str:
        key = GRID[self.row][self.col]
        if len(key) == 1 and key.isalpha() and self.shifted:
            return key.upper()
        return key

    def activate(self) -> None:
        key = self.current_label()
        if key == "SHIFT":
            self.shifted = not self.shifted
            return
        if key == "BKSP":
            self._set_active(self.active_text()[:-1])
            return
        if key == "SPACE":
            self._set_active(self.active_text() + " ")
            return
        self._set_active(self.active_text() + key)
        if self.shifted and key.isalpha():
            self.shifted = False

    def display_password(self) -> str:
        if self.reveal:
            return self.password
        return "•" * len(self.password)
