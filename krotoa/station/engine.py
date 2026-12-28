"""Local inference, the MakefileBook catalog and copy-only script proposals."""
from pathlib import Path
import hashlib
import http.client
import json
import os
import re
import shlex
import subprocess
import tempfile
import unicodedata

BOOK = Path(__file__).resolve().parent
WORK = Path(os.environ.get("KROTOA_WORK", Path.home() / "work")).resolve()
DEV = (BOOK / "arch/inputs.sh").is_file()
MODELS = Path(os.environ.get("KROTOA_MODELS", BOOK.parent / "artifacts/offline-ai" if DEV
                             else "/var/lib/krotoa/models"))
if DEV:
    BIN = BOOK.parent / "build/station"
    os.environ["PATH"] = f"{BIN}/whisper-host/bin:{BIN}/llama-host/bin:" + os.environ["PATH"]
MODEL = "Qwen3-1.7B-Q4_K_M.gguf"
WHISPER = MODELS / "ggml-base.en-q5_1.bin"
PORT = int(os.environ.get("KROTOA_PORT", "18086"))
CTX = 4096
SYSTEM = (BOOK / "Modelfile").read_text().split('"""')[1].strip()


def catalog():
    entries = {}
    for chapter in sorted((BOOK / "mk").glob("[0-9][0-9]-*.mk")):
        for line in chapter.read_text().splitlines():
            match = re.fullmatch(r"(\w+): .*?## (auto|review) \| (.+)", line)
            if match:
                name, policy, title = match.groups()
                if name in entries:
                    raise ValueError(f"Duplicate tool {name}")
                entries[name] = (policy, title)
    return entries


def serve():
    model = MODELS / MODEL
    if not model.is_file():
        raise ValueError(f"Missing {model}")
    os.execvp("llama-server", ["llama-server", "-m", str(model), "-a", "local-qwen",
                               "--host", "127.0.0.1", "--port", str(PORT),
                               "-np", "1", "-t", "4", "-c", str(CTX),
                               "--reasoning-budget", "0", "--no-webui",
                               "--no-context-shift", "--no-warmup"])


def import_model():
    with tempfile.TemporaryDirectory() as tmp:
        recipe = Path(tmp) / "Modelfile"
        recipe.write_text((BOOK / "Modelfile").read_text().replace(
            "./" + MODEL, str((MODELS / MODEL).resolve(strict=True))))
        subprocess.run(["ollama", "create", "local-qwen", "-f", str(recipe)],
                       env={**os.environ, "OLLAMA_HOST": "127.0.0.1:11434"}, check=True)


def api(path, data=None, timeout=180):
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=timeout)
    try:
        body = None if data is None else json.dumps(data).encode()
        conn.request("GET" if body is None else "POST", path, body,
                     {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"local-qwen {path} returned HTTP {response.status}")
        return json.loads(response.read())
    except ConnectionRefusedError as exc:
        raise ValueError(f"Local model offline on {PORT}. Start make serve.") from exc
    finally:
        conn.close()


def schema(**fields):
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}


def clean(text):
    # Never let downloaded text, SMS, or model output control the terminal.
    return "".join(c for c in text if c in "\n\t" or unicodedata.category(c)[0] != "C")


def complete(prompt, history=(), shape=None, limit=512, system=SYSTEM):
    if not prompt.strip() or len(prompt) > 24000:
        raise ValueError("Empty or oversized input. Split it before sending.")
    previous = list(history)
    dropped = 0
    while True:
        messages = [{"role": "system", "content": system}, *previous,
                    {"role": "user", "content": prompt + "\n/no_think"}]
        request = {"messages": messages, "chat_template_kwargs": {"enable_thinking": False}}
        template = api("/apply-template", request)["prompt"]
        tokens = len(api("/tokenize", {"content": template, "add_special": True,
                                       "parse_special": True})["tokens"])
        if tokens + limit + 32 <= CTX:
            break
        if not previous:
            raise ValueError(f"Input needs {tokens} tokens, {CTX-limit-32} available. Split the request.")
        previous = previous[2:]
        dropped += 1
    request.update(model="local-qwen", temperature=0.15, max_tokens=limit, stream=False)
    if shape:
        request["response_format"] = {"type": "json_schema",
                                      "json_schema": {"name": "task", "strict": True, "schema": shape}}
    result = api("/v1/chat/completions", request)
    choice = result["choices"][0]
    text = clean(choice["message"]["content"]).strip()
    if not text or choice.get("finish_reason") == "length":
        raise ValueError("Incomplete model reply. Request a shorter answer.")
    used = result["usage"]["total_tokens"]
    if shape:
        value = json.loads(text)
        if not isinstance(value, dict) or value.keys() != shape["properties"].keys():
            raise ValueError("Invalid model result")
        if any(not isinstance(v, str) or clean(v) != v for v in value.values()):
            raise ValueError("Invalid text from model")
    else:
        value = text
    return value, {"tokens": used, "dropped": dropped}


