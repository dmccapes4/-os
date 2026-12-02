"""Send page calls through kyrios graph ports. The default transport is the host build."""

import argparse
import ctypes
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from contracts import STAGES
from validation import POLICY_SHA256, validated

HERE = Path(__file__).resolve().parent
KERNEL = HERE.parents[1] / "kyrios"


def payload(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def check(ok, message):
    if not ok:
        raise ValueError(message)


def host_transport():
    libfile = "_build/host/libkyrios-tools.so"
    subprocess.run(["make", "-s", "-C", str(KERNEL), libfile], check=True)
    lib = ctypes.CDLL(str(KERNEL / libfile))
    lib.kyrios_line.argtypes = [ctypes.c_char_p, ctypes.c_uint64]
    lib.host_output.restype = ctypes.c_char_p
    check(lib.kyrios_init() == 1, "Host kernel did not initialize")

    def send(command):
        lib.host_clear()
        lib.kyrios_line(command, len(command))
        return lib.host_output()

    return send


def ssh_transport(command):
    if str(HERE.parent) not in sys.path:
        sys.path.insert(0, str(HERE.parent))
    from load_kyrios import ssh

    return ssh(command.decode())


class ToolPorts:
    def __init__(self, snapshot, mode, *, sequential=False, transport=None):
        self.mode = mode
        self.send = transport or (host_transport() if mode == "host" else ssh_transport)
        graph = json.loads(snapshot.read_bytes())
        self.source = graph["journal"]["space"]
        self.catalogs, self.ports, self.results = {}, {}, {}
        self.created, self.reused = 0, 0
        self.catalogs[self.source] = self.table(self.source)
        assigned = {}
        if sequential:
            system = self.table("kyrios")
            policy_label, policy = system["policy.jsonl"]
            rows = self.read("kyrios", policy_label, int(policy["length"], 16)).splitlines()
            schedules = {s["name"]: s["step"] for s in map(json.loads, rows[1:])}
            check(schedules.get("documents") == {"clock": "off"}, "Sequential boot requires rho off")
            label, row = system["ports.json"]
            ledger = json.loads(self.read("kyrios", label, int(row["length"], 16)))
            assigned = {v["space"]: int(k, 16) for k, v in ledger.items() if k != "schema"}
        else:
            self.load_existing(graph)
        for stage in STAGES:
            name = "tool-" + stage.replace("_", "-")
            if name not in assigned:
                reply = self.send(("7037 open-tool " + name).encode()).splitlines()
                obj = json.loads(reply[-1])
                check(obj.get("space") == name and isinstance(obj.get("port"), int),
                      "Tool registration failed: " + name)
                assigned[name] = obj["port"]
            self.ports[stage] = (name, assigned[name])
            self.catalogs[name] = self.table(name)
        check(len({port for _, port in self.ports.values()}) == len(STAGES), "Port collision")
        self.events = []

    def load_existing(self, graph):
        for label, item in graph["spaces"][self.source]["documents"].items():
            entry, raw = item["entry"], item["content_utf8"].encode()
            if self.mode == "host":
                self.put(self.source, 7037, entry["name"], raw)
        by_label = {label: row for label, row in self.catalogs[self.source].values()}
        source_docs = graph["spaces"][self.source]["documents"]
        index = json.loads(source_docs[graph["journal"]["catalog_label"]]["content_utf8"])
        for ref in index["pages"]:
            source_page = source_docs[ref["page_label"]]
            e = source_page["entry"]
            existing = self.catalogs[self.source].get(e["name"])
            check(existing and existing[1]["doc"] == e["doc"], "Missing source page: " + e["name"])
            label, row = existing
            meta = json.loads(self.read(self.source, label, int(row["length"], 16)))
            expected = json.loads(source_page["content_utf8"])
            raw = b"".join(
                self.read(self.source, l, int(by_label[l]["length"], 16)) for l in meta["text_labels"]
            )
            check(
                digest(raw) == meta["text_sha256"] == expected["text_sha256"]
                and meta["source_sha256"] == expected["source_sha256"],
                "Source graph differs at " + e["name"],
            )
        self.created, self.reused = 0, 0

    def table(self, space):
        native = json.loads(self.send(("7038 table " + space).encode()))
        check(native.pop("schema", None) == "kyrios-addresses-v0.0.1", "Invalid address table: " + space)
        return {row["name"]: (label, row) for label, row in native.items()}

    def read(self, space, label, size):
        reply = self.send(f"7038 read {space} {label}".encode())
        check(len(reply) == size or (len(reply) == size + 1 and reply.endswith(b"\n")), "Audit framing")
        return reply[:size]

    def put(self, space, port, name, raw, *, after=None):
        records = self.catalogs[space]
        if name not in records:
            verb = f"create-after {after}" if after else "create"
            cmd = f"{port} {verb} {name} ".encode() + raw
            check(len(cmd) <= 1024, f"Call envelope exceeds request limit: {name}")
            reply = self.send(cmd).splitlines()
            action = json.loads(reply[-1])
            if action.get("reason") == "name exists":
                records.update(self.table(space))
            else:
                check(
                    action.get("result") == "done" and action.get("name") == name,
                    f"Graph refused {space}/{name}: {action.get('reason')}",
                )
                records[name] = (action["label"], action)
                self.created += 1
        else:
            self.reused += 1
        label, row = records[name]
        check(
            row["hash"] == digest(raw) and int(row["length"], 16) == len(raw),
            "Immutable graph name collision: " + name,
        )
        check(self.read(space, label, len(raw)) == raw, "Port audit readback differs: " + name)
        return label, row["doc"]

    def submit(self, stage, page, run, model, cues):
        space, port = self.ports[stage]
        key = run + "." + POLICY_SHA256[:12] + "/" + page["key"]
        if "call/" + key not in self.catalogs[space]:
            check(
                len(self.catalogs[space]) <= 61,
                "Insufficient slots for a new request, data and result in " + space,
            )
        source_name = "poetry-journal/" + page["key"]
        label, native = self.catalogs[self.source][source_name]
        check(native["doc"] == page["doc"], "Request source identity differs")
        req = {
            "page": page["doc"],
            "source_space": self.source,
            "source_label": label,
            "text_sha256": page["text_sha256"],
            "model": model["digest"],
            "run": run,
            "admission_policy_sha256": POLICY_SHA256,
            "role": stage,
        }
        if stage != "ingestion":
            prev = "ingestion" if stage == "router" else "router"
            req["parent_result"] = self.results[prev, page["key"]]
        if cues:
            req["cues_sha256"] = digest(payload(cues))
        if stage == "french_german" and page.get("language_context"):
            req["previous_fragment"] = page["language_context"]
        _, call = self.put(space, port, "call/" + key, payload(req))
        return key, call

    def complete(self, stage, page, ticket, result):
        key, call = ticket
        space, port = self.ports[stage]
        admitted, _ = validated(stage, page, result)
        raw = payload(admitted)
        names = [f"data/{key}/{i+1}" for i in range((len(raw) + 829) // 830)] + ["result/" + key]
        check(len(set(self.catalogs[space]).union(names)) <= 64, "Insufficient result slots in " + space)
        refs, audit = [], bytearray()
        for i, start in enumerate(range(0, len(raw), 830), 1):
            part = raw[start : start + 830]
            label, _ = self.put(space, port, f"data/{key}/{i}", part)
            refs.append(label)
            audit.extend(self.read(space, label, len(part)))
        check(bytes(audit) == raw, "Incomplete tool result")
        body = {"call": call, "parts": refs, "sha256": digest(raw), "bytes": len(raw)}
        label, doc = self.put(space, port, "result/" + key, payload(body))
        self.results[stage, page["key"]] = doc
        self.events.append(
            {
                "role": stage,
                "page": page["key"],
                "call_doc": call,
                "result_doc": doc,
                "result_label": label,
                "result_sha256": body["sha256"],
            }
        )

    def receipt(self):
        sysdocs = self.table("kyrios")
        lab, row = sysdocs["ports.json"]
        ledger = json.loads(self.read("kyrios", lab, int(row["length"], 16)))
        for space, port in self.ports.values():
            check(ledger[f"{port:x}"]["space"] == space, "Missing native port assignment")
        return {
            "transport": self.mode,
            "admission_policy_sha256": POLICY_SHA256,
            "ports": {k: {"space": s, "port": p} for k, (s, p) in self.ports.items()},
            "created_documents": self.created,
            "reused_documents": self.reused,
            "calls": self.events,
        }


def replay(snapshot, folder, mode):
    from run import save, source

    state = json.loads((folder / "jobs.json").read_bytes())
    check(digest(snapshot.read_bytes()) == state["signature"]["snapshot_sha256"], "Mismatched source export")
    pages, _ = source(snapshot)
    bridge = ToolPorts(snapshot, mode)
    for stage in STAGES:
        space, _ = bridge.ports[stage]
        required = set(bridge.catalogs[space])
        for p in pages:
            job = state["jobs"].get(stage + "/" + p["key"])
            if p["group"] != "journal" or job is None:
                continue
            key = state["run"] + "." + POLICY_SHA256[:12] + "/" + p["key"]
            admitted, _ = validated(stage, p, job["result"])
            required.update(["call/" + key, "result/" + key])
            required.update(f"data/{key}/{i+1}" for i in range((len(payload(admitted)) + 829) // 830))
        check(len(required) <= 64, "Replay exceeds the native table capacity in " + space)

    def execute():
        for stage in STAGES:
            for p in pages:
                if p["group"] != "journal":
                    continue
                j = state["jobs"].get(stage + "/" + p["key"])
                if j is None:
                    continue
                cues = state["jobs"]["router/" + p["key"]]["result"].get(stage, [])
                ticket = bridge.submit(
                    stage, p, state["run"], state["signature"]["models"]["roles"][stage], cues
                )
                bridge.complete(stage, p, ticket, j["result"])

    execute()
    report = bridge.receipt()
    if mode == "host":
        before = {s: len(bridge.table(s)) for s, p in bridge.ports.values()}
        bridge.events.clear()
        execute()
        after = {s: len(bridge.table(s)) for s, p in bridge.ports.values()}
        check(before == after and report["calls"] == bridge.events, "Replay created duplicate documents")
        report["second_replay_added_documents"] = sum(after.values()) - sum(before.values())
    save(folder / ("port-replay-" + mode + ".json"), report)
    print(f"{len(report['calls'])} verified calls across {len(bridge.ports)} native graph ports ({mode})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("run", type=Path)
    parser.add_argument("--transport", choices=("host", "ssh"), default="host")
    args = parser.parse_args()
    replay(args.snapshot, args.run, args.transport)
