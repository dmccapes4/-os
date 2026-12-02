"""Upload one OCR page per committed ingestion result on a running kyrios boot."""

import argparse
import fcntl
import json
import os
import sys
from pathlib import Path

from contracts import STAGES
from lexicon import verify as verify_lexicons
from ports import ToolPorts, digest, payload
from results import journal_checks, overlay, validate_graph
from run import HERE, infer, models, require, save, source, utc
from validation import POLICY_SHA256, validated

sys.path.insert(0, str(HERE.parent))
from load_kyrios import PREFIX, SPACE, documents

SNAPSHOT = HERE.parent / "exports/20261127T012143Z/graph.json"


def source_document(page):
    return dict(key=page["key"], text=page["raw"], image=page["image"],
                image_sha256=page["source_sha256"],
                **({"mark": page["review"]} if page["review"] else {}))


def boot_identity(send):
    for raw in send(b"7038 record 1").splitlines():
        event = json.loads(raw)
        if event.get("what") == "boot" and event.get("who") == "system" and event.get("result") == "done":
            return digest(raw)
    raise ValueError("Missing standalone boot trace")


def require_ordered_prefix(bridge, pages, run):
    """Refuse a preloaded or out-of-order graph before adding any page or call."""
    existing = bridge.catalogs[bridge.source]
    ingestion, _ = bridge.ports["ingestion"]
    results = bridge.catalogs[ingestion]
    for prev, page in zip(pages, pages[1:]):
        name = f"{PREFIX}/{page['key']}"
        parts = [row for key, (_, row) in existing.items() if key == name or key.startswith(name + "/text/")]
        if parts:
            gate = f"result/{run}.{POLICY_SHA256[:12]}/{prev['key']}"
            require(gate in results and int(results[gate][1]["made"], 16) <
                    min(int(r["made"], 16) for r in parts),
                    f"{page['key']} was uploaded before {prev['key']} had an ingestion receipt")


def run_pages(bridge, pages, state, folder, inference=infer):
    jobs, run = state["jobs"], state["run"]
    labels = {}
    by_name = {f"{PREFIX}/{p['key']}": p for p in pages}
    require(bridge.source == SPACE, "The journal is in a different source space")
    require_ordered_prefix(bridge, pages, run)

    def dispatch(stage, p, cues):
        key = stage + "/" + p["key"]
        model = state["signature"]["models"]["roles"][stage]
        ticket = bridge.submit(stage, p, run, model, cues)
        if key not in jobs:
            jobs[key] = inference(stage, p, cues, model)
            save(folder / "jobs.json", state)
        job = jobs[key]
        require((job["stage"], job["page"], job["doc"], job["text_sha256"], job["model_digest"]) ==
                (stage, p["key"], p["doc"], p["text_sha256"], model["digest"]),
                f"Checkpoint differs at {key}")
        bridge.complete(stage, p, ticket, job["result"])

    # The source generator needs each native label to construct the next manifest.
    # It does not yield the next page until this one's dispatch and readback return.
    previous_result = None
    for name, raw in documents([source_document(p) for p in pages], labels, part_limit=928):
        label, doc = bridge.put(bridge.source, 7037, name, raw, after=previous_result)
        labels[name] = label
        if name in by_name:
            p = by_name[name]
            require(doc == p["doc"], f"Native source identity differs at {name}")
            p["label"] = label
            dispatch("ingestion", p, [])
            previous_result = bridge.results["ingestion", p["key"]]
            print(f"{p['key']} · ingestion committed", flush=True)

    for stage in STAGES[1:]:
        for p in pages:
            cues = [] if stage == "router" else jobs["router/" + p["key"]]["result"][stage]
            if stage == "router" or cues:
                dispatch(stage, p, cues)
        print(f"{stage} pass committed", flush=True)


def process(snapshot, mode, root, *, transport=None):
    pages, _ = source(snapshot)
    pages = [p for p in pages if p["group"] == "journal"]
    require(pages, "The journal catalog is empty")
    signature = {
        "snapshot_sha256": digest(snapshot.read_bytes()), "models": models(),
        "policy_sha256": POLICY_SHA256, "lexicons": verify_lexicons(),
        "implementation": {name: digest((HERE / name).read_bytes()) for name in
                           ("run.py", "contracts.py", "lexicon.py", "boot_ingest.py", "ports.py",
                            "boot_audit.py", "results.py", "graph.schema.json", "../load_kyrios.py")},
    }
    run = digest(payload(signature))[:16]
    bridge = ToolPorts(snapshot, mode, sequential=True, transport=transport)
    boot = boot_identity(bridge.send)
    folder = root / mode / boot[:16] / run
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    handle = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        checkpoint = folder / "jobs.json"
        if checkpoint.exists():
            state = json.loads(checkpoint.read_bytes())
            require((state["run"], state["boot"], state["signature"]) == (run, boot, signature),
                    "Checkpoint belongs to another boot or model run")
        else:
            state = dict(run=run, boot=boot, signature=signature, started_utc=utc(), jobs={})
            save(checkpoint, state)
        run_pages(bridge, pages, state, folder)
        report = finish_boot(bridge, pages, folder, state)
        print(f"{len(report['pages'])} pages · {len(bridge.events)} calls · {folder}", flush=True)
        return folder
    finally:
        os.close(handle)


def finish_boot(bridge, pages, folder, state):
    from boot_audit import export_boot

    by_key = {p["key"]: p for p in pages}
    checked = {}
    for key, job in state["jobs"].items():
        result, _ = validated(job["stage"], by_key[job["page"]], job["result"])
        checked[key] = dict(job, result=result)
    graph = overlay(pages, dict(state, jobs=checked))
    validate_graph(graph, pages)
    spots = journal_checks(pages, checked, graph)
    save(folder / "enrichment.json", graph)
    report = export_boot(bridge, pages, state, graph, spots, folder)
    require(all(c["passed"] for c in spots), "A journal acceptance check failed. See boot-receipt.json")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transport", choices=("host", "ssh"), default="host")
    parser.add_argument("--snapshot", type=Path, default=SNAPSHOT)
    parser.add_argument("--output", type=Path, default=HERE / "boot-runs")
    a = parser.parse_args()
    process(a.snapshot, a.transport, a.output)
