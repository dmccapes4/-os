"""GGSD (GrammaticalGeometrySpaceDriver) sync client for Koine Greek Reader.

Incrementally pulls per-verse decoding.json and report.md runs from
https://ggsd.fullmetalpacket.app (pure stdlib, resumable, zlib-compressed in SQLite).
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import json
import re
from typing import Callable
import urllib.error
import urllib.request

DEFAULT_GGSD_URL = "https://ggsd.fullmetalpacket.app"

_RUN_ROW_RE = re.compile(
    r'href="/runs/(Matthew_\d+_\d+_\d{8}T\d{6}Z)">([^<]+)</a>(.*?)</td>\s*'
    r'<td[^>]*>([^<]*)</td>\s*<td[^>]*>([^<]*)</td>\s*<td[^>]*>([^<]*)</td>\s*<td[^>]*>([^<]*)</td>',
    re.S,
)
_VERSE_REF_RE = re.compile(r"^([A-Za-z0-9 ]+?)\s+(\d+):(\d+)$")


def parse_verse_ref(verse_ref: str) -> tuple[str, int, int]:
    m = _VERSE_REF_RE.match(verse_ref.strip())
    if not m:
        return ("Matthew", 0, 0)
    return (m.group(1).strip(), int(m.group(2)), int(m.group(3)))


def _driver_rank(drv: str) -> tuple[int, ...]:
    parts = [int(p) for p in re.findall(r"\d+", drv)]
    return tuple(parts) if parts else (0,)


def parse_ggsd_runs_html(runs_html: str) -> dict[str, dict[str, object]]:
    """Parse /runs HTML table and select the highest-rank run per verse_ref."""
    best: dict[str, dict[str, object]] = {}
    for slug, vref_raw, badge_html, words_s, gates_s, drv_s, fin_s in _RUN_ROW_RE.findall(runs_html):
        vref = vref_raw.strip()
        drv = drv_s.strip()
        is_complete = 1 if "✓" in badge_html else 0
        try:
            word_count = int(words_s.strip())
        except ValueError:
            word_count = 0
        try:
            gates_count = int(gates_s.strip())
        except ValueError:
            gates_count = 0
        book, ch, vs = parse_verse_ref(vref)
        cand = {
            "verse_ref": vref,
            "book": book,
            "chapter": ch,
            "verse": vs,
            "run_slug": slug.strip(),
            "driver_version": drv,
            "is_complete": is_complete,
            "word_count": word_count,
            "gates_count": gates_count,
            "finished_label": fin_s.strip(),
            "_rank": (is_complete, _driver_rank(drv), slug.strip()),
        }
        prev = best.get(vref)
        if prev is None or cand["_rank"] > prev["_rank"]:  # type: ignore[operator]
            best[vref] = cand

    for item in best.values():
        item.pop("_rank", None)
    return best


def _http_get_bytes(url: str, timeout: float = 25.0) -> bytes:
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "GadgetKoineReader/1.0 (GPi Case 2W)"},
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise
            last_exc = exc
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
    raise RuntimeError(f"GET {url} failed: {last_exc}")


def fetch_ggsd_progress(base_url: str = DEFAULT_GGSD_URL, timeout: float = 10.0) -> dict[str, object]:
    raw = _http_get_bytes(f"{base_url.rstrip('/')}/api/progress", timeout=timeout)
    return json.loads(raw.decode("utf-8", errors="replace"))


def fetch_ggsd_verse_bundle(
    slug: str,
    base_url: str = DEFAULT_GGSD_URL,
    include_report: bool = True,
    timeout: float = 25.0,
) -> tuple[dict[str, object], str]:
    root = base_url.rstrip("/")
    dec_bytes = _http_get_bytes(f"{root}/runs/{slug}/decoding.json", timeout=timeout)
    decoding = json.loads(dec_bytes.decode("utf-8", errors="replace"))
    report_md = ""
    if include_report:
        try:
            rep_bytes = _http_get_bytes(f"{root}/runs/{slug}/report.md", timeout=timeout)
            report_md = rep_bytes.decode("utf-8", errors="replace")
        except Exception:
            report_md = ""
    return decoding, report_md


def sync_ggsd_from_server(
    store: object,
    base_url: str = DEFAULT_GGSD_URL,
    workers: int = 6,
    only_complete: bool = False,
    include_report: bool = True,
    max_updates: int = 0,
    progress_cb: Callable[[int, int, str], None] | None = None,
) -> dict[str, int]:
    """Incrementally sync new/upgraded Matthew GGSD verse decodings into ReaderStore."""
    from sync_client import ReaderStore

    assert isinstance(store, ReaderStore)
    runs_html = _http_get_bytes(f"{base_url.rstrip('/')}/runs", timeout=25.0).decode("utf-8", errors="replace")
    remote_best = parse_ggsd_runs_html(runs_html)
    existing = store.ggsd_index()

    todo: list[dict[str, object]] = []
    skipped = 0
    for vref, meta in sorted(remote_best.items(), key=lambda kv: (int(kv[1]["chapter"]), int(kv[1]["verse"]))):  # type: ignore[arg-type]
        if only_complete and not meta["is_complete"]:
            skipped += 1
            continue
        cur = existing.get(vref)
        if cur is not None:
            cur_complete, cur_drv, cur_slug = cur
            if (
                cur_slug == meta["run_slug"]
                and int(cur_complete) == int(meta["is_complete"])  # type: ignore[arg-type]
            ):
                skipped += 1
                continue
            if int(cur_complete) > int(meta["is_complete"]):  # type: ignore[arg-type]
                skipped += 1
                continue
        todo.append(meta)

    if max_updates > 0:
        todo = todo[:max_updates]

    synced = 0
    errors = 0
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()

    def _worker(meta: dict[str, object]) -> tuple[dict[str, object], dict[str, object], str]:
        dec, rep = fetch_ggsd_verse_bundle(
            str(meta["run_slug"]),
            base_url=base_url,
            include_report=include_report,
        )
        return meta, dec, rep

    total = len(todo)
    if total == 0:
        return {"remote_verses": len(remote_best), "synced": 0, "skipped": skipped, "errors": 0}

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futs = {pool.submit(_worker, m): m for m in todo}
        for idx, fut in enumerate(as_completed(futs), start=1):
            meta = futs[fut]
            vref = str(meta["verse_ref"])
            try:
                m_out, dec, rep = fut.result()
                store.upsert_ggsd_verse(
                    verse_ref=vref,
                    run_slug=str(m_out["run_slug"]),
                    driver_version=str(dec.get("driver_version") or m_out["driver_version"] or ""),
                    status=str(dec.get("status") or ("complete" if m_out["is_complete"] else "partial")),
                    is_complete=int(m_out["is_complete"]),  # type: ignore[arg-type]
                    word_count=int(dec.get("word_count") or m_out["word_count"] or 0),  # type: ignore[arg-type]
                    gates_count=len(dec.get("gates") or []) if isinstance(dec.get("gates"), list) else int(m_out["gates_count"] or 0),  # type: ignore[arg-type]
                    finished_label=str(m_out.get("finished_label") or ""),
                    decoding=dec,
                    report_md=rep,
                    synced_at=now_iso,
                )
                synced += 1
                if progress_cb is not None:
                    progress_cb(idx, total, vref)
            except Exception:
                errors += 1

    return {
        "remote_verses": len(remote_best),
        "synced": synced,
        "skipped": skipped,
        "errors": errors,
    }
