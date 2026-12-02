"""Exercise late tool-space assignment through the same console ABI as the Pi."""

import ctypes
import hashlib
import json
import sys

kernel = ctypes.CDLL(sys.argv[1])
kernel.kyrios_line.argtypes = [ctypes.c_char_p, ctypes.c_uint64]
kernel.host_output.restype = ctypes.c_char_p
assert kernel.kyrios_init() == 1


def request(command):
    kernel.host_clear()
    raw = command.encode()
    kernel.kyrios_line(raw, len(raw))
    return kernel.host_output()


def last(command):
    return json.loads(request(command).splitlines()[-1])


assert last("7037 open-tool other")["reason"] == "unknown tool"
assert last("7037 open-tool tool-ingestion extra")["result"] == "refused"
assert last("7038 halt")["result"] == "done"
assert last("7037 open-tool tool-ingestion")["reason"] == "halted"
assert last("7038 resume")["result"] == "done"
ports = {}
# Allocation order differs from the inference schedule, so the test catches
# clients that assume a fixed port number for a particular role.
for role in ("song", "french-german", "router", "vulgar", "ingestion"):
    name = "tool-" + role
    result = last("7037 open-tool " + name)
    assert result["space"] == name
    assert last("7037 open-tool " + name) == result
    ports[name] = result["port"]
    assert last(f"{result['port']} open-tool tool-router")["reason"] == "operator only"
    body = '{"page":"fixture"}'
    made = last(f"{result['port']} create call/test {body}")
    assert made["result"] == "done" and made["hash"] == hashlib.sha256(body.encode()).hexdigest()
    assert request(f"7038 read {name} {made['label']}") == (body + "\n").encode()
assert len(set(ports.values())) == 5
table = json.loads(request("7038 table kyrios"))
label = next(k for k, v in table.items() if isinstance(v, dict) and v["name"] == "ports.json")
ledger = json.loads(request("7038 read kyrios " + label))
traces = list(map(json.loads, request("7038 record 1").splitlines()))
for name, port in ports.items():
    entry = ledger[f"{port:x}"]
    assert entry["space"] == name
    assignments = [t for t in traces if t.get("what") == "assign" and t.get("space") == name]
    assert len(assignments) == 1 and assignments[0]["at"] == entry["since"]

# A single rho trace can name more flagged documents than the original single
# operator space held. Verify the full JSON line and its complete set of IDs.
flagged = set()
for name, port in ports.items():
    for i in range(28):
        doc = last(f"{port} create flag-test/{i} x")
        flagged.add(doc["doc"])
    initial = json.loads(request("7038 table " + name))
    flagged.add(initial["0001"]["doc"])
for _ in range(360):
    kernel.decay_second()
if "--clock-test" in sys.argv:
    last_rho = last("7038 record 1")
    assert last_rho["what"] == "rho" and set(last_rho["flagged"]) == flagged
    print("Enabled-clock regression passed the 145-document decay check.")
else:
    policy_label = next(k for k, v in table.items() if isinstance(v, dict) and v["name"] == "policy.jsonl")
    assert last("7038 read kyrios " + policy_label)["step"] == {"clock": "off"}
    assert all(t.get("what") != "rho" for t in map(json.loads, request("7038 record 1").splitlines()))
    for name in ports:
        entries = json.loads(request("7038 table " + name))
        assert all(row["weight"] == "64" and "rho" not in row for k, row in entries.items() if k != "schema")
    assert last("7037 create after-clock-check accepted")["result"] == "done"
    print("Boot profile passed five-port discovery and 360 seconds with stable weights and active ingestion.")
