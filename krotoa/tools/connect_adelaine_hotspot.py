#!/usr/bin/env python3
"""Sync Krotoa hotspot credentials to Adelaine (Pi Zero 2 W).

Installs an explicit-only Krotoa wpa profile (priority=0, disabled=1) and leaves
the prefer-hotspot timer masked — Gadget/adelaine-net owns when hotspot is used.
Can still switch Adelaine onto Krotoa for a one-shot LTE HTTPS check.
Never prints Wi-Fi PSKs.
"""
import configparser
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
PHONE_KEY = Path(os.environ.get("KROTOA_SSH_KEY", str(Path.home() / ".ssh/id_ed25519")))
ADELAINE_KEY = Path(os.environ.get("ADELAINE_KEY", str(Path.home() / ".ssh/id_adelaine")))
PHONE_HOSTS = ROOT / "config/krotoa-known-hosts-20261212"
PI_HOME_HOST = os.environ.get("ADELAINE_HOME_HOST", "10.0.0.241")

PHONE_SSH = [
    "ssh", "-i", str(PHONE_KEY), "-o", "IdentitiesOnly=yes",
    "-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
    "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={PHONE_HOSTS}",
    "root@172.16.43.1",
]
PI_HOME_SSH = [
    "ssh", "-i", str(ADELAINE_KEY), "-o", "IdentitiesOnly=yes",
    "-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
    "-o", "StrictHostKeyChecking=accept-new", "-F", "/dev/null",
    f"root@{PI_HOME_HOST}",
]
PI_HOTSPOT_SSH = [
    "ssh", "-i", str(ADELAINE_KEY), "-o", "IdentitiesOnly=yes",
    "-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
    "-o", "StrictHostKeyChecking=accept-new", "-o", "HostKeyAlias=adelaine",
    "-o", "ProxyCommand=" + shlex.join(PHONE_SSH[:-1] + ["-W", "%h:%p", PHONE_SSH[-1]]),
    "root@10.42.0.199",
]

ADELAINE_GUARD_SCRIPT = """#!/usr/bin/python3
import re
import subprocess
import time

def out(*cmd):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
    return p.stdout

st_raw = out("/usr/sbin/wpa_cli", "-i", "wlan0", "status")
st = dict(line.split("=", 1) for line in st_raw.splitlines() if "=" in line)
ssid = st.get("ssid", "")
wpa_state = st.get("wpa_state", "")
ip_raw = out("/usr/sbin/ip", "-4", "-o", "addr", "show", "dev", "wlan0")
ips = re.findall(r"inet (\\d+\\.\\d+\\.\\d+\\.\\d+)/", ip_raw)

# 1. If connected to home Wi-Fi, scan for Krotoa and switch up to priority=20 hotspot when visible.
if wpa_state == "COMPLETED" and ssid != "Krotoa":
    out("/usr/sbin/wpa_cli", "-i", "wlan0", "scan")
    time.sleep(3.5)
    scans = out("/usr/sbin/wpa_cli", "-i", "wlan0", "scan_results")
    for line in scans.splitlines()[1:]:
        parts = line.split("\\t")
        if len(parts) >= 5 and parts[4] == "Krotoa":
            subprocess.run(["/usr/bin/systemctl", "restart", "ifup@wlan0.service"], check=True, timeout=45)
            raise SystemExit(0)

# 2. Keep DHCP lease/gateway synchronized if wpa_supplicant roamed between Krotoa and home Wi-Fi.
on_hotspot_ip = any(ip.startswith("10.42.0.") for ip in ips)
if wpa_state == "COMPLETED":
    if (ssid == "Krotoa" and not on_hotspot_ip) or (ssid and ssid != "Krotoa" and on_hotspot_ip):
        subprocess.run(["/usr/bin/systemctl", "restart", "ifup@wlan0.service"], check=True, timeout=45)
"""

ADELAINE_UNIT = """[Unit]
Description=Prefer Krotoa cellular hotspot and keep wlan0 DHCP lease synced
After=network.target ifup@wlan0.service

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/krotoa-prefer-hotspot
"""

ADELAINE_TIMER = """[Unit]
Description=Periodically prefer Krotoa hotspot when in range

[Timer]
OnBootSec=25s
OnUnitActiveSec=30s
AccuracySec=5s

[Install]
WantedBy=timers.target
"""


