"""Read local FreeDict headwords and short English glosses for routed language cues."""

import functools
import gzip
import hashlib
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.request import urlopen

ROOT = Path.home() / ".local/share/kyrios-enrichment/freedict/usr/share/dictd"
ALPHABET = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
PACKAGES = {
    "deu": "52fa2ba6c73ebe84df0e4a7b8612a94a45e6026a157fc75f5ae36c4a1106e3db",
    "fra": "fb853d1f3da00ddddfe60dc3b88b5aaca122eecf3ba5c219131bea479d6274db",
}
FILES = {
    "freedict-deu-eng.dict.dz": "7eff8dad06ac1227e5e251f5439cabb095cd16d05c1e2af5f330e98dec433616",
    "freedict-deu-eng.index": "0e8ccd3bc0f8848cb67ee01b97968092c1037ee92dee7f8d1e878de49e75cbbd",
    "freedict-fra-eng.dict.dz": "03fdb4912187359faf0f0801b15510937a4d5f2ea9000dbd4968d921947a1175",
    "freedict-fra-eng.index": "1e592f4caa40294377e8ee4bf5e4dc18c730fe79addf4f039eec2eec265540c5",
}


def verify():
    for name, expected in FILES.items():
        with (ROOT / name).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != expected:
                raise ValueError("FreeDict file digest differs: " + name)
    return FILES


def prepare():
    try:
        verify()
        return
    except FileNotFoundError:
        pass
    target = ROOT.parents[2]
    target.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        for lang, expected in PACKAGES.items():
            filename = f"dict-freedict-{lang}-eng_2022.04.21-1_all.deb"
            with urlopen(
                "https://deb.debian.org/debian/pool/main/f/freedict/" + filename, timeout=90
            ) as response:
                contents = response.read()
            if hashlib.sha256(contents).hexdigest() != expected:
                raise ValueError("Dictionary package digest differs: " + filename)
            package = Path(td) / filename
            package.write_bytes(contents)
            subprocess.run(["dpkg-deb", "-x", str(package), str(target)], check=True)
    verify()


def offset(encoded):
    n = 0
    for char in encoded:
        n = 64 * n + ALPHABET.index(char)
    return n


@functools.lru_cache(maxsize=2)
def dictionary(lang):
    stem = ROOT / f"freedict-{lang}-eng"
    with gzip.open(str(stem) + ".dict.dz", "rb") as fh:
        body = fh.read()
    return Path(str(stem) + ".index").read_bytes(), body


@functools.lru_cache(maxsize=256)
def senses(text, part=""):
    found = {}
    norm = text.strip(' .,!?;:"“”').casefold()
    for lang, name in (("deu", "German"), ("fra", "French")):
        index, body = dictionary(lang)
        variants = []
        for key in dict.fromkeys([norm, *norm.split()]):
            pattern = rb"^" + re.escape(key.encode()) + rb"\t([^\t\n]+)\t([^\t\n]+)"
            glosses = []
            for m in re.finditer(pattern, index, re.M):
                start = offset(m[1])
                record = body[start : start + offset(m[2])].decode().splitlines()
                if part and ("<" + part) not in record[0]:
                    continue
                lines = record[1:]
                first = next((line.strip() for line in lines if line.strip()), "")
                first = re.sub(r"<[^>]+>|\[[^\]]+\]|^\d+\.\s*", "", first).strip()
                if first and first not in glosses and len(first) <= 100:
                    glosses.append(first)
            if glosses:
                variants.append([key, glosses[:10]])
            if key == norm and glosses:
                break
        if variants:
            found[name] = variants
    return found


def equivalents(text, part=""):
    headword = text.strip(' .,!?;:"“”').casefold()
    exact = {}
    for language, entries in senses(text, part).items():
        for key, senses_for_key in entries:
            if key != headword:
                continue
            options = [s.strip() for sense in senses_for_key for s in sense.split(",")]
            choices = list(dict.fromkeys(s for s in options if s and len(s) <= 52))
            if choices:
                exact[language] = choices
    return exact


if __name__ == "__main__":
    prepare()
    print("Verified German-English and French-English FreeDict dictionaries.")
