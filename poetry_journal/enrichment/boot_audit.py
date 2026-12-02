"""Read a consistent native graph cut and prove the upload barriers from create traces."""

import json
from collections import Counter

from contracts import STAGES
from ports import digest, payload
from results import graphml
from run import require, save, utc
from validation import validated


def capture(bridge, state):
    record = bridge.send(b"7038 record")
    lines = record.splitlines()
    require(json.loads(lines[0])["schema"] == "kyrios-record-v0.0.1", "Invalid native record")
    actions, boot = {}, None
    for i, line in enumerate(lines[1:], 1):
        row = json.loads(line)
        require(int(row["at"], 16) == i and (i == 1 or row["prev"] == digest(lines[i-1])),
                f"Broken record chain at {i:x}")
        require(row.get("what") != "rho", f"Unexpected rho event at {i:x}")
        if row.get("kind") == "action" and row.get("result") == "done":
            if row["what"] == "create":
                require(row["doc"] not in actions, "Duplicate native create")
                actions[row["doc"]] = row
            elif row["what"] == "boot" and row.get("who") == "system" and boot is None:
                boot = digest(line)
    require(boot == state["boot"], "Kyrios rebooted during ingestion")
    spaces = {}
    for space in ["kyrios", "onyx", bridge.source, *(s for s, _ in bridge.ports.values())]:
        raw = bridge.send(f"7038 table {space}".encode())
        rows = json.loads(raw)
        require(rows.pop("schema") == "kyrios-addresses-v0.0.1", "Invalid table for " + space)
        docs = {}
        for label, row in rows.items():
            size = int(row["length"], 16)
            data = record if row["kind"] == "record" else bridge.read(space, label, size)
            sha = digest(data)
            require(len(data) == size and row.get("hash", sha) == sha, "Bad document at " + space + "/" + label)
            if row["kind"] == "file":
                act = actions[row["doc"]]
                require(act["at"] == row["made"] and act["space"] == space and act["label"] == label,
                        "Document creation trace disagrees with its address")
            docs[label] = dict(entry=row, content_sha256=sha, content_utf8=data.decode())
        spaces[space] = dict(address_table_utf8=raw.decode(), address_table_sha256=digest(raw), documents=docs)
    require(bridge.send(b"7038 record") == record, "Graph changed during export. Retry the readback")
    cut = dict(trace_at_hex=f"{len(lines)-1:x}", trace_count=len(lines)-1,
               last_trace_sha256=digest(lines[-1]), record_sha256=digest(record))
    return dict(transport=bridge.mode, captured_utc=utc(), boot=boot, audit_port=7038,
                cut=cut, spaces=spaces), actions


