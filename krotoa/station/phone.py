"""ModemManager controls. Only explicit terminal actions may originate a call or SMS."""
import os
from pathlib import Path
import re
import subprocess
import tempfile

from engine import clean

BASE = "/org/freedesktop/ModemManager1/"


def mm(*args):
    proc = subprocess.run(["mmcli", *args], capture_output=True, text=True, timeout=65,
                          env={**os.environ, "LC_ALL": "C.UTF-8"})
    if proc.returncode:
        raise ValueError(clean(proc.stderr).strip() or "ModemManager unavailable")
    return clean(proc.stdout).strip()


def objects(output, kind):
    return re.findall(BASE + kind + r"/[0-9]+\b", output)


def one(output, kind):
    paths = objects(output, kind)
    if len(paths) != 1:
        raise ValueError(f"Expected one {kind}, found {len(paths)}")
    return paths[0]


def number(raw):
    value = re.sub(r"[ ().-]", "", raw)
    if not re.fullmatch(r"\+?[0-9]{1,15}", value):
        raise ValueError("Enter a phone number with digits and optional leading +")
    return value


def confirm(action):
    if input(f"{action}\nType yes to confirm > ").strip() != "yes":
        raise ValueError("Cancelled")


def run(tool):
    modem = one(mm("-L"), "Modem")
    if tool == "inbox":
        listing = mm("-m", modem, "--messaging-list-sms")
        print(listing)
        choice = input("SMS ID to read (Enter to close) > ").strip()
        if choice:
            sms = BASE + "SMS/" + choice
            if sms not in objects(listing, "SMS"):
                raise ValueError("Unknown SMS")
            print(mm("-s", sms))
        return
    if tool in ("calls", "answer", "hangup", "tone"):
        listing = mm("-m", modem, "--voice-list-calls")
        print(listing)
        if tool == "calls":
            return
        selected = BASE + "Call/" + input("Call ID > ").strip()
        if selected not in objects(listing, "Call"):
            raise ValueError("Unknown call")
        if tool == "tone":
            digit = input("Key (0-9 * #) > ")
            if not re.fullmatch(r"[0-9*#]", digit):
                raise ValueError("Invalid key")
            print(mm("-o", selected, "--send-dtmf=" + digit))
        else:
            confirm(f"{tool} {selected}")
            print(mm("-o", selected, "--accept" if tool == "answer" else "--hangup"))
        return
    if tool not in ("call", "sms", "voicemail"):
        raise ValueError("Unknown phone action")
    if tool == "voicemail":
        path = Path.home() / ".config/krotoa/voicemail"
        recipient = number(path.read_text().strip() if path.exists() else input("Carrier voicemail number > "))
    else:
        recipient = number(input("Number > "))
    if tool == "sms":
        text = input("SMS > ")
        if not text.strip() or len(text) > 1600 or clean(text) != text:
            raise ValueError("Empty, invalid or oversized SMS")
        confirm(f"Send to {recipient}\n{text}")
        with tempfile.TemporaryDirectory() as tmp:
            body = Path(tmp) / "body"
            body.write_text(text)
            sms = one(mm("-m", modem, "--messaging-create-sms=number=" + recipient,
                         "--messaging-create-sms-with-text=" + str(body)), "SMS")
        print(mm("-s", sms, "--send"))
    else:
        confirm(f"Dial {recipient}")
        call = one(mm("-m", modem, "--voice-create-call=number=" + recipient), "Call")
        print(mm("-o", call, "--start"))