def plan(text):
    if not text.strip():
        raise ValueError("Enter a request first")
    tools = catalog()
    # A literal make request needs no inference or argument parsing.
    literal = re.fullmatch(r"(?:make )?([a-z][a-z0-9_]*)[.!]?", text.strip().lower())
    if literal and literal[1] in tools:
        return {"tool": literal[1], "tokens": 0, "dropped": 0}
    names = [*tools, "chat"]
    summary = "\n".join(f"{k}: {v[1]}" for k, v in tools.items())
    router = ('Choose one matching tool by meaning. Return JSON with the tool name. '
              'For conversation, unclear requests or no matching tool choose chat. '
              '"How much disk space?" -> storage. "Send a text" -> sms. "Battery level" -> power. '
              '"Dial someone" -> call. "Hello" -> chat. "Mailbox" -> email. '
              '"Voice mail" -> voicemail. "Uptime" -> status.')
    route, stats = complete(f"ROUTE. Choose one action, chat if unclear.\n{summary}\nRequest: {text}",
                            shape=schema(tool={"type": "string", "enum": names}), limit=48,
                            system=router)
    target = route["tool"]
    if target not in names:
        raise ValueError("Unrecognized task")
    return {"tool": target, **stats}


def local_file(name, *, allow_new=False):
    if not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,95}", name):
        raise ValueError("Choose a simple filename inside ~/work")
    path = WORK / name
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("Choose a regular file, no links")
    if not path.exists() and not allow_new:
        raise ValueError(f"Missing {name}")
    return path


def read_text(path):
    with path.open("rb") as file:
        data = file.read(8193)
    if len(data) > 8192 or b"\0" in data:
        raise ValueError("Only text files up to 8 KiB")
    return data.decode()


def script(name, task):
    if not task.strip():
        raise ValueError("Describe the script first")
    path = local_file(name, allow_new=True)
    target = shlex.quote(str(path))
    field = {"type": "string"}
    if not path.exists():
        result, stats = complete(
            f"SCRIPT. Write complete source for a new {name}. No markdown or heredoc wrapper.\n{task}",
            shape=schema(source=field), limit=768)
        body = result["source"].rstrip("\n")
        if not body.strip() or "\x60\x60\x60" in body:
            raise ValueError("Missing or fenced script")
        end = "EOF"
        while end in body.splitlines():
            end += "_"
        # Refuse to clobber a file created between review and paste.
        return f"( set -C\ncat > {target} <<'{end}'\n{body}\n{end}\n)", stats
    source = read_text(path)
    lines = source.splitlines()
    if not lines or len(lines) > 256 or clean(source) != source:
        raise ValueError("Expected 1–256 lines of plain text")
    numbered = {str(i): line for i, line in enumerate(lines, 1)}
    listing = "\n".join(f"{i}: {line}" for i, line in numbered.items())
    result, stats = complete(
        f"Edit the file.\n{listing}\nRequest: {task}\nSelect the line to edit and provide its new contents.",
        system="You edit one line. Return the line number and only the changed line of source code, "
               "without numbers or line breaks.",
        shape=schema(line={"type": "string", "enum": list(numbered)}, replacement=field))
    number = result["line"]
    new = result["replacement"]
    if number not in numbered or "\n" in new or numbered[number] == new:
        raise ValueError("No single-line edit found. Ask for one replacement.")
    replacement = new.replace("\\", "\\\\").replace("&", "\\&").replace("|", "\\|")
    expr = shlex.quote(f"{number}s|^.*$|{replacement}|")
    digest = hashlib.sha256(source.encode()).hexdigest()
    check = shlex.quote(f"{digest}  {path}")
    return (f"echo {check} | sha256sum -c - &&\n"
            f"test ! -e {target}.bak && sed -i.bak -e {expr} -- {target}"), stats
