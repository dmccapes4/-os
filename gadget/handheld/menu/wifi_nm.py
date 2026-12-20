"""Unfiltered NetworkManager discovery and saved-profile inventory.

The standard nmtui application handles editing, credentials and activation.
"""

from __future__ import annotations

from dataclasses import dataclass

import subprocess

class WifiInputError(ValueError):
    pass

@dataclass(frozen=True)
class SavedWifi:
    name: str
    ssid: str
    autoconnect: bool
    priority: int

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

def parse_scan(text: str) -> list[str]:
    found: list[str] = []
    for line in text.splitlines():
        parts = split_terse(line)
        ssid = parts[0].strip() if parts else ""
        if ssid and ssid not in found:
            found.append(ssid)
    return found

def nmcli_scan_command() -> list[str]:
    return ["nmcli", "-t", "-f", "SSID", "dev", "wifi", "list", "--rescan", "yes"]

def nmcli_active_command() -> list[str]:
    return ["nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi", "list", "--rescan", "no"]

def privilege_wrap(argv: list[str]) -> list[str]:
    # NetworkManager authorizes the logged-in operator through polkit.
    return argv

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
