#!/usr/bin/env python3
"""Load the journal into the running kyrios and read it back. Run from the bench."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


HERE = Path(__file__).resolve().parent
SPACE = "hello-kyrios"
PREFIX = "poetry-journal"
REVIEW = PREFIX + "/overstrikes"
CATALOG = PREFIX + "/index"
SSH = ["ssh", "-nT", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new",
       "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=6", "-o", "PreferredAuthentications=none",
       "-J", "kali@10.0.0.120", "guest@169.254.42.1"]
# One-based transcription lines. Boxes are x, y, width, height in upright pixels.
MARKS = {
    "IMG_1725": (7, "Edited by", "Opening E in the editor credit", 90, [340, 402, 34, 39]),
    "IMG_1726": (20, "people⟦unclear character⟧who", "Faint mark between people and who", 90, [658, 976, 53, 35]),
    "IMG_1730": (36, "my puzzles", "First letter of puzzles", 0, [303, 1510, 42, 43]),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def document(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def source_pages():
    pages = []
    for entry in (HERE / "ocr/source-images.sha256").read_text().splitlines():
        expected, rel = entry.split(maxsplit=1)
        image = (HERE / "ocr" / rel).resolve()
        require(image.parent == HERE / "images" and image.suffix == ".jpg", "Unexpected image path")
        photo = image.read_bytes()
        require(digest(photo) == expected, f"Source image changed: {image.name}")
        text = (HERE / "ocr/pages" / (image.stem + ".txt")).read_bytes()
        text.decode("utf-8")
        page = {"key": image.stem, "image": image.name, "image_sha256": expected, "text": text}
        if image.stem in MARKS:
            line, anchor, location, ccw, box = MARKS[image.stem]
            require(anchor in text.decode().splitlines()[line - 1], f"Review anchor moved: {image.name}")
            page["mark"] = {"line": line, "location": location, "status": "open",
                            "rotate_ccw_degrees": ccw, "crop_xywh": box}
        pages.append(page)
    keys = [p["key"] for p in pages]
    require(len(set(keys)) == len(keys) and "cover" in keys, "Missing cover or duplicate source")
    require(set(keys) == {p.stem for p in (HERE / "ocr/pages").glob("*.txt")}, "Unpaired transcription")
    return sorted(pages, key=lambda p: (p["key"] != "cover", p["key"]))


def text_parts(raw, limit=952):
    part = bytearray()
    for line in raw.splitlines(keepends=True):
        require(len(line) <= limit, "An individual source line exceeds the text part size")
        if len(part) + len(line) > limit:
            yield bytes(part)
            part.clear()
        part.extend(line)
    if part:
        yield bytes(part)


def documents(pages, labels, part_limit=952):
    # The caller supplies the actual graph label after each yield.
    catalog, review = [], []
    for page in pages:
        name = f"{PREFIX}/{page['key']}"
        meta = {"source_on_bench": "poetry_journal/images/" + page["image"],
                "source_sha256": page["image_sha256"], "text_sha256": digest(page["text"]),
                "text_labels": []}
        for i, part in enumerate(text_parts(page["text"], part_limit), 1):
            key = f"{name}/text/{i:02d}"
            yield key, part
            meta["text_labels"].append(labels[key])
        if "mark" in page:
            meta["overstrike_review"] = page["mark"]
        yield name, document(meta)
        catalog.append({"image": page["image"], "page_label": labels[name]})
        if "mark" in page:
            review.append(dict(catalog[-1], line=page["mark"]["line"], location=page["mark"]["location"]))
    yield REVIEW, document({
        "status": "open", "arbiter": "journal operator",
        "instruction": "Use the source photograph on the bench to decide the reading. Preserve the transcription and record any ruling separately.",
        "typing_order": "undetermined", "cases": review,
    })
    yield CATALOG, document({"collection": "Poetry journal", "space": SPACE, "pages": catalog,
                             "overstrike_review_label": labels[REVIEW]})


def ssh(command):
    try:
        result = subprocess.run([*SSH, command], capture_output=True, timeout=20)
    except subprocess.TimeoutExpired:
        raise ConnectionError("SSH timed out") from None
    if result.returncode:
        raise ConnectionError(result.stderr.decode(errors="replace").strip() or f"SSH exit {result.returncode}")
    return result.stdout


def table():
    entries = json.loads(ssh(f"7038 table {SPACE}"))
    require(entries.pop("schema") == "kyrios-addresses-v0.0.1", "Unexpected address table")
    return {e["name"]: dict(e, label=label) for label, e in entries.items()}


def matches(entry, raw):
    return entry["hash"] == digest(raw) and int(entry["length"], 16) == len(raw)


def create(name, raw):
    command = "7037 create " + name + " " + raw.decode()
    for attempt in range(2):
        try:
            traces = [json.loads(line) for line in ssh(command).splitlines()]
        except (ConnectionError, ValueError):
            # The server may have committed the document before the reply was lost.
            existing = table().get(name)
            if existing:
                return existing
            if attempt:
                raise
            continue
        for trace in traces:
            if trace.get("kind") == "action" and trace.get("what") == "create":
                if trace.get("result") == "done" and trace.get("name") == name:
                    return trace
                if trace.get("reason") == "name exists":
                    return table()[name]
                raise ValueError(f"{name}: {trace.get('reason', 'create refused')}")
        raise ValueError(f"{name}: missing create receipt")


def preflight(pages, before):
    labels = {name: entry["label"] for name, entry in before.items()}
    for name, raw in documents(pages, labels):
        require(len(f"7037 create {name} ".encode()) + len(raw) <= 1024 and b"\0" not in raw,
                f"Document exceeds console limits: {name}")
        if name in before:
            require(matches(before[name], raw), f"Existing contents differ: {name}")
        else:
            require(len(labels) < 64, "Insufficient document slots in the operator space")
            labels[name] = f"{len(labels) + 1:04x}"


def load():
    pages = source_pages()
    before = table()
    preflight(pages, before)
    labels, reads, entries = {}, {}, {}
    for name, raw in documents(pages, labels):
        entry = before.get(name) or create(name, raw)
        require(matches(entry, raw), f"Stored length or hash differs: {name}")
        label = labels[name] = entry["label"]
        reply = ssh(f"7038 read {SPACE} {label}")
        expected = raw if raw.endswith(b"\n") else raw + b"\n"
        require(reply == expected, f"Audit read differs: {name}")
        reads[label] = reply[:len(raw)]
        entries[name] = {"label": label, "doc": entry["doc"], "sha256": entry["hash"]}
        if name.count("/") == 1:
            print(f"Verified {label}  {name}", flush=True)

    index = json.loads(reads[labels[CATALOG]])
    require([ref["image"] for ref in index["pages"]] == [p["image"] for p in pages], "Page order differs")
    require(index["overstrike_review_label"] == labels[REVIEW], "Review reference differs")
    for ref, page in zip(index["pages"], pages):
        meta = json.loads(reads[ref["page_label"]])
        joined = b"".join(reads[label] for label in meta["text_labels"])
        require(joined == page["text"], f"Reassembled text differs: {page['image']}")
        require(meta.get("overstrike_review") == page.get("mark"), f"Review location differs: {page['image']}")
    end = table()
    for name, entry in before.items():
        require(end[name]["doc"] == entry["doc"] and end[name].get("hash") == entry.get("hash"),
                f"An existing graph document changed during verification: {name}")
    for name, entry in entries.items():
        final = end[name]
        require(final["label"] == entry["label"] and final["doc"] == entry["doc"]
                and matches(final, reads[entry["label"]]), f"Final table differs: {name}")

    receipt = {"verified_utc": datetime.now(timezone.utc).isoformat(), "host": "kyrios.local",
               "space": SPACE, "catalog_label": labels[CATALOG], "review_label": labels[REVIEW],
               "text_bytes_verified": sum(len(p["text"]) for p in pages),
               "source_pages": [dict(ref, source_sha256=p["image_sha256"], text_sha256=digest(p["text"]))
                                for ref, p in zip(index["pages"], pages)],
               "open_readings": sum("mark" in p for p in pages),
               "documents": entries}
    with tempfile.NamedTemporaryFile(dir=HERE, delete=False) as out:
        out.write(document(receipt))
    os.replace(out.name, HERE / "kyrios-import-receipt.json")
    print(f"{len(pages)} pages, {len(entries)} verified graph documents")


if __name__ == "__main__":
    try:
        load()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
