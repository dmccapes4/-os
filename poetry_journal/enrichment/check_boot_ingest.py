"""Exercise a lost ingestion reply, reconnect, repeat import and cold restart."""

import argparse
import json
import tempfile
from pathlib import Path

from boot_ingest import SNAPSHOT, boot_identity, finish_boot, run_pages
from ports import KERNEL, ToolPorts, digest, host_transport
from run import require, save, source


def check_boot(checkpoint, output=None):
    reference = json.loads(checkpoint.read_bytes())
    pages = [p for p in source(SNAPSHOT)[0] if p["group"] == "journal"]
    send = host_transport()
    original_boot = boot_identity(send)
    state = dict(reference, jobs={}, boot=original_boot)
    called = set()

    def checkpointed(stage, page, cues, model):
        key = stage + "/" + page["key"]
        require(key not in called, "Repeated inference after reconnect at " + key)
        called.add(key)
        return reference["jobs"][key]

    def lose_ack(command):
        reply = send(command)
        if b" create result/" in command and b"/IMG_1726 " in command:
            raise ConnectionError("injected loss after native commit")
        return reply

    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(scratch)
        before = ToolPorts(SNAPSHOT, "host", sequential=True, transport=lose_ack)
        try:
            run_pages(before, pages, state, folder, checkpointed)
        except ConnectionError as exc:
            require(str(exc) == "injected loss after native commit", "Unexpected disconnection")
        else:
            raise AssertionError("The interruption was not exercised")
        present = before.table(before.source)
        require("poetry-journal/IMG_1726" in present, "Interrupted page was missing")
        require(all(f"poetry-journal/{p['key']}/text/01" not in present for p in pages[3:]),
                "A later upload started before the worker saw the receipt")
        recovered = ToolPorts(SNAPSHOT, "host", sequential=True, transport=send)
        state = json.loads((folder / "jobs.json").read_bytes())
        run_pages(recovered, pages, state, folder, checkpointed)
        report = finish_boot(recovered, pages, folder, state)
        require(called == set(reference["jobs"]), "Recovered job set differs")
        cut = send(b"7038 record")
        repeat = ToolPorts(SNAPSHOT, "host", sequential=True, transport=send)
        run_pages(repeat, pages, state, folder, checkpointed)
        require(not repeat.created and send(b"7038 record") == cut and repeat.events == recovered.events,
                "Replay changed the graph")
        prerequisite = recovered.results["ingestion", "IMG_1726"]

        # The next page command was already in flight when power was lost.
        fresh = host_transport()
        reply = fresh(f"7037 create-after {prerequisite} poetry-journal/IMG_1727/text/01 late".encode())
        require(json.loads(reply.splitlines()[-1]).get("reason") == "missing prerequisite",
                "Fresh kernel accepted a stale admission")
        table = json.loads(fresh(b"7038 table hello-kyrios"))
        require(set(table) == {"schema"}, "Stale admission altered the cold operator space")

        # Also reject the old preload-all workflow before sending a single new page.
        fresh(b"7037 create poetry-journal/IMG_1727/text/01 preloaded")
        preloaded = ToolPorts(SNAPSHOT, "host", sequential=True, transport=fresh)
        cut_before = fresh(b"7038 record")
        try:
            run_pages(preloaded, pages, state, folder, checkpointed)
        except ValueError as exc:
            require("was uploaded before" in str(exc), "Wrong preloaded-graph error")
        else:
            raise AssertionError("Preloaded page was accepted")
        require(fresh(b"7038 record") == cut_before, "Preloaded graph was modified")

    summary = dict(run=state["run"], interrupted_after="IMG_1726", pages=len(report["pages"]),
                   calls=len(recovered.events), later_pages_at_interruption=0,
                   repeated_inferences=0, repeat_added_documents=repeat.created, repeat_changed_record=False,
                   stale_admission_refused=True, preload_refused=True,
                   native_library_sha256=digest((KERNEL / "_build/host/libkyrios-tools.so").read_bytes()))
    if output:
        save(output, summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    print(json.dumps(check_boot(args.checkpoint, args.receipt), indent=2))
