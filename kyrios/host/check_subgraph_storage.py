"""Linux host reference. Pass --large for a temporary 4 GiB + 2 MiB payload."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import resource
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "poetry_journal/enrichment/boot-runs/ssh/bf61cc24ba30e9dc/80afe3828b3d1f46/enriched.graphml"
PAGE = "n9a83c14dee9eee0aa1c178ad2dac5567"
MEDIA = "bench-media"
MIB = 1024**2
CHUNK = 2 * MIB
NEIGHBORS = """
    select source, target, field from edges where source=? and field='text_labels[]'
    union all
    select source, target, field from edges where target=? and field='page'
    order by 1, 2, 3
"""


def fixture_edges():
    root = ElementTree.parse(FIXTURE)
    for edge in root.findall(".//{*}edge"):
        values = {entry.get("key"): entry.text for entry in edge}
        if values.get("relation") == "document reference":
            yield edge.attrib["source"], edge.attrib["target"], values["field"]


def seed(db, count):
    with closing(sqlite3.connect(db)) as writer:
        writer.executescript("""
            pragma synchronous=FULL;
            create table edges(source text, target text, field text);
            create index outgoing on edges(source, field, target);
            create index incoming on edges(target, field, source);
            create table heads(doc text primary key, revision integer);
            create table chunks(doc text, revision integer, offset integer, body blob,
                                primary key(doc,revision,offset)) without rowid;
        """)
        writer.executemany("insert into edges values (?,?,?)", fixture_edges())
        writer.execute("insert into edges values (?,?,?)", (PAGE, MEDIA, "bench-media"))
        writer.execute("insert into heads values (?,1)", (MEDIA,))
        expected = hashlib.sha256()
        for chunk in range(count):
            body = hashlib.shake_256(f"kyrios-storage-{chunk}".encode()).digest(CHUNK)
            expected.update(body)
            writer.execute("insert into chunks values (?,1,?,?)", (MEDIA, chunk * CHUNK, body))
        writer.commit()
        # WAL permits the second connection to publish while the reader retains its snapshot.
        assert writer.execute("pragma journal_mode=WAL").fetchone() == ("wal",)
    return expected.hexdigest()


def read(db, count, expected_hash):
    limit = 256 * MIB
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    expected_edges = sorted(
        (src, dst, field) for src, dst, field in fixture_edges()
        if (src == PAGE and field == "text_labels[]") or (dst == PAGE and field == "page")
    )
    with closing(sqlite3.connect(db)) as reader:
        reader.executescript("pragma cache_size=-8192; pragma mmap_size=0; begin;")
        edges = reader.execute(NEIGHBORS, (PAGE, PAGE)).fetchall()
        assert edges == expected_edges and len(edges) == 5
        media, revision = reader.execute("""
            select edges.target, heads.revision from edges join heads on heads.doc=edges.target
            where source=? and field='bench-media'
        """, (PAGE,)).fetchone()
        assert revision == 1
        with closing(sqlite3.connect(db)) as writer:
            writer.execute("pragma synchronous=FULL")
            writer.execute("insert into chunks values (?,2,0,?)", (media, b"replacement"))
            writer.execute("update heads set revision=2 where doc=?", (media,))
            writer.commit()
        seen = 0
        actual = hashlib.sha256()
        for offset, body in reader.execute("""
                select offset, body from chunks where doc=? and revision=? order by offset
                """, (media, revision)):
            assert offset == seen and len(body) == CHUNK
            actual.update(body)
            seen += len(body)
        assert seen == count * CHUNK and actual.hexdigest() == expected_hash
        head_sql = "select revision from heads where doc=?"
        assert reader.execute(head_sql, (media,)).fetchone() == (1,)
        reader.commit()
        assert reader.execute(head_sql, (media,)).fetchone() == (2,)
    print(json.dumps(dict(edge_count=len(edges), bytes_read=seen, chunks=count,
                          sha256=actual.hexdigest(), snapshot_head=1, next_head=2,
                          reader_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                          sqlite=sqlite3.sqlite_version)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--large", action="store_true")
    parser.add_argument("--read", nargs=3, metavar=("DB", "CHUNKS", "HASH"),
                        help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.read:
        db, count, digest = args.read
        read(db, int(count), digest)
        return
    count = 2049 if args.large else 5
    with tempfile.TemporaryDirectory(prefix="kyrios-storage-") as scratch:
        if shutil.disk_usage(scratch).free < 2 * count * CHUNK + 64 * MIB:
            parser.error("Insufficient temporary disk space")
        db = Path(scratch) / "reference.sqlite"
        expected = seed(db, count)
        subprocess.run([sys.executable, __file__, "--read", str(db), str(count), expected],
                       check=True)


if __name__ == "__main__":
    main()
