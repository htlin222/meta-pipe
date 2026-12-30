"""Round 6: topic intake, search, full-text retrieval and stage gates.

One test per open issue or leftover that was reproduced. No network and no live LLM:
HTTP is replayed from fixtures in the test and scripted LLM steps use the `cmd` backend.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import os
import subprocess
import sys
import textwrap
import threading
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent.parent
REPO = HERE.parent.parent
SEARCH = REPO / "ma-search-bibliography" / "scripts"
INTAKE = REPO / "ma-topic-intake" / "scripts"
FULLTEXT = REPO / "ma-fulltext-management" / "scripts"

sys.path.insert(0, str(HERE))
sys.path.insert(0, str(INTAKE))


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _write(path: Path, cols: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def _read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _run(script: Path, *args, env: dict | None = None, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *map(str, args)], env={**os.environ, **(env or {})},
                          capture_output=True, text=True, timeout=120, cwd=cwd or HERE)


# --------------------------------------------------------------------------- #72


def test_concurrent_cache_writers_both_finish(tmp_path, monkeypatch):
    """Two writers of one cache key staged through the same `<key>.tmp`: the second rename raised."""
    prospero = _load(INTAKE / "prospero_client.py", "prospero_client_r6")
    cache = prospero.PublicCache(directory=tmp_path, enabled=True)
    barrier = threading.Barrier(2, timeout=5)
    real_replace = os.replace

    def slow_replace(src, dst, **kw):
        try:
            barrier.wait()          # both temporary files are written before either is renamed
        except threading.BrokenBarrierError:
            pass
        return real_replace(src, dst, **kw)

    monkeypatch.setattr(os, "replace", slow_replace)
    errors: list[BaseException] = []

    def write(i):
        try:
            cache.put("search", "k", {"writer": i})
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=write, args=(i,)) for i in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert errors == []
    assert cache.get("search", "k")["writer"] in (0, 1)
    assert [p.name for p in (tmp_path / "search").iterdir()] == ["k.json"]


# --------------------------------------------------------------------------- #80

# Text of https://inplasy.com/inplasy-2024-3-0009/ as the WordPress API returned it (Dec 2026),
# markup reduced: the protocol is two page images and a PDF link; no accession, no title.
INPLASY_IMAGE_ONLY = (
    '<div><img src="https://i0.wp.com/inplasy.com/wp-content/uploads/2024/03/INPLASY-Protocol-5952-1.png"></div>'
    '<div><p>Keywords: hot medicinal compress therapy;Knee Osteoarthritis.</p></div>'
    '<div><a href="https://inplasy.com/wp-content/uploads/2024/03/INPLASY-Protocol-5952.pdf">'
    'Download PDF - 202420009</a></div><div><p>Review Status: Ongoing</p></div>')


def test_inplasy_record_with_metadata_only_in_pdf_goes_to_adjudication():
    """One such page stopped the whole search with "[PARSE] no INPLASY accession in page"."""
    from tests import test_topic_competitor_scan as T

    page = {"id": 94571, "date": "2024-03-02T16:26:23", "slug": "inplasy-2024-3-0009",
            "link": "https://inplasy.com/inplasy-2024-3-0009/", "content": {"rendered": INPLASY_IMAGE_ONLY}}
    hit = T.ic.parse_protocol_page(page)
    assert (hit.accession_number, hit.title, hit.review_status, hit.year_first_published) == \
        ("INPLASY202430009", "", "Ongoing", 2024)
    # the slug rule gives the accession printed on a normal page
    assert T.ic.parse_protocol_page(T.wp_page("inplasy-2021-12-0133", INPLASY_IMAGE_ONLY)).accession_number == \
        T.ic.parse_protocol_page(T.wp_page("inplasy-2021-12-0133", T.OLD_LAYOUT)).accession_number
    # a page that is not a protocol record and names no accession is still an error
    with pytest.raises(T.ic.InplasyError):
        T.ic.parse_protocol_page(T.wp_page("published-articles", INPLASY_IMAGE_ONLY))
    # in the scan the record is not cleared: it waits for a person
    res = T.run(T.client(T.FakeResponse(payload=T.search_payload([]))), T.FakePubMed(), inplasy=T.FakeInplasy([hit]))
    assert res.decision == "PENDING_REVIEW"
    assert [h["accession_number"] for h in res.needs_adjudication] == ["INPLASY202430009"]