def wait_for_krotoa_hotspot_and_lte() -> tuple[str, str, dict]:
    print("1/4 Waiting for Krotoa USB SSH (172.16.43.1), SIM LTE, and 'Krotoa' AP...")
    deadline = time.monotonic() + 120
    last_info = {}
    while time.monotonic() < deadline:
        p = subprocess.run(
            PHONE_SSH + [
                "python3 -c 'import configparser, json, subprocess; "
                "cp = configparser.ConfigParser(interpolation=None); "
                "cp.read(\"/etc/NetworkManager/system-connections/krotoa-hotspot.nmconnection\"); "
                "addr = subprocess.run([\"ip\", \"-4\", \"-j\", \"addr\", \"show\", \"dev\", \"wlan0\"], capture_output=True, text=True).stdout.strip() or \"[]\"; "
                "routes = subprocess.run([\"ip\", \"-4\", \"-j\", \"route\", \"show\", \"default\"], capture_output=True, text=True).stdout.strip() or \"[]\"; "
                "wlan = \"krotoa-hotspot\" if \"10.42.0.1\" in addr else \"\"; "
                "print(json.dumps({\"ssid\": cp[\"wifi\"][\"ssid\"], \"psk\": cp[\"wifi-security\"][\"psk\"], \"wlan0\": wlan, \"routes\": json.loads(routes)}))'"
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if p.returncode == 0 and p.stdout.strip():
            data = json.loads(p.stdout.strip())
            devs = [r.get("dev", "") for r in data["routes"]]
            mm_connected = any(d.startswith("qmapmux") for d in devs)
            last_info = {"wlan0": data["wlan0"], "default_devs": devs, "mm_connected": mm_connected}
            if data["wlan0"] == "krotoa-hotspot" and any(d.startswith("qmapmux") for d in devs):
                print(f"    Krotoa ready: wlan0={data['wlan0']}, uplink={devs}")
                return data["ssid"], data["psk"], last_info
        time.sleep(3)
    raise RuntimeError(f"Timed out waiting for Krotoa hotspot + LTE (last={last_info})")


def configure_adelaine(ssid: str, psk: str) -> None:
    print("2/4 Pushing hotspot credentials (priority=20) + preference timer to Adelaine...")
    # Reach Adelaine either on home LAN (10.0.0.241) or already on hotspot (10.42.0.199)
    target_ssh = PI_HOME_SSH
    if subprocess.run(PI_HOME_SSH + ["true"], capture_output=True, timeout=6).returncode != 0:
        target_ssh = PI_HOTSPOT_SSH

    payload = json.dumps({
        "ssid": ssid,
        "psk": psk,
        "guard": ADELAINE_GUARD_SCRIPT,
        "unit": ADELAINE_UNIT,
        "timer": ADELAINE_TIMER,
    })

    remote_installer = r"""
import json, os, re, shutil, subprocess
from pathlib import Path

data = json.loads(input())
conf = Path("/etc/wpa_supplicant/wpa_supplicant.conf")
bak = Path("/root/wpa_supplicant.conf.pre-krotoa-0.0.1")
if not bak.exists():
    shutil.copy2(conf, bak)

txt = conf.read_text()
# Remove any existing Krotoa network block(s) while preserving Twinkle and header lines
cleaned = re.sub(
    r"(?:#[^\n]*Krotoa[^\n]*\n)?network=\{\s*(?:[^{}]|\n)*?ssid=\"Krotoa\"(?:[^{}]|\n)*?\}\n?",
    "",
    txt,
).rstrip() + "\n\n"

# Explicit-only profile: Gadget/adelaine-net must enable this. Never win on boot.
block = (
    "# Krotoa cellular hotspot; explicit-only (disabled until adelaine-net connect hotspot).\n"
    "network={\n"
    f'    ssid="{data["ssid"]}"\n'
    f'    psk="{data["psk"]}"\n'
    "    key_mgmt=WPA-PSK\n"
    "    proto=RSN\n"
    "    pairwise=CCMP\n"
    "    group=CCMP\n"
    "    priority=0\n"
    "    disabled=1\n"
    '    id_str="krotoa-hotspot"\n'
    "}\n"
)
conf.write_text(cleaned + block)
os.chmod(conf, 0o600)

guard = Path("/usr/local/sbin/krotoa-prefer-hotspot")
guard.write_text(data["guard"])
os.chmod(guard, 0o755)
Path("/etc/systemd/system/krotoa-prefer-hotspot.service").write_text(data["unit"])
Path("/etc/systemd/system/krotoa-prefer-hotspot.timer").write_text(data["timer"])
subprocess.run(["systemctl", "daemon-reload"], check=True)
# Gadget owns Wi-Fi: install the unit files but do NOT enable the 30s scanner.
subprocess.run(["systemctl", "disable", "--now", "krotoa-prefer-hotspot.timer"], check=False)
subprocess.run(["systemctl", "mask", "krotoa-prefer-hotspot.timer"], check=False)
"""
    p = subprocess.run(
        target_ssh + [f"python3 -c {shlex.quote(remote_installer)}"],
        input=payload,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if p.returncode != 0:
        raise RuntimeError(f"Failed configuring Adelaine: {p.stderr}")

    print("3/4 Triggering Adelaine wlan0 association to 'Krotoa'...")
    subprocess.Popen(
        target_ssh + ["nohup sh -c 'sleep 1; systemctl restart ifup@wlan0.service' >/dev/null 2>&1 &"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def verify_adelaine_on_hotspot() -> None:
    print("4/4 Verifying Adelaine at 10.42.0.199 via Krotoa + SIM LTE HTTPS...")
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        p = subprocess.run(
            PI_HOTSPOT_SSH + [
                "hostname && "
                "wpa_cli -i wlan0 status | grep -E '^(ssid|wpa_state|ip_address)=' && "
                "ip -4 route show default && "
                "curl -4 --silent --show-error --head --output /dev/null "
                "--connect-timeout 10 --max-time 20 "
                "--write-out 'HTTPS_OK code=%{http_code} tls=%{ssl_verify_result}\\n' "
                "https://deb.debian.org/debian/"
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if p.returncode == 0 and "ssid=Krotoa" in p.stdout and "HTTPS_OK code=200 tls=0" in p.stdout:
            print("=== ADELAINE HOTSPOT VERIFIED ===")
            print(p.stdout.strip())
            return
        time.sleep(3)
    raise RuntimeError("Timed out waiting for Adelaine at 10.42.0.199 over Krotoa hotspot")


def main() -> None:
    ssid, psk, _ = wait_for_krotoa_hotspot_and_lte()
    configure_adelaine(ssid, psk)
    verify_adelaine_on_hotspot()


if __name__ == "__main__":
    main()
