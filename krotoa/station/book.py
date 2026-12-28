#!/usr/bin/python3
"""Entry points used by both the console and GNU make."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

import audio
import engine
from engine import BOOK, WORK, catalog, clean
import phone


def battery():
    for path in sorted(Path("/sys/class/power_supply").glob("*")):
        if path.name.lower().startswith(("battery", "cw", "bat", "bms")) and (path / "capacity").exists():
            status = (path / "status").read_text().strip() if (path / "status").exists() else ""
            return f"{(path / 'capacity').read_text().strip()}% {status}".strip()
    return "no battery data"


def https(raw):
    url = raw.strip()
    parts = urlsplit(url)
    if (parts.scheme != "https" or not parts.hostname or parts.username is not None or
            parts.password is not None or parts.port not in (None, 443) or
            any(c.isspace() for c in url) or clean(url) != url or "\\" in url):
        raise ValueError("Enter an HTTPS URL without credentials")
    return url


def fetch(tool):
    url = https(input("HTTPS URL > "))
    if tool == "curl":
        args = ["curl", "-q", "-gfsS", "--max-time", "20", "--proto", "=https",
                "--max-filesize", "32768", "--", url]
        phone.confirm("GET " + url)
        print(clean(subprocess.check_output(args, timeout=25).decode(errors="replace"))[:32768])
    else:
        path = engine.local_file(input("Save as > "), allow_new=True)
        phone.confirm(f"Download {url} to {path}")
        with tempfile.TemporaryDirectory(dir=WORK) as tmp:
            dest = Path(tmp) / "download"
            # Enforce a hard file-size limit even for chunked responses.
            args = ["wget", "--no-config", "--https-only", "--max-redirect=0", "--tries=1",
                    "-T", "20", "-qO", str(dest), "--", url]
            subprocess.run(["prlimit", "--fsize=8388608:8388608", "--", *args],
                           timeout=45, check=True)
            os.link(dest, path)  # fails if the destination was created during the download
            print(path)


def tool(name):
    if name not in catalog():
        raise ValueError("Unknown task")
    if name == "status":
        print(f"{os.uname().nodename}  /  {os.uname().machine}  /  {os.uname().release}")
        print("Uptime  %d min" % (float(Path("/proc/uptime").read_text().split()[0]) / 60))
        print(battery())
    elif name == "storage":
        disk = shutil.disk_usage(WORK)
        print(f"{disk.free / 2**30:.1f} GiB free of {disk.total / 2**30:.1f} GiB")
    elif name == "power":
        print(battery())
    elif name == "files":
        print(clean("\n".join(sorted(p.name for p in WORK.iterdir() if not p.name.startswith("."))))
              or "Workspace empty")
    elif name == "read_file":
        print(clean(engine.read_text(engine.local_file(input("Workspace file > ")))))
    elif name in ("curl", "wget"):
        fetch(name)
    elif name == "email":
        os.execlp("neomutt", "neomutt")
    elif name == "browser":
        os.execlp("w3m", "w3m", https(input("HTTPS URL > ")))
    elif name in ("ssh", "blessh"):
        alias = input("Enrolled alias > ").strip()
        if not re.fullmatch(r"[a-z][a-z0-9-]{0,28}", alias):
            raise ValueError("Use an enrolled logical name")
        phone.confirm(f"Connect to {alias} via {name}")
        if name == "blessh":
            os.execlp("fleet", "fleet", "ssh", alias)
        os.execlp("ssh", "ssh", "-o", "StrictHostKeyChecking=yes", "--", alias)
    else:
        phone.run(name)


def make_command(name):
    if name not in catalog():
        raise ValueError("Unknown make target")
    return ["make", "--no-print-directory", "-s", "-f", str(BOOK / "Makefile"), name]


def execute(text):
    result = engine.plan(text)
    target = result["tool"]
    if target == "chat":
        reply, stats = engine.complete(text)
        print(reply)
        show_usage(stats)
        return
    show_usage(result)
    print("make", target, flush=True)
    if catalog()[target][0] != "auto":
        phone.confirm("Open this task?")
    subprocess.run(make_command(target), check=True)


def show_usage(stats):
    print(f"[{stats['tokens']} / {engine.CTX} tokens, {stats['dropped']} old turns removed]",
          file=sys.stderr)


def chat(voice=False):
    history = []
    while True:
        if voice:
            if input("Enter to record, /quit to exit > ") == "/quit":
                break
            text = audio.record()
            print(text)
            if input("Enter to send, anything else to discard > "):
                continue
        else:
            text = input("you > ")
            if text == "/quit":
                break
            if text == "/clear":
                history.clear()
                continue
        if text.strip():
            reply, stats = engine.complete(text, history)
            print(reply)
            show_usage(stats)
            history = history[2 * stats["dropped"]:] + [
                {"role": "user", "content": text}, {"role": "assistant", "content": reply}]


def main(command, *args):
    if command == "help":
        print("KROTOA  //  MakefileBook\n")
        print("make voice   reviewed voice task      make run      typed task")
        print("make ramble  spoken chat              make chat     typed chat")
        print("make dictate transcript only          make script   copy-only proposal")
        print("make doctor  inspect installation     make console  touch UI")
        for name, (mode, title) in catalog().items():
            print(f"  {name:12} {mode:7} {title}")
    elif command == "setup":
        WORK.mkdir(exist_ok=True, parents=True, mode=0o700)
    elif command == "doctor":
        print(f"Workspace  {WORK}")
        for item in ("whisper-cli", "llama-server", "arecord", "amixer", "mmcli", "ssh",
                     "fleet", "w3m", "neomutt", "wget", "curl", "prlimit", "sudo"):
            print(f"{item:15} {shutil.which(item) or 'missing'}")
        for file in (engine.MODELS / engine.MODEL, engine.WHISPER, Path(audio.ROUTE),
                     Path("/etc/fleet/peers.json"), Path("/etc/krotoa/modules.json")):
            print("ready  " if file.is_file() else "missing", file)
        print("Model", engine.api("/health", timeout=2)["status"])
    elif command == "model":
        if engine.api("/health", timeout=3)["status"] != "ok":
            raise ValueError("Model not ready")
    elif command == "serve":
        engine.serve()
    elif command == "import-model":
        engine.import_model()
    elif command in ("check-whisper", "check-mic"):
        audio.check(command == "check-mic")
    elif command == "tool":
        tool(*args)
    elif command == "plan":
        print(json.dumps(engine.plan(sys.stdin.read(24001))))
    elif command == "script":
        name = input("Workspace filename > ").strip()
        task = input("Requested change > ")
        preview, stats = engine.script(name, task)
        show_usage(stats)
        print("# REVIEW ONLY. Copy manually if satisfied.")
        print(preview)
    elif command in ("chat", "ramble"):
        chat(command == "ramble")
    elif command in ("ask", "run"):
        execute(input("Task > "))
    elif command in ("voice", "dictate"):
        text = audio.record()
        print(text)
        if command == "voice":
            if input("Enter to submit, anything else to discard > "):
                return
            execute(text)
    else:
        raise ValueError("Unknown entry point")


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except (KeyboardInterrupt, EOFError):
        sys.exit(130)
    except (ValueError, OSError, subprocess.SubprocessError, KeyError) as error:
        sys.exit(clean(str(error)))
