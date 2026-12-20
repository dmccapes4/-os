"""BLE peripheral pairing, mobile networking, and raw system report helpers."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import platform
import re
import socket
import subprocess

from wifi_nm import list_saved, privilege_wrap, split_terse


_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|\x01|\x02")
_DEV_RE = re.compile(r"^Device\s+([0-9A-Fa-f:]{17})\s*(.*)$")


@dataclass(frozen=True)
class BleDevice:
    mac: str
    name: str
    paired: bool = False
    connected: bool = False
    trusted: bool = False

    def status_tag(self) -> str:
        if self.connected:
            return "connected"
        if self.paired:
            return "paired"
        if self.trusted:
            return "trusted"
        return "nearby"


@dataclass(frozen=True)
class MobileLink:
    kind: str       # "hotspot", "usb", "bt-pan"
    label: str
    target: str     # NM connection name, interface name, or BT MAC
    state: str      # "active", "ready", "saved", "unplugged"
    detail: str


def strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text)


def _run(argv: list[str], *, root: bool = False, timeout: float = 8.0) -> subprocess.CompletedProcess[str]:
    cmd = privilege_wrap(argv) if root else argv
    try:
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
            timeout=timeout,
        )
    except FileNotFoundError:
        return subprocess.CompletedProcess(cmd, 127, "", f"{argv[0]} not found")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, "", f"{argv[0]} timed out")


def _btctl(*args: str, timeout: float = 8.0, root: bool = False) -> subprocess.CompletedProcess[str]:
    return _run(["bluetoothctl", *args], root=root, timeout=timeout)


def parse_bt_device_lines(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for raw in strip_ansi(text).splitlines():
        line = raw.strip()
        match = _DEV_RE.match(line)
        if not match:
            continue
        mac = match.group(1).upper()
        name = match.group(2).strip() or mac
        found[mac] = name
    return found


def merge_ble_Inventory(
    all_text: str,
    paired_text: str,
    connected_text: str,
    trusted_text: str,
) -> list[BleDevice]:
    all_devs = parse_bt_device_lines(all_text)
    paired = set(parse_bt_device_lines(paired_text))
    connected = set(parse_bt_device_lines(connected_text))
    trusted = set(parse_bt_device_lines(trusted_text))
    all_macs = dict(all_devs)
    for extra_text in (paired_text, connected_text, trusted_text):
        for mac, name in parse_bt_device_lines(extra_text).items():
            all_macs.setdefault(mac, name)

    items = [
        BleDevice(
            mac=mac,
            name=name,
            paired=mac in paired,
            connected=mac in connected,
            trusted=mac in trusted,
        )
        for mac, name in all_macs.items()
    ]
    return sorted(
        items,
        key=lambda d: (
            0 if d.connected else (1 if d.paired else 2),
            0 if d.name != d.mac.replace(":", "-") else 1,
            d.name.lower(),
        ),
    )


def bt_controller_summary() -> tuple[bool, str, str]:
    """Return (powered, controller_mac, short_summary)."""
    res = _btctl("show", timeout=4.0)
    out = strip_ansi(res.stdout + "\n" + res.stderr)
    mac = ""
    powered = False
    discoverable = False
    for line in out.splitlines():
        s = line.strip()
        if s.startswith("Controller "):
            parts = s.split()
            if len(parts) >= 2:
                mac = parts[1]
        elif s.startswith("Powered:"):
            powered = "yes" in s.lower()
        elif s.startswith("Discoverable:"):
            discoverable = "yes" in s.lower()
    if not mac:
        return False, "", "No Bluetooth controller found"
    state = "Powered" if powered else "Off"
    if discoverable:
        state += " · Discoverable"
    return powered, mac, f"hci0 {mac} ({state})"


def ensure_bt_powered() -> None:
    powered, mac, _ = bt_controller_summary()
    if mac and not powered:
        _btctl("power", "on", timeout=5.0, root=True)


def list_ble_devices() -> list[BleDevice]:
    all_r = _btctl("devices", timeout=4.0)
    paired_r = _btctl("devices", "Paired", timeout=4.0)
    conn_r = _btctl("devices", "Connected", timeout=4.0)
    trust_r = _btctl("devices", "Trusted", timeout=4.0)
    return merge_ble_Inventory(all_r.stdout, paired_r.stdout, conn_r.stdout, trust_r.stdout)


def scan_ble_devices(seconds: int = 10) -> tuple[list[BleDevice], str]:
    try:
        ensure_bt_powered()
        res = _btctl("--timeout", str(seconds), "scan", "on", timeout=seconds + 5.0)
        output = strip_ansi(res.stdout + "\n" + res.stderr)
        devices = list_ble_devices()
        if 'Discovery started' not in output and 'Discovering: yes' not in output:
            return devices, 'Bluetooth scan failed: ' + output.strip()[-100:]
        # Include unsaved devices; saved/trusted status is only a label.
        return devices, f"Scan complete: {len(devices)} peripherals; A connects, L/R saved list."
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        return [], 'Bluetooth scan failed: ' + str(exc)[:100]


def pair_and_connect_ble(dev: BleDevice) -> str:
    ensure_bt_powered()
    mac = dev.mac
    address_file = Path('/etc/adelaine-ble-address')
    if address_file.exists() and mac.upper() == address_file.read_text().strip().upper():
        # Adelaine is a GATT service, not a keyboard or Bluetooth audio device.
        result = _run(['/usr/bin/python3', '/scripts/adelaine_ble_cmd.py', 'status'], timeout=60)
        lines = (result.stdout + '\n' + result.stderr).strip().splitlines()
        if result.returncode == 0 and any(line.startswith('ok status ') for line in lines):
            return 'Adelaine BLE control verified (connection closes after command).'
        return 'Adelaine BLE failed: ' + (lines[-1] if lines else 'no acknowledgment')[:70]
    _btctl("trust", mac, timeout=6.0, root=True)
    if not dev.paired:
        pair_res = _btctl("--timeout", "12", "pair", mac, timeout=15.0, root=True)
        combined = strip_ansi(pair_res.stdout + "\n" + pair_res.stderr)
        if pair_res.returncode != 0 and "AlreadyExists" not in combined and "Pairing successful" not in combined:
            tail = [ln.strip() for ln in combined.splitlines() if ln.strip()]
            return (tail[-1] if tail else f"Pair failed for {dev.name}")[:74]
    conn_res = _btctl("--timeout", "10", "connect", mac, timeout=13.0, root=True)
    combined = strip_ansi(conn_res.stdout + "\n" + conn_res.stderr)
    info = _btctl("info", mac, timeout=5.0)
    if "Connected: yes" in info.stdout:
        return f"Connected to {dev.name[:40]}."
    tail = [ln.strip() for ln in combined.splitlines() if ln.strip()]
    return (tail[-1] if tail else f"Not connected to {dev.name[:34]}.")[:74]


def disconnect_ble(dev: BleDevice) -> str:
    res = _btctl("disconnect", dev.mac, timeout=8.0, root=True)
    combined = strip_ansi(res.stdout + "\n" + res.stderr)
    if "Successful disconnected" in combined or res.returncode == 0:
        return f"Disconnected {dev.name[:42]}."
    tail = [ln.strip() for ln in combined.splitlines() if ln.strip()]
    return (tail[-1] if tail else "Disconnect failed.")[:74]


def remove_ble(dev: BleDevice) -> str:
    res = _btctl("remove", dev.mac, timeout=8.0, root=True)
    combined = strip_ansi(res.stdout + "\n" + res.stderr)
    if "Device has been removed" in combined or res.returncode == 0:
        return f"Removed {dev.name[:46]}."
    tail = [ln.strip() for ln in combined.splitlines() if ln.strip()]
    return (tail[-1] if tail else "Remove failed.")[:74]


def list_mobile_links() -> list[MobileLink]:
    """Build selectable list of mobile Wi-Fi hotspots, USB tethering, and BT PAN uplinks."""
    links: list[MobileLink] = []

    dev_res = _run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device", "status"], timeout=5.0)
    nm_devs: list[tuple[str, str, str, str]] = []
    for line in dev_res.stdout.splitlines():
        parts = split_terse(line)
        if len(parts) >= 4:
            nm_devs.append((parts[0], parts[1], parts[2], parts[3]))

    active_wifi_con = next((con for dev, kind, st, con in nm_devs if kind == "wifi" and st == "connected"), "")

    try:
        saved = {item.ssid: item for item in list_saved()}
    except Exception:
        saved = {}

    for ssid in saved:
        prof = saved.get(ssid)
        role = "Wi-Fi"
        if prof and prof.name == active_wifi_con:
            links.append(MobileLink("hotspot", f"{role}: {ssid}", prof.name, "active", f"Connected (prio {prof.priority})"))
        elif prof:
            links.append(MobileLink("hotspot", f"{role}: {ssid}", prof.name, "saved", f"Saved (prio {prof.priority})"))
        else:
            links.append(MobileLink("hotspot-missing", f"{role}: {ssid}", ssid, "unplugged", "Not saved yet — A to add"))

    # Check USB / Ethernet tethering interfaces (usb0, eth0, eth1, enx*, RNDIS, CDC-NCM, ipheth)
    usb_ifaces: list[tuple[str, str, str]] = []
    for dev, kind, st, con in nm_devs:
        if kind in ("ethernet", "gsm", "cdma") or dev.startswith(("usb", "enx", "eth", "wwan")):
            usb_ifaces.append((dev, st, con))
    if not usb_ifaces:
        for p in sorted(Path("/sys/class/net").glob("*")):
            if p.name.startswith(("usb", "enx", "eth", "wwan")):
                usb_ifaces.append((p.name, "disconnected", ""))

    if usb_ifaces:
        for dev, st, con in usb_ifaces:
            is_up = st.startswith("connected")
            detail = f"{st} ({con})" if con else st
            links.append(
                MobileLink(
                    "usb",
                    f"USB Tether ({dev})",
                    dev,
                    "active" if is_up else "ready",
                    detail,
                )
            )
    else:
        links.append(
            MobileLink(
                "usb-none",
                "USB Tether (RNDIS / NCM / iPhone)",
                "usb0",
                "unplugged",
                "No USB netdev detected",
            )
        )

    # Check Bluetooth PAN / NAP tethering candidates
    bt_nm = {dev.upper(): (st, con) for dev, kind, st, con in nm_devs if kind == "bt"}
    for bdev in list_ble_devices():
        if not bdev.paired and bdev.mac.upper() not in bt_nm:
            continue
        st, con = bt_nm.get(bdev.mac.upper(), ("paired", ""))
        is_up = st.startswith("connected")
        links.append(
            MobileLink(
                "bt-pan",
                f"BT PAN: {bdev.name[:24]}",
                bdev.mac,
                "active" if is_up else "ready",
                "PAN active" if is_up else "Paired · A to tether",
            )
        )

    return links


def activate_mobile_link(link: MobileLink) -> str:
    if link.kind == "hotspot":
        res = _run(["nmcli", "connection", "up", link.target, "ifname", "wlan0"], root=True, timeout=22.0)
        if res.returncode == 0:
            return f"Connected to {link.label}."
        tail = (res.stderr or res.stdout).strip().splitlines()
        return (tail[-1] if tail else "Hotspot activation failed.")[:74]
    if link.kind in ("usb", "bt-pan"):
        res = _run(["nmcli", "device", "connect", link.target], root=True, timeout=22.0)
        if res.returncode == 0:
            return f"Activated {link.label}."
        tail = (res.stderr or res.stdout).strip().splitlines()
        return (tail[-1] if tail else f"Could not connect {link.target}.")[:74]
    if link.kind == "usb-none":
        return "Connect phone over OTG data port and enable USB tethering."
    return "Add this hotspot in Wi-Fi first."


def disconnect_mobile_link(link: MobileLink) -> str:
    if link.kind == "hotspot":
        res = _run(["nmcli", "connection", "down", link.target], root=True, timeout=12.0)
        return f"Disconnected {link.target}." if res.returncode == 0 else "Could not disconnect."
    if link.kind in ("usb", "bt-pan"):
        res = _run(["nmcli", "device", "disconnect", link.target], root=True, timeout=12.0)
        return f"Disconnected {link.target}." if res.returncode == 0 else "Device is not active."
    return "Nothing active to disconnect."


def decode_throttle_flags(raw: str) -> tuple[str, str]:
    """Decode Raspberry Pi `vcgencmd get_throttled` hex bitmask -> (severity, summary)."""
    text = raw.strip().split("=")[-1].strip()
    try:
        val = int(text, 16)
    except ValueError:
        return "dim", text or "n/a"
    if val == 0:
        return "ok", "0x0 (clean — no undervolt or thermal throttle)"
    now_flags: list[str] = []
    past_flags: list[str] = []
    if val & 0x1:
        now_flags.append("UNDERVOLT")
    if val & 0x2:
        now_flags.append("FREQ_CAP")
    if val & 0x4:
        now_flags.append("THROTTLED")
    if val & 0x8:
        now_flags.append("SOFT_TEMP")
    if val & 0x10000:
        past_flags.append("past-undervolt")
    if val & 0x20000:
        past_flags.append("past-cap")
    if val & 0x40000:
        past_flags.append("past-throttle")
    if val & 0x80000:
        past_flags.append("past-temp")
    sev = "crit" if (val & 0x5) else "warn"
    parts = now_flags + past_flags
    return sev, f"0x{val:x} ({', '.join(parts)})"


def _ascii_bar(pct: float, width: int = 16) -> str:
    clamped = max(0.0, min(100.0, pct))
    filled = int(round((clamped / 100.0) * width))
    return "[" + ("#" * filled) + ("-" * (width - filled)) + f"] {clamped:4.0f}%"


def collect_raw_stats_report() -> list[tuple[str, str]]:
    """Collect a comprehensive, factual hardware/OS/RF telemetry report."""
    lines: list[tuple[str, str]] = []

    # 1. Host, Kernel, Uptime & Load
    lines.append(("hdr", "=== HOST, KERNEL & SoC TELEMETRY ==="))
    uname = platform.uname()
    lines.append(("ok", f"Host / Arch : {socket.gethostname()}  ·  {uname.machine}  ·  {uname.release}"))

    try:
        up_sec = float(Path("/proc/uptime").read_text().split()[0])
        hrs, rem = divmod(int(up_sec), 3600)
        mins, secs = divmod(rem, 60)
        load_parts = Path("/proc/loadavg").read_text().split()[:3]
        load1 = float(load_parts[0])
        sev_load = "crit" if load1 >= 3.5 else ("warn" if load1 >= 2.0 else "ok")
        lines.append((sev_load, f"Uptime/Load : {hrs:02d}h {mins:02d}m {secs:02d}s  ·  load {' / '.join(load_parts)} (4 cores)"))
    except OSError:
        pass

    temp_r = _run(["vcgencmd", "measure_temp"], timeout=2.0)
    clock_r = _run(["vcgencmd", "measure_clock", "arm"], timeout=2.0)
    volt_r = _run(["vcgencmd", "measure_volts", "core"], timeout=2.0)
    throt_r = _run(["vcgencmd", "get_throttled"], timeout=2.0)

    temp_str = temp_r.stdout.strip().replace("temp=", "") or "n/a"
    temp_val = 0.0
    try:
        temp_val = float(temp_str.split("'")[0])
    except ValueError:
        pass
    temp_sev = "crit" if temp_val >= 80.0 else ("warn" if temp_val >= 68.0 else "ok")

    arm_mhz = "n/a"
    if "=" in clock_r.stdout:
        try:
            arm_mhz = f"{int(clock_r.stdout.strip().split('=')[1]) // 1_000_000} MHz"
        except ValueError:
            pass
    volt_str = volt_r.stdout.strip().replace("volt=", "") or "n/a"
    lines.append((temp_sev, f"SoC Thermal : {temp_str}  ·  ARM {arm_mhz}  ·  Core {volt_str}"))

    th_sev, th_desc = decode_throttle_flags(throt_r.stdout)
    lines.append((th_sev, f"Throttle Reg: {th_desc}"))

    # 2. Memory & Swap
    lines.append(("hdr", "=== MEMORY & SWAP (/proc/meminfo) ==="))
    try:
        mem: dict[str, int] = {}
        for ln in Path("/proc/meminfo").read_text().splitlines():
            ps = ln.split()
            if len(ps) >= 2:
                mem[ps[0].rstrip(":")] = int(ps[1])
        tot = mem.get("MemTotal", 0) / 1024.0
        avail = mem.get("MemAvailable", 0) / 1024.0
        free = mem.get("MemFree", 0) / 1024.0
        cached = (mem.get("Buffers", 0) + mem.get("Cached", 0)) / 1024.0
        used = max(0.0, tot - avail)
        pct = (used / tot * 100.0) if tot > 0 else 0.0
        m_sev = "crit" if pct >= 90 else ("warn" if pct >= 78 else "ok")
        lines.append((m_sev, f"RAM Usage   : {used:5.1f} / {tot:5.1f} MiB {_ascii_bar(pct)}"))
        lines.append(("dim", f"RAM Detail  : avail {avail:5.1f} MiB · free {free:4.1f} MiB · cache {cached:5.1f} MiB"))
        st = mem.get("SwapTotal", 0) / 1024.0
        sf = mem.get("SwapFree", 0) / 1024.0
        su = max(0.0, st - sf)
        spct = (su / st * 100.0) if st > 0 else 0.0
        lines.append(("ok" if spct < 50 else "warn", f"Swap Usage  : {su:5.1f} / {st:5.1f} MiB {_ascii_bar(spct)}"))
    except OSError:
        lines.append(("warn", "Meminfo unavailable"))

    # 3. Filesystems & Inodes
    lines.append(("hdr", "=== STORAGE & INODES (df -h / df -ih) ==="))
    df_r = _run(["df", "-h", "/", "/boot/firmware", "/run", "/dev/shm"], timeout=3.0)
    for idx, ln in enumerate(df_r.stdout.splitlines()):
        if idx == 0:
            lines.append(("dim", ln[:74]))
            continue
        cols = ln.split()
        if len(cols) >= 6:
            pct_s = cols[4].rstrip("%")
            sev = "ok"
            try:
                p = int(pct_s)
                sev = "crit" if p >= 92 else ("warn" if p >= 80 else "ok")
            except ValueError:
                pass
            lines.append((sev, f"{cols[5]:<15} {cols[2]:>6} / {cols[1]:<6} avail {cols[3]:>6} ({cols[4]}) [{cols[0]}]"))
    dfi_r = _run(["df", "-ih", "/"], timeout=3.0)
    dfi_lines = dfi_r.stdout.splitlines()
    if len(dfi_lines) >= 2:
        ic = dfi_lines[1].split()
        if len(ic) >= 5:
            lines.append(("dim", f"Root Inodes : used {ic[2]} / {ic[1]} (free {ic[3]}, {ic[4]})"))

    # 4. Wireless, RF & Routing
    lines.append(("hdr", "=== WIRELESS, RF & NETWORK STACK ==="))
    iw_r = _run(["/sbin/iw", "dev", "wlan0", "link"], timeout=3.0)
    iw_txt = iw_r.stdout.strip()
    if "Not connected" in iw_txt or not iw_txt:
        lines.append(("warn", "wlan0 Link  : Not associated"))
    else:
        bssid = ssid = freq = sig = rx_rate = tx_rate = ""
        for ln in iw_txt.splitlines():
            s = ln.strip()
            if s.startswith("Connected to "):
                bssid = s.split()[2]
            elif s.startswith("SSID:"):
                ssid = s.split(":", 1)[1].strip()
            elif s.startswith("freq:"):
                freq = s.split(":", 1)[1].strip()
            elif s.startswith("signal:"):
                sig = s.split(":", 1)[1].strip()
            elif s.startswith("rx bitrate:"):
                rx_rate = s.split(":", 1)[1].strip()
            elif s.startswith("tx bitrate:"):
                tx_rate = s.split(":", 1)[1].strip()
        lines.append(("ok", f"wlan0 Assoc : SSID '{ssid}'  ·  BSSID {bssid}  ·  {freq} MHz"))
        lines.append(("ok", f"RF Signal   : {sig}  ·  RX {rx_rate}  ·  TX {tx_rate}"))

    ip_r = _run(["ip", "-br", "-4", "addr", "show"], timeout=3.0)
    for ln in ip_r.stdout.splitlines():
        cols = ln.split()
        if cols and cols[0] != "lo":
            lines.append(("ok", f"IPv4 {cols[0]:<7}: {' '.join(cols[1:])[:58]}"))
    rt_r = _run(["ip", "-4", "route", "show", "default"], timeout=3.0)
    rt_line = rt_r.stdout.strip().splitlines()
    if rt_line:
        lines.append(("dim", f"Default Rte : {rt_line[0][:58]}"))
    else:
        lines.append(("warn", "Default Rte : none"))

    # Packet counters from /proc/net/dev
    try:
        for ln in Path("/proc/net/dev").read_text().splitlines()[2:]:
            if ":" not in ln:
                continue
            iface, rest = ln.split(":", 1)
            iface = iface.strip()
            if iface == "lo":
                continue
            nums = [int(x) for x in rest.split()]
            if len(nums) >= 12:
                rx_mb = nums[0] / (1024 * 1024)
                tx_mb = nums[8] / (1024 * 1024)
                errs = nums[2] + nums[10]
                drops = nums[3] + nums[11]
                sev = "warn" if errs > 0 else "dim"
                lines.append((sev, f"Counters {iface:<5}: RX {rx_mb:6.1f} MiB · TX {tx_mb:6.1f} MiB · err {errs} · drop {drops}"))
    except OSError:
        pass

    # 5. Bluetooth & RFKill
    lines.append(("hdr", "=== BLUETOOTH, RFKILL & PERIPHERALS ==="))
    bt_on, bt_mac, bt_desc = bt_controller_summary()
    bt_devs = list_ble_devices()
    paired_n = sum(1 for d in bt_devs if d.paired)
    conn_n = sum(1 for d in bt_devs if d.connected)
    lines.append(("ok" if bt_on else "warn", f"BlueZ Stack : {bt_desc} · paired {paired_n} · active {conn_n}"))

    rf_r = _run(["/sbin/rfkill", "-r", "-o", "TYPE,DEVICE,SOFT,HARD"], timeout=3.0)
    for ln in rf_r.stdout.splitlines()[1:]:
        blocked = "blocked" in ln and "unblocked" not in ln.replace("blocked", "", 1)
        is_blk = any(tok == "blocked" for tok in ln.split())
        lines.append(("warn" if is_blk else "dim", f"rfkill      : {ln.strip()}"))

    usb_r = _run(["lsusb"], timeout=3.0)
    for ln in usb_r.stdout.splitlines():
        if "Linux Foundation" in ln:
            continue
        short = ln.split("ID ", 1)[-1] if "ID " in ln else ln
        lines.append(("dim", f"USB Device  : {short[:58]}"))

    # 6. Systemd Health
    lines.append(("hdr", "=== SYSTEMD & READER SYNC STATUS ==="))
    fail_r = _run(["systemctl", "--failed", "--no-legend", "--plain"], timeout=3.0)
    failed_units = [ln.strip() for ln in fail_r.stdout.splitlines() if ln.strip()]
    if failed_units:
        lines.append(("warn", f"Failed Units: {len(failed_units)} ({failed_units[0].split()[0]})"))
    else:
        lines.append(("ok", "Systemd     : 0 failed units"))
    sync_cfg = Path("/etc/gpi-reader/sync.env").is_file()
    lines.append(("ok" if sync_cfg else "dim", f"Reader Sync : {'/etc/gpi-reader/sync.env configured' if sync_cfg else 'sync.env not configured (offline seed active)'}"))

    return lines
