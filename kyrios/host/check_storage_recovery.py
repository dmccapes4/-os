"""Exercise a reference storage transaction across clean close and writer-process death."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "poetry_journal/enrichment/boot-runs/ssh/bf61cc24ba30e9dc/80afe3828b3d1f46"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def documents():
    graph = json.loads((SOURCE / "graph.json").read_bytes())
    entry = graph["spaces"]["hello-kyrios"]["documents"]["0002"]
    cover = entry["content_utf8"].encode()
    evidence = (SOURCE / "onyx/final-record.jsonl").read_bytes()
    assert entry["entry"]["name"] == "poetry-journal/cover"
    assert digest(cover) == entry["entry"]["hash"]
    assert digest(evidence) == graph["cut"]["record_sha256"]
    return entry["entry"]["doc"], [cover, cover + b"\n[bench revision 2]\n"], evidence


def connect(path):
    db = sqlite3.connect(path, isolation_level=None)
    assert db.execute("pragma journal_mode=DELETE").fetchone() == ("delete",)
    db.executescript("pragma synchronous=EXTRA; pragma foreign_keys=ON; pragma cache_size=-16;")
    return db


def receipt(doc, revision, body, previous):
    return json.dumps(dict(doc=doc, revision=revision, body=digest(body), previous=previous),
                      sort_keys=True).encode()


def write(path, revision, phase):
    doc, versions, evidence = documents()
    body = versions[revision - 1]
    with closing(connect(path)) as db:
        if revision == 1:
            db.executescript("""
                create table versions(doc text, rev integer, body blob, sha text, primary key(doc,rev));
                create table heads(doc text primary key, rev integer, foreign key(doc,rev) references versions);
                create table audit(rev integer primary key, record blob, sha text);
                create table evidence(rev integer primary key references audit, capture blob);
            """)
        db.execute("begin immediate")
        db.execute("insert into versions values (?,?,?,?)", (doc, revision, body, digest(body)))
        db.execute("insert into heads values (?,?) on conflict(doc) do update set rev=excluded.rev",
                   (doc, revision))
        prev = db.execute("select sha from audit order by rev desc limit 1").fetchone()
        record = receipt(doc, revision, body, prev[0] if prev else None)
        db.execute("insert into audit values (?,?,?)", (revision, record, digest(record)))
        # The witnessed record is larger than the writer's configured page cache.
        db.execute("insert into evidence values (?,?)", (revision, evidence))
        if phase == "before":
            os.kill(os.getpid(), signal.SIGKILL)
        db.commit()
        if phase == "after":
            os.kill(os.getpid(), signal.SIGKILL)


def verify(path, expected):
    doc, versions, evidence = documents()
    with closing(connect(path)) as db:
        assert db.execute("pragma integrity_check").fetchall() == [("ok",)]
        assert not db.execute("pragma foreign_key_check").fetchall()
        assert db.execute("select * from heads").fetchall() == [(doc, expected)]
        rows = db.execute("select * from versions order by rev").fetchall()
        records = db.execute("select * from audit order by rev").fetchall()
        assert len(rows) == len(records) == expected
        assert db.execute("select * from evidence order by rev").fetchall() == [
            (rev, evidence) for rev in range(1, expected + 1)]
        previous = None
        for rev, body in enumerate(versions[:expected], 1):
            assert rows[rev - 1] == (doc, rev, body, digest(body))
            record = receipt(doc, rev, body, previous)
            previous = digest(record)
            assert records[rev - 1] == (rev, record, previous)


def main():
    if len(sys.argv) > 1:
        action, path, revision, phase = sys.argv[1:]
        if action == "write":
            write(path, int(revision), phase)
        elif action == "verify":
            verify(path, int(revision))
        else:
            raise ValueError(action)
        return
    with tempfile.TemporaryDirectory(prefix="kyrios-recovery-") as scratch:
        for phase in ("normal", "before", "after"):
            db = str(Path(scratch) / f"{phase}.sqlite")
            py = [sys.executable, __file__]
            subprocess.run(py + ["write", db, "1", "normal"], check=True)
            writer = subprocess.run(py + ["write", db, "2", phase])
            assert writer.returncode == (0 if phase == "normal" else -signal.SIGKILL)
            expected = 1 if phase == "before" else 2
            subprocess.run(py + ["verify", db, str(expected), phase], check=True)
            print(f"{phase}: recovered head {expected}, contents and audit agree")


if __name__ == "__main__":
    main()
