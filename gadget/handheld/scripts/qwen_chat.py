#!/usr/bin/env python3
"""Single-turn terminal assistant for GPi Case 2W -> gadget.dylanmccapes.systems/chat (qwen3:8b).

Bound to [Y] in /scripts/Makefile:
  1. Waits for input at `Ask qwen3:8b > `
  2. Streams one qwen3:8b completion cleanly (unprefixed lines for easy copy/paste)
  3. Immediately returns to the interactive bash terminal session so the operator
     can scroll/copy/paste commands or snippets from the agent output into bash.

Pass `--repl` if an explicit multi-turn loop is ever desired from the command line.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import readline  # noqa: F401 - enables Up/Down D-pad history in input()
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_CHAT_URL = "https://gadget.dylanmccapes.systems/chat"
FALLBACK_CHAT_URL = "https://gadget.dylanmccapes.systems/video/chat"
DEFAULT_MODEL = "qwen3:8b"
DEFAULT_SYSTEM_PROMPT = (
    "You are a concise Linux/Debian terminal assistant on a 78-column handheld display. "
    "Put runnable shell commands on their own clean lines without leading '$ ' prompts."
)
ENV_FILE = Path("/etc/gpi-reader/video.env")


def load_env_config() -> dict[str, str]:
    cfg: dict[str, str] = {}
    if ENV_FILE.is_file():
        try:
            for raw in ENV_FILE.read_text(encoding="utf-8", errors="replace").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip().strip('"').strip("'")
        except OSError:
            pass
    for k in (
        "GADGET_CHAT_URL",
        "GADGET_CHAT_MODEL",
        "GADGET_CHAT_TOKEN",
        "GADGET_VIDEO_TOKEN",
        "GADGET_CHAT_SYSTEM",
    ):
        if os.environ.get(k):
            cfg[k] = os.environ[k].strip()
    return cfg


def resolve_chat_config() -> tuple[str, str, str, str]:
    cfg = load_env_config()
    url = (cfg.get("GADGET_CHAT_URL") or DEFAULT_CHAT_URL).strip()
    model = (cfg.get("GADGET_CHAT_MODEL") or DEFAULT_MODEL).strip() or DEFAULT_MODEL
    token = (cfg.get("GADGET_CHAT_TOKEN") or cfg.get("GADGET_VIDEO_TOKEN") or "").strip()
    system_prompt = cfg.get("GADGET_CHAT_SYSTEM", DEFAULT_SYSTEM_PROMPT).strip()
    return url, model, token, system_prompt


def _open_chat_request(
    url: str,
    payload: dict[str, object],
    token: str = "",
    timeout: float = 180.0,
) -> tuple[object, str]:
    """Open POST request to /chat; transparently fall back to /video/chat on 404."""
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    candidates = [url]
    if url.rstrip("/") == DEFAULT_CHAT_URL and FALLBACK_CHAT_URL not in candidates:
        candidates.append(FALLBACK_CHAT_URL)

    last_err: Exception | None = None
    for idx, target in enumerate(candidates):
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/x-ndjson, application/json",
            "User-Agent": "GadgetQwenChat/1.1",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(target, data=body, headers=headers, method="POST")
        try:
            return urllib.request.urlopen(req, timeout=timeout), target
        except urllib.error.HTTPError as exc:
            if exc.code == 404 and idx + 1 < len(candidates):
                last_err = exc
                continue
            raise
        except Exception as exc:
            last_err = exc
            raise
    assert last_err is not None
    raise last_err


def stream_chat_turn(
    url: str,
    model: str,
    messages: list[dict[str, str]],
    *,
    token: str = "",
    think: bool = False,
    timeout: float = 180.0,
) -> tuple[str, str]:
    """Send messages to /chat, stream unprefixed assistant lines, return (reply, active_url)."""
    payload: dict[str, object] = {
        "model": model,
        "messages": messages,
        "stream": True,
        "think": think,
    }
    resp, used_url = _open_chat_request(url, payload, token=token, timeout=timeout)
    chunks: list[str] = []
    printed_header = False

    with resp:
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if "ndjson" not in ctype:
            raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
            reply = str(
                data.get("reply")
                or ((data.get("message") or {}).get("content") if isinstance(data.get("message"), dict) else "")
                or ""
            )
            sys.stdout.write(f"\033[1;36m[{model}]\033[0m\n{reply}\n")
            sys.stdout.flush()
            return reply, used_url

        for raw_line in resp:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            try:
                pkt = json.loads(line)
            except Exception:
                continue
            if pkt.get("error"):
                raise RuntimeError(str(pkt["error"]))
            msg = pkt.get("message")
            piece = ""
            if isinstance(msg, dict):
                piece = str(msg.get("content") or "")
            elif "reply" in pkt and not chunks:
                piece = str(pkt.get("reply") or "")
            if piece:
                if not printed_header:
                    sys.stdout.write(f"\033[1;36m[{model}]\033[0m\n")
                    printed_header = True
                chunks.append(piece)
                sys.stdout.write(piece)
                sys.stdout.flush()
            if pkt.get("done"):
                break

    full = "".join(chunks)
    if printed_header:
        if not full.endswith("\n"):
            sys.stdout.write("\n")
    else:
        sys.stdout.write(f"\033[1;36m[{model}]\033[0m\n(empty reply)\n")
    sys.stdout.flush()
    return full, used_url


def run_single_turn(
    url: str,
    model: str,
    token: str = "",
    system_prompt: str = DEFAULT_SYSTEM_PROMPT,
    think: bool = False,
) -> int:
    """Wait for one user chat message, stream the reply, and immediately exit back to bash."""
    short_host = urllib.parse.urlparse(url).netloc or url
    print(f"\033[1;32m[{model}]\033[0m \033[0;90m({short_host}/chat · Select: Keyboard · B: Cancel)\033[0m")

    while True:
        try:
            user_text = input("\033[1;33mAsk >\033[0m ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not user_text:
            continue
        if user_text.lower() in ("exit", "quit", "/exit", "/quit", ":q"):
            return 0
        break

    msgs: list[dict[str, str]] = []
    if system_prompt:
        msgs.append({"role": "system", "content": system_prompt})
    msgs.append({"role": "user", "content": user_text})

    try:
        stream_chat_turn(url, model, msgs, token=token, think=think)
        print("\033[0;90m[L: Scroll -> A: Select Start, D-Pad multi-line, A: Copy -> X: Paste]\033[0m")
        return 0
    except KeyboardInterrupt:
        sys.stdout.write("\n\033[0;90m[cancelled]\033[0m\n")
        sys.stdout.flush()
        return 130
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:200]
        except Exception:
            pass
        print(f"\033[1;31m[HTTP {exc.code}]\033[0m {detail or exc.reason}")
        return 1
    except Exception as exc:
        print(f"\033[1;31m[error]\033[0m {exc}")
        return 1


def run_repl(
    url: str,
    model: str,
    token: str = "",
    system_prompt: str = DEFAULT_SYSTEM_PROMPT,
    think: bool = False,
) -> int:
    """Optional multi-turn REPL when explicitly requested via `--repl`."""
    active_url = url
    messages: list[dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    last_reply = ""
    short_host = urllib.parse.urlparse(active_url).netloc or active_url

    print(f"\033[1;32m[{model} repl]\033[0m via \033[0;36m{short_host}/chat\033[0m")
    print("\033[0;90mL/R: Scroll · Select: Keyboard (PST=Paste) · /copy · /clear · B: Quit\033[0m")

    while True:
        try:
            user_text = input("\n\033[1;33mYou >\033[0m ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n\033[0;90m[chat closed]\033[0m")
            return 0

        if not user_text:
            continue

        low = user_text.lower()
        if low in ("exit", "quit", "/exit", "/quit", ":q"):
            print("\033[0;90m[chat closed]\033[0m")
            return 0
        if low == "/copy":
            if last_reply:
                try:
                    sys.path.insert(0, "/opt/gpi-pad")
                    from clipboard_io import write_clipboard  # type: ignore

                    write_clipboard(last_reply)
                except Exception:
                    Path("/tmp/gpi-clipboard.txt").write_text(last_reply, encoding="utf-8")
                print(f"\033[0;90m[copied last reply ({len(last_reply)} chars) to clipboard]\033[0m")
            else:
                print("\033[0;90m[no assistant reply yet to copy]\033[0m")
            continue
        if low in ("/clear", "/reset"):
            messages = [{"role": "system", "content": system_prompt}] if system_prompt else []
            print("\033[0;90m[context cleared]\033[0m")
            continue
        if low == "/think":
            think = not think
            print(f"\033[0;90m[think={'on' if think else 'off'}]\033[0m")
            continue

        messages.append({"role": "user", "content": user_text})
        try:
            reply, active_url = stream_chat_turn(
                active_url,
                model,
                messages,
                token=token,
                think=think,
            )
            if reply:
                last_reply = reply
                messages.append({"role": "assistant", "content": reply})
            else:
                messages.pop()
        except KeyboardInterrupt:
            messages.pop()
            sys.stdout.write("\n\033[0;90m[cancelled]\033[0m\n")
            sys.stdout.flush()
        except urllib.error.HTTPError as exc:
            messages.pop()
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="replace")[:200]
            except Exception:
                pass
            print(f"\033[1;31m[HTTP {exc.code}]\033[0m {detail or exc.reason}")
        except Exception as exc:
            messages.pop()
            print(f"\033[1;31m[error]\033[0m {exc}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Single-turn qwen3:8b terminal helper for Gadget.")
    parser.add_argument("--url", default="", help="Override chat endpoint URL")
    parser.add_argument("--model", default="", help="Override Ollama model (default: qwen3:8b)")
    parser.add_argument("--think", action="store_true", help="Enable Qwen3 thinking trace")
    parser.add_argument("--repl", action="store_true", help="Stay in multi-turn REPL instead of returning after 1 message")
    parser.add_argument("--once", default="", help="Send a prompt from CLI arg and exit")
    args = parser.parse_args(argv)

    cfg_url, cfg_model, token, system_prompt = resolve_chat_config()
    url = args.url.strip() or cfg_url
    model = args.model.strip() or cfg_model

    if args.once:
        msgs: list[dict[str, str]] = []
        if system_prompt:
            msgs.append({"role": "system", "content": system_prompt})
        msgs.append({"role": "user", "content": args.once})
        stream_chat_turn(url, model, msgs, token=token, think=args.think)
        return 0

    if args.repl:
        return run_repl(url=url, model=model, token=token, system_prompt=system_prompt, think=args.think)

    return run_single_turn(url=url, model=model, token=token, system_prompt=system_prompt, think=args.think)


if __name__ == "__main__":
    raise SystemExit(main())
