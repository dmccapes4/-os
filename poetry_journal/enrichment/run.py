#!/usr/bin/env python3
"""Run one batch of local Llama 3.2 enrichment on a verified kyrios export."""

import argparse
import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from jsonschema import Draft202012Validator, ValidationError
from contracts import STAGES, boundary_context, instruction, normalize, response_schema
from lexicon import verify as verify_lexicons

HERE = Path(__file__).resolve().parent
BASE = "llama3.2:3b"
HOST = "http://127.0.0.1:11434"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def save(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as out:
        json.dump(value, out, ensure_ascii=False, indent=2)
        out.write("\n")
    os.replace(out.name, path)


def api(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = Request(HOST + "/api/" + path, data=data, headers={"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=300) as r:
            return json.load(r)
    except HTTPError as e:
        raise RuntimeError(f"Ollama {path} HTTP {e.code}: {e.read(400).decode(errors='replace')}") from None


def models():
    tags = {m["name"]: m["digest"] for m in api("tags")["models"]}
    require(BASE in tags, f"Pull the local base with ollama pull {BASE}")
    cli = shutil.which("ollama") or str(Path.home() / ".local/bin/ollama")
    roles = {}
    for stage in STAGES:
        path = HERE / "modelfiles" / stage / "Modelfile"
        prompt_hash = sha(path.read_bytes())
        tag = f"kyrios-journal-{stage.replace('_','-')}:{sha((tags[BASE]+prompt_hash).encode())[:12]}"
        if tag not in tags:
            subprocess.run(
                [cli, "create", tag, "-f", str(path)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                env=dict(os.environ, OLLAMA_HOST=HOST),
            )
            tags.update({m["name"]: m["digest"] for m in api("tags")["models"]})
        roles[stage] = {"tag": tag, "digest": tags[tag], "modelfile_sha256": prompt_hash}
    return {"base": BASE, "base_digest": tags[BASE], "ollama": api("version")["version"], "roles": roles}


def make_page(key, raw, **fields):
    text = raw.decode("utf-8")
    offsets, offset = [], 0
    for line in raw.splitlines(keepends=True):
        offsets.append(offset)
        offset += len(line)
    lines = text.splitlines()
    require(len(lines) == len(offsets) and lines, f"Invalid source lines: {key}")
    return dict(key=key, raw=raw, lines=lines, offsets=offsets, text_sha256=sha(raw), **fields)


def source(snapshot):
    graph = json.loads(snapshot.read_bytes())
    journal = graph["journal"]
    block = graph["spaces"][journal["space"]]
    table_raw = block["address_table_utf8"].encode()
    require(sha(table_raw) == block["address_table_sha256"], "Address table digest differs")
    table = json.loads(table_raw)

    def read(label):
        doc = block["documents"][label]
        raw = doc["content_utf8"].encode()
        require(
            doc["entry"] == table[label]
            and table[label]["hash"] == sha(raw) == doc["content_sha256"]
            and int(table[label]["length"], 16) == len(raw),
            f"Snapshot mismatch at {label}",
        )
        return raw

    pages = []
    for ref in json.loads(read(journal["catalog_label"]))["pages"]:
        label = ref["page_label"]
        meta = json.loads(read(label))
        raw = b"".join(read(l) for l in meta["text_labels"])
        require(sha(raw) == meta["text_sha256"], f"Page digest differs at {label}")
        pages.append(
            make_page(
                Path(ref["image"]).stem,
                raw,
                group="journal",
                doc=table[label]["doc"],
                label=label,
                space=journal["space"],
                image=ref["image"],
                source_sha256=meta["source_sha256"],
                review=meta.get("overstrike_review"),
            )
        )
    golden = json.loads((HERE / "benchmark.json").read_bytes())
    for case in golden:
        raw = ("\n".join(case["lines"]) + "\n").encode()
        pages.append(make_page(case["id"], raw, group="benchmark", doc="fixture-" + case["id"]))
    require(len({p["key"] for p in pages}) == len(pages), "Duplicate page name")
    boundary_context(pages)
    return pages, golden


def infer(stage, page, cues, model):
    schema = response_schema(stage, page, cues)
    prompt = instruction(stage, page, cues, schema)
    start = utc()
    for attempt in range(2):
        payload = {
            "model": model["tag"],
            "messages": [{"role": "user", "content": prompt}],
            "format": schema,
            "stream": False,
            "keep_alive": "10m",
            "options": {"temperature": 0, "seed": 32, "num_predict": 1000},
        }
        response = api("chat", payload)
        try:
            require(response.get("done") and response.get("done_reason") != "length", "Incomplete generation")
            parsed = json.loads(response["message"]["content"])
            Draft202012Validator(schema).validate(parsed)
            result, issues = normalize(stage, page, parsed, cues)
            return {
                "stage": stage,
                "page": page["key"],
                "group": page["group"],
                "doc": page["doc"],
                "text_sha256": page["text_sha256"],
                "model_digest": model["digest"],
                "started_utc": start,
                "completed_utc": utc(),
                "attempts": attempt + 1,
                "eval_count": response.get("eval_count"),
                "result": result,
                "issues": issues,
                **(
                    {"previous_fragment": page["language_context"]}
                    if stage == "french_german" and page.get("language_context")
                    else {}
                ),
            }
        except (ValueError, KeyError, ValidationError) as exc:
            if attempt:
                raise ValueError(
                    f"{stage}/{page['key']}: invalid model response ({type(exc).__name__})"
                ) from None
            prompt += "\nReturn a compact, complete response that follows the schema. Use empty arrays for absent evidence."


def run(snapshot, port_mode=None):
    pages, golden = source(snapshot)
    model = models()
    signature = {
        "snapshot_sha256": sha(snapshot.read_bytes()),
        "models": model,
        "lexicons": verify_lexicons(),
        "lexicon_code_sha256": sha((HERE / "lexicon.py").read_bytes()),
        "fixture_sha256": sha((HERE / "benchmark.json").read_bytes()),
        "runner_sha256": sha(Path(__file__).read_bytes()),
        "contracts_sha256": sha((HERE / "contracts.py").read_bytes()),
    }
    run_id = sha(json.dumps(signature, sort_keys=True).encode())[:16]
    folder = HERE / "runs" / run_id
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    handle = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        cache = folder / "jobs.json"
        state = (
            json.loads(cache.read_bytes())
            if cache.exists()
            else {"run": run_id, "started_utc": utc(), "signature": signature, "jobs": {}}
        )
        require(state["signature"] == signature, "Checkpoint inputs differ")
        jobs = state["jobs"]
        bridge = None
        if port_mode:
            from ports import ToolPorts

            bridge = ToolPorts(snapshot, port_mode)
        print(
            f"Run {run_id} · {len(pages)-len(golden)} journal pages + {len(golden)} benchmark pages",
            flush=True,
        )
        for stage in STAGES:
            requested, fresh = 0, 0
            for page in pages:
                key = page["key"]
                cues = []
                if stage not in ("ingestion", "router"):
                    cues = jobs["router/" + key]["result"][stage]
                    if not cues:
                        continue
                requested += 1
                job = stage + "/" + key
                ticket = None
                if bridge and page["group"] == "journal":
                    ticket = bridge.submit(stage, page, run_id, model["roles"][stage], cues)
                if job not in jobs:
                    jobs[job] = infer(stage, page, cues, model["roles"][stage])
                    save(cache, state)
                    fresh += 1
                cached = jobs[job]
                require(
                    cached["text_sha256"] == page["text_sha256"]
                    and cached["model_digest"] == model["roles"][stage]["digest"],
                    f"Checkpoint identity differs: {job}",
                )
                if ticket:
                    bridge.complete(stage, page, ticket, cached["result"])
            print(f"{stage}: {requested} completed page calls ({fresh} new)", flush=True)
        from results import finish

        report = finish(snapshot, pages, golden, folder, state)
        if bridge:
            save(folder / ("port-run-" + port_mode + ".json"), bridge.receipt())
        print(folder, flush=True)
        if report["passed"] != report["total"] or any(not c["passed"] for c in report["journal_spot_checks"]):
            raise SystemExit("One or more enrichment acceptance checks failed. See benchmark-results.json.")
    finally:
        os.close(handle)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="kyrios graph.json with a journal catalog")
    parser.add_argument(
        "--ports",
        choices=("host", "ssh"),
        help="Submit calls to the bench kernel or a running kyrios candidate",
    )
    args = parser.parse_args()
    run(args.snapshot.resolve(), args.ports)