def export_boot(bridge, pages, state, graph, spots, folder):
    snap, actions = capture(bridge, state)
    sr = bridge.source
    spaces = snap["spaces"]
    docs = spaces[sr]["documents"]
    ids = {doc["entry"]["doc"]: (s, l) for s, block in spaces.items() for l, doc in block["documents"].items()}
    require(len(ids) == sum(len(s["documents"]) for s in spaces.values()), "Duplicate native document ID")
    references = []

    def link(origin, field, target):
        a, b = origin
        c, d = target
        require(d in spaces[c]["documents"], f"Dangling {field} at {a}/{b}")
        references.append(dict(from_space=a, to_space=c, field=field, **{"from": b, "to": d}))

    def read(ref):
        s, l = ref
        return json.loads(spaces[s]["documents"][l]["content_utf8"])

    def at(doc):
        return int(actions[doc]["at"], 16)

    catalog = bridge.catalogs[sr]["poetry-journal/index"][0]
    index = read((sr, catalog))
    review = index["overstrike_review_label"]
    link((sr, catalog), "overstrike_review_label", (sr, review))
    for case in read((sr, review))["cases"]:
        link((sr, review), "cases[].page_label", (sr, case["page_label"]))
    jobs = state["jobs"]
    expected = [(s, p["key"]) for s in STAGES for p in pages
                if s in ("ingestion", "router") or jobs["router/" + p["key"]]["result"][s]]
    require([(e["role"], e["page"]) for e in bridge.events] == expected, "Calls differ from routed schedule")
    events = {(e["role"], e["page"]): e for e in bridge.events}
    audit_pages, last_gate, previous_result = [], 0, None
    require([x["page_label"] for x in index["pages"]] == [p["label"] for p in pages], "Wrong catalog order")
    for p, item in zip(pages, index["pages"]):
        name, label = p["key"], item["page_label"]
        page_ref = (sr, label)
        link((sr, catalog), "pages[].page_label", page_ref)
        manifest = read(page_ref)
        parts = manifest["text_labels"]
        for part in parts:
            link(page_ref, "text_labels[]", (sr, part))
        text = b"".join(docs[l]["content_utf8"].encode() for l in parts)
        require(text == p["raw"] and digest(text) == manifest["text_sha256"] == p["text_sha256"] and
                manifest["source_sha256"] == p["source_sha256"], "Changed OCR source at " + name)
        times = [at(docs[l]["entry"]["doc"]) for l in parts]
        for l in [*parts, label]:
            require(actions[docs[l]["entry"]["doc"]].get("after") == previous_result,
                    "Source write lacks the preceding page's native receipt at " + name)
        page_at = at(p["doc"])
        event = events["ingestion", name]
        call, gate = at(event["call_doc"]), at(event["result_doc"])
        require(last_gate < times[0] and times == sorted(set(times)) and times[-1] < page_at < call < gate,
                "Ingestion barrier violated at " + name)
        audit_pages.append(dict(page=name, source_label=label, first_text_at=times[0], page_at=page_at,
                                ingestion_call_at=call, ingestion_result_at=gate))
        last_gate = gate
        previous_result = event["result_doc"]

    require(last_gate < at(docs[review]["entry"]["doc"]) < at(docs[catalog]["entry"]["doc"]),
            "Collection was published before the last page completed ingestion")
    last_gate = 0
    by_key = {p["key"]: p for p in pages}
    for (role, key), e in events.items():
        p = by_key[key]
        source_ref, call_ref, result_ref = ids[p["doc"]], ids[e["call_doc"]], ids[e["result_doc"]]
        req, result = read(call_ref), read(result_ref)
        require(last_gate < at(e["call_doc"]) < at(e["result_doc"]), "Role ordering failed at " + key)
        last_gate = at(e["result_doc"])
        require(req["page"] == p["doc"] and (req["source_space"], req["source_label"]) == source_ref and
                req["text_sha256"] == p["text_sha256"] and result["call"] == e["call_doc"] and
                req["model"] == state["signature"]["models"]["roles"][role]["digest"] and
                req["role"] == role and req["run"] == state["run"], "Call identity mismatch")
        link(call_ref, "page", source_ref)
        link(result_ref, "call", call_ref)
        if role != "ingestion":
            parent = "ingestion" if role == "router" else "router"
            require(req["parent_result"] == events[parent, key]["result_doc"], "Wrong upstream receipt")
            link(call_ref, "parent_result", ids[req["parent_result"]])
        if role not in ("ingestion", "router"):
            require(req["cues_sha256"] == digest(payload(jobs["router/" + key]["result"][role])),
                    "Wrong router cues for " + key)
        if "previous_fragment" in req:
            require(req["previous_fragment"] == p["language_context"], "Wrong preceding OCR fragment")
            link(call_ref, "previous_fragment.doc", ids[req["previous_fragment"]["doc"]])
        content = bytearray()
        for part in result["parts"]:
            link(result_ref, "parts[]", (result_ref[0], part))
            content.extend(spaces[result_ref[0]]["documents"][part]["content_utf8"].encode())
        known, _ = validated(role, p, jobs[role + "/" + key]["result"])
        require(bytes(content) == payload(known) and len(content) == result["bytes"] and
                digest(content) == result["sha256"] == e["result_sha256"], "Result digest mismatch")
    snap["journal"] = dict(space=sr, catalog_label=catalog, overstrike_review_label=review, references=references)
    save(folder / "graph.json", snap)
    merged = graphml(folder / "graph.json", graph, folder / "enriched.graphml")
    report = dict(bridge.receipt(), run=state["run"], boot=state["boot"], cut=snap["cut"],
                  rho_clock="off", rho_events=0, pages=audit_pages, journal_spot_checks=spots,
                  role_calls=dict(Counter(e["role"] for e in bridge.events)),
                  overlay_nodes=len(graph["nodes"]), overlay_edges=len(graph["edges"]), graphml=merged)
    save(folder / "boot-receipt.json", report)
    return report
