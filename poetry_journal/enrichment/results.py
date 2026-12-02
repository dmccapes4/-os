"""Build the graph overlay, evaluate the fixed benchmark and export GraphML."""

import hashlib
import copy
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError
from contracts import ROUTES, STAGES, ground
from validation import POLICY_SHA256, validated

HERE = Path(__file__).resolve().parent
KINDS = {
    "credits_author": "person",
    "credits_editor": "person",
    "names_work": "work",
    "mentions_person": "person",
    "mentions_place": "place",
    "mentions_date": "date",
    "mentions_subject": "subject",
}
READINGS = {
    "song": ("song_reading", "examines_song"),
    "vulgar": ("vulgar_reading", "examines_vulgar_usage"),
    "french_german": ("language_reading", "decodes_language"),
}


def uid(prefix, *values):
    raw = json.dumps(values, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return prefix + hashlib.sha256(raw).hexdigest()[:32]


def overlay(pages, state):
    nodes, edges, boundaries = {}, {}, {}
    jobs = state["jobs"]

    def node(n, node_kind, label, **attrs):
        if n not in nodes:
            nodes[n] = {"id": n, "kind": node_kind, "label": label, "attributes": attrs}
        return n

    def span(page, s):
        return {
            "doc": page["doc"],
            "text_sha256": page["text_sha256"],
            **{k: s[k] for k in ("line", "start_byte", "end_byte", "anchor")},
        }

    def edge(a, b, relation, role, status, evidence):
        key = uid("z", a, b, relation, role, evidence)
        edges[key] = {
            "id": key,
            "from": a,
            "to": b,
            "relation": relation,
            "role": role,
            "status": status,
            "evidence": evidence,
        }

    for p in pages:
        key = p["key"]
        attrs = {
            "document_id": p["doc"],
            "text_sha256": p["text_sha256"],
            "space": p.get("space", "benchmark"),
        }
        if "label" in p:
            attrs.update(native_label=p["label"], photo_sha256=p["source_sha256"])
        page_id = node("n" + p["doc"], "page", key, **attrs)
        for mention in jobs["ingestion/" + key]["result"]["mentions"]:
            term, rel = mention["anchor"], mention["relation"]
            kind = KINDS[rel]
            target = node(
                uid("e", kind, unicodedata.normalize("NFC", term).casefold()), "mention", term, type=kind
            )
            printed = mention.get("origin") == "printed_credit"
            edge(page_id, target, rel, "source" if printed else "ingestion", "proposed", [span(p, mention)])
        mark = p.get("review")
        if mark:
            n = mark["line"]
            text = p["lines"][n - 1].strip()
            evidence = ground(p, text, n)
            target = node(
                uid("o", p["doc"], n),
                "ocr_review",
                mark["location"],
                line=n,
                location=mark["location"],
                status="open",
            )
            edge(page_id, target, "requires_operator_reading", "source", "open", [span(p, evidence)])
        for role, (kind, rel) in READINGS.items():
            for reading in jobs.get(role + "/" + key, {}).get("result", []):
                cue = reading["evidence"]
                extra = [span(p, reading[k]) for k in ("title_evidence", "artist_evidence") if k in reading]
                fields = {k: v for k, v in reading.items() if k != "evidence" and not k.endswith("_evidence")}
                target = node(
                    uid("a", p["doc"], p["text_sha256"], role, cue["start_byte"], cue["end_byte"]),
                    kind,
                    cue["anchor"],
                    **fields,
                )
                status = {"supported": "proposed", "review": "open", "dismissed": "dismissed"}[
                    reading["status"]
                ]
                edge(page_id, target, rel, role, status, [span(p, cue), *extra])
                if (
                    role == "french_german"
                    and reading["status"] == "supported"
                    and reading["language"] in ("French", "German")
                ):
                    boundaries.setdefault(key, []).append((target, reading, span(p, cue)))
    for left, right in zip(pages, pages[1:]):
        for a, first, sa in boundaries.get(left["key"], []):
            if left["raw"][sa["end_byte"] :].strip() or sa["anchor"].rstrip().endswith((".", "?", "!")):
                continue
            for b, second, sb in boundaries.get(right["key"], []):
                if not right["raw"][: sb["start_byte"]].strip() and first["language"] == second["language"]:
                    edge(a, b, "possible_continuation", "adjacency", "proposed", [sa, sb])
    return {
        "schema_version": 1,
        "run": state["run"],
        "source_snapshot_sha256": state["signature"]["snapshot_sha256"],
        "model_digests": {r: m["digest"] for r, m in state["signature"]["models"]["roles"].items()},
        "nodes": list(nodes.values()),
        "edges": list(edges.values()),
    }


def validate_graph(graph, pages):
    schema = json.loads((HERE / "graph.schema.json").read_bytes())
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(graph)
    sources = {p["doc"]: p for p in pages}
    nodes = {n["id"]: n for n in graph["nodes"]}

    def check(ok, msg):
        if not ok:
            raise ValueError(msg)

    check(len(nodes) == len(graph["nodes"]), "Duplicate graph node")
    check(len({e["id"] for e in graph["edges"]}) == len(graph["edges"]), "Duplicate graph edge")
    check(
        sum(n["kind"] == "ocr_review" for n in nodes.values()) == sum(bool(p.get("review")) for p in pages),
        "Open readings differ from source",
    )
    targets = {
        **{rel: "mention" for rel in KINDS},
        **{rel: kind for kind, rel in READINGS.values()},
        "requires_operator_reading": "ocr_review",
        "possible_continuation": "language_reading",
    }
    for edge in graph["edges"]:
        check(edge["from"] in nodes and edge["to"] in nodes, "Dangling endpoint")
        a, b = nodes[edge["from"]], nodes[edge["to"]]
        rel = edge["relation"]
        check(b["kind"] == targets[rel], "Edge target kind differs from relation")
        if rel == "possible_continuation":
            check(
                a["kind"] == "language_reading" and len({x["doc"] for x in edge["evidence"]}) == 2,
                "Continuation needs two sourced readings",
            )
        else:
            check(
                a["kind"] == "page"
                and all(e["doc"] == a["attributes"]["document_id"] for e in edge["evidence"]),
                "Evidence names a different page",
            )
        for ev in edge["evidence"]:
            p = sources[ev["doc"]]
            start, end = ev["start_byte"], ev["end_byte"]
            check(
                p["text_sha256"] == ev["text_sha256"] and p["raw"][start:end] == ev["anchor"].encode(),
                "Evidence hash or bytes differ",
            )
            n = ev["line"] - 1
            check(
                0 <= n < len(p["lines"])
                and p["offsets"][n] <= start < end <= p["offsets"][n] + len(p["lines"][n].encode()),
                "Evidence outside source line",
            )


def plain(s):
    return re.sub(
        r"[^\w]+",
        " ",
        unicodedata.normalize("NFC", s).casefold().replace("i'm", "i am").replace("i’m", "i am"),
    ).strip()


def negative_controls(graph, pages):
    controls = {
        "dangling target": lambda g: g["edges"][0].update(to="missing-document"),
        "duplicate identity": lambda g: g["nodes"].append(g["nodes"][0]),
        "bad byte range": lambda g: g["edges"][0]["evidence"][0].update(end_byte=999999),
        "wrong source hash": lambda g: g["edges"][0]["evidence"][0].update(text_sha256="0" * 64),
        "unknown edge type": lambda g: g["edges"][0].update(relation="invented_relation"),
    }
    for name, mutate in controls.items():
        broken = copy.deepcopy(graph)
        mutate(broken)
        try:
            validate_graph(broken, pages)
        except (ValueError, ValidationError):
            continue
        raise ValueError("Schema admitted invalid control: " + name)
    return list(controls)


def benchmark(cases, jobs, graph):
    checks, counts = [], {route: Counter() for route in ROUTES}

    def record(case, test, ok, expected, observed):
        checks.append(dict(case=case, check=test, passed=bool(ok), expected=expected, observed=observed))

    for c in cases:
        k = c["id"]
        for role in ROUTES:
            expected = role in c["routes"]
            present = bool(jobs["router/" + k]["result"][role])
            counts[role][
                "tp" if expected and present else "fp" if present else "fn" if expected else "tn"
            ] += 1
            record(k, "route/" + role, expected == present, expected, present)
            if role not in c:
                continue
            wanted = c[role]
            readings = jobs.get(role + "/" + k, {}).get("result", [])
            actual = []
            for reading in readings:
                row = {f: reading["evidence"]["anchor"] if f == "anchor" else reading.get(f) for f in wanted}
                row["status"] = reading["status"]
                actual.append(row)

            def same(row):
                return row["status"] == "supported" and all(
                    plain(str(row[f])) == plain(v) for f, v in wanted.items()
                )

            record(
                k,
                "decode/" + role,
                any(same(row) for row in actual),
                dict(wanted, status="supported"),
                actual,
            )
        for rel, term in c.get("credits", {}).items():
            nodes = {n["id"]: n["label"] for n in graph["nodes"]}
            matches = [
                nodes[e["to"]]
                for e in graph["edges"]
                if e["from"] == "nfixture-" + k and e["relation"] == rel
            ]
            record(k, rel, term in matches, term, matches)
    links = [e for e in graph["edges"] if e["relation"] == "possible_continuation"]
    found = [[ev["doc"] for ev in e["evidence"]] for e in links]
    pair = ["fixture-german-start", "fixture-german-end"]
    record("german-boundary", "line-evidence", pair in found, pair, found)
    return {
        "fixtures": len(cases),
        "passed": sum(c["passed"] for c in checks),
        "total": len(checks),
        "route_confusion": {r: {k: n[k] for k in ("tp", "tn", "fp", "fn")} for r, n in counts.items()},
        "checks": checks,
    }


def graphml(snapshot, overlay_graph, dest):
    source = json.loads(snapshot.read_bytes())
    ns = "http://graphml.graphdrawing.org/xmlns"
    ET.register_namespace("", ns)

    def tag(k):
        return "{" + ns + "}" + k

    root = ET.Element(tag("graphml"))
    fields = {
        "node": ["name", "space", "label", "kind", "address_hex", "content_sha256", "attributes"],
        "edge": ["relation", "field", "role", "status", "evidence"],
    }
    for owner, field_list in fields.items():
        for f in field_list:
            ET.SubElement(root, tag("key"), {"id": f, "for": owner, "attr.name": f, "attr.type": "string"})
    g = ET.SubElement(root, tag("graph"), id="kyrios", edgedefault="directed")

    def data(el, attrs):
        for k, v in attrs.items():
            ET.SubElement(el, tag("data"), key=k).text = (
                v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
            )

    def edge(a, b, attrs):
        data(ET.SubElement(g, tag("edge"), source=a, target=b), attrs)

    native, spacedocs = {}, {}
    for s, content in source["spaces"].items():
        for label, doc in content["documents"].items():
            e = doc["entry"]
            ident = "n" + e["doc"]
            native[s, label] = ident
            if e["kind"] == "space":
                spacedocs[e["name"]] = ident
            data(
                ET.SubElement(g, tag("node"), id=ident),
                dict(
                    name=e["name"],
                    space=s,
                    label=label,
                    kind=e["kind"],
                    address_hex=e["address"],
                    content_sha256=doc["content_sha256"],
                ),
            )
    for (s, label), n in native.items():
        edge(spacedocs[s], n, {"relation": "space membership", "field": label})
    journal = source["journal"]
    for r in journal["references"]:
        edge(
            native[r.get("from_space", journal["space"]), r["from"]],
            native[r.get("to_space", journal["space"]), r["to"]],
            {"relation": "document reference", "field": r["field"]},
        )
    for n in overlay_graph["nodes"]:
        if n["kind"] != "page":
            data(
                ET.SubElement(g, tag("node"), id=n["id"]),
                dict(name=n["label"], kind=n["kind"], attributes=n["attributes"]),
            )
    for e in overlay_graph["edges"]:
        edge(e["from"], e["to"], {k: e[k] for k in ("relation", "role", "status", "evidence")})
    ET.indent(root)
    tmp = dest.with_suffix(".tmp")
    ET.ElementTree(root).write(tmp, encoding="utf-8", xml_declaration=True)
    merged = ET.parse(tmp)
    ids = {n.get("id") for n in merged.iter(tag("node"))}
    endpoints = [(e.get("source"), e.get("target")) for e in merged.iter(tag("edge"))]
    if len(ids) != len(g.findall(tag("node"))) or any(a not in ids or b not in ids for a, b in endpoints):
        raise ValueError("Invalid merged GraphML identities or endpoints")
    tmp.replace(dest)
    return {"nodes": len(ids), "edges": len(endpoints)}


def journal_checks(pages, jobs, graph):
    by_key = {p["key"]: p for p in pages}
    checks = []
    # These are independently specified readings of the attested sample, used only
    # in scoring. A new corpus can run without inheriting this journal's test cases.
    for key, line, word, glosses in (
        ("IMG_1725", 29, "Ich bin", {"i am"}),
        ("IMG_1726", 1, "müde", {"tired", "weary", "sleepy"}),
    ):
        p = by_key.get(key)
        if not p or len(p["lines"]) < line or word not in p["lines"][line - 1]:
            continue
        seen = jobs.get("french_german/" + key, {}).get("result", [])
        ok = any(
            r["status"] == "supported"
            and r["language"] == "German"
            and r["evidence"]["line"] == line
            and plain(r["translation"]) in glosses
            for r in seen
        )
        checks.append({"page": key, "check": "German fragment", "passed": ok})
    for key, n, artist in (("IMG_1730", 16, "Bruce Springsteen"), ("IMG_1731", 20, "Cat Stevens")):
        p = by_key.get(key)
        if not p or len(p["lines"]) < n or artist not in p["lines"][n - 1]:
            continue
        seen = jobs.get("song/" + key, {}).get("result", [])
        ok = any(
            r["status"] == "supported"
            and r["kind"] == "omitted_quotation"
            and r["artist"] == artist
            and r["title"] == ""
            and r.get("artist_evidence", {}).get("line") == n
            for r in seen
        )
        checks.append({"page": key, "check": "Printed attribution and unnamed song", "passed": ok})
    if {"IMG_1725", "IMG_1726"}.issubset(by_key):
        pair = [by_key[k]["doc"] for k in ("IMG_1725", "IMG_1726")]
        checks.append(
            {
                "page": "IMG_1725 + IMG_1726",
                "check": "Possible continuation spans both pages",
                "passed": any(
                    e["relation"] == "possible_continuation" and [s["doc"] for s in e["evidence"]] == pair
                    for e in graph["edges"]
                ),
            }
        )
    return checks


def finish(snapshot, pages, golden, folder, state):
    from run import save

    groups = {k: [p for p in pages if p["group"] == k] for k in ("journal", "benchmark")}
    sources = {p["key"]: p for p in pages}
    jobs, rejected = {}, []
    for key, job in state["jobs"].items():
        result, issues = validated(job["stage"], sources[job["page"]], job["result"])
        jobs[key] = dict(job, result=result)
        rejected.extend(issues)
    checked = dict(state, jobs=jobs)
    graphs = {k: overlay(pg, checked) for k, pg in groups.items()}
    for k, pg in groups.items():
        validate_graph(graphs[k], pg)
    expected = [
        stage + "/" + p["key"]
        for stage in STAGES
        for p in pages
        if stage in ("ingestion", "router") or jobs["router/" + p["key"]]["result"][stage]
    ]
    if list(jobs) != expected:
        raise ValueError("Page calls do not match the ordered stage schedule")
    report = benchmark(golden, jobs, graphs["benchmark"])
    report.update(
        run=state["run"],
        graph_schema="passed",
        stage_order=list(STAGES),
        schema_sha256=hashlib.sha256((HERE / "graph.schema.json").read_bytes()).hexdigest(),
        scorer_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        admission_policy_sha256=POLICY_SHA256,
        rejected_bibliographic_fields=rejected,
        invalid_cases_rejected=negative_controls(graphs["benchmark"], groups["benchmark"]),
        journal_spot_checks=journal_checks(groups["journal"], jobs, graphs["journal"]),
        journal_graph={
            "nodes": len(graphs["journal"]["nodes"]),
            "edges": len(graphs["journal"]["edges"]),
            "open_source_readings": sum(bool(p.get("review")) for p in groups["journal"]),
        },
        journal_calls={
            r: sum(j["stage"] == r and j["group"] == "journal" for j in jobs.values()) for r in STAGES
        },
    )
    save(folder / "enrichment.json", graphs["journal"])
    report["graphml"] = graphml(snapshot, graphs["journal"], folder / "enriched.graphml")
    save(folder / "benchmark-results.json", report)
    spot = sum(c["passed"] for c in report["journal_spot_checks"])
    print(
        f"Benchmark {report['passed']}/{report['total']}. Journal spot checks {spot}/{len(report['journal_spot_checks'])}. Schema and evidence checks passed.",
        flush=True,
    )
    return report
