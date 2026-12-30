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


# --------------------------------------------------------------------------- #100


class _EutilsSession:
    """Replays esearch (n ids) and esummary (the ids asked for); a GET, or over 200 ids, is HTTP 414."""

    def __init__(self, ids, book_ids=()):
        self.ids, self.book_ids, self.summary_batches = ids, set(book_ids), []

    def _response(self, status, payload=None):
        from tests import test_topic_competitor_scan as T
        return T.FakeResponse(status=status, payload=payload)

    def get(self, url, params=None, timeout=None):
        return self._response(414)

    def post(self, url, data=None, timeout=None):
        if url.endswith("esearch.fcgi"):
            return self._response(200, {"esearchresult": {"count": str(len(self.ids)), "idlist": self.ids}})
        asked = data["id"].split(",")
        self.summary_batches.append(len(asked))
        if len(asked) > 200:
            return self._response(414)
        result = {"uids": asked}
        for uid in asked:
            # shape of the ESummary record of PMID 42896025 (an AHRQ report): empty title, a booktitle
            result[uid] = ({"uid": uid, "title": "", "doctype": "book", "sortpubdate": "2026/06/01 00:00",
                            "booktitle": "Fusion for degenerative lumbar spine: Systematic Review"}
                           if uid in self.book_ids else
                           {"uid": uid, "title": f"Review {uid}", "source": "J", "sortpubdate": "2026/01/01 00:00"})
        return self._response(200, {"result": result})


def test_pubmed_scan_batches_esummary_and_reads_book_titles():
    """1,500 ids in one GET URL was HTTP 414; a book record's title is in `booktitle`, not `title`."""
    from tests import test_topic_competitor_scan as T
    import datetime as dt

    ids = [str(40000000 + i) for i in range(450)]
    session = _EutilsSession(ids, book_ids={ids[3]})
    count, records = T.tcs.PubMed(session=session, sleep=lambda s: None).recent_reviews("x", dt.date(2024, 1, 1))
    assert count == 450 and [r["pmid"] for r in records] == ids
    assert session.summary_batches == [200, 200, 50]
    assert records[3]["title"].startswith("Fusion for degenerative lumbar spine")


# --------------------------------------------------------------------------- #102


def test_fulltext_stage_refuses_shard(tmp_path):
    """Full-text shards wrote files nothing could merge, without the reports not retrieved."""
    res = _run(HERE / "ai_screen.py", "--project", "no-such-project", "--stage", "fulltext", "--shard", "1/2",
               env={"MA_LLM_BACKEND": "cmd", "MA_LLM_CMD": "cat"})
    assert res.returncode == 2
    assert "--workers" in res.stderr and "title/abstract" in res.stderr


# --------------------------------------------------------------------------- #74


def test_stage_06_gate_needs_output_not_empty_directories(tmp_path):
    """init_project.py creates figures/ and tables/ empty; the Stage 06 gate then passed."""
    check = REPO / "tooling" / "hooks" / "check-stage.sh"
    link = REPO / "projects" / "zz-round6-stage06-fixture"
    link.symlink_to(tmp_path, target_is_directory=True)
    try:
        gate = lambda: subprocess.run(["bash", str(check), "--project", link.name, "06"],
                                      capture_output=True, text=True, timeout=120)
        for d in ("figures", "tables"):
            (tmp_path / "06_analysis" / d).mkdir(parents=True)
        (tmp_path / "06_analysis" / "figures" / ".gitkeep").write_text("")
        empty = gate()
        assert empty.returncode == 2 and "no output in 06_analysis/figures" in empty.stdout
        (tmp_path / "06_analysis" / "figures" / "forest.png").write_bytes(b"png")
        assert gate().returncode == 2                      # tables still empty
        (tmp_path / "06_analysis" / "tables" / "pooled.csv").write_text("a\n1\n")
        assert gate().returncode == 0
        # the nmakit layout (nma_14) is output too
        (tmp_path / "06_analysis" / "figures" / "forest.png").unlink()
        (tmp_path / "06_analysis" / "nmakit" / "figures").mkdir(parents=True)
        (tmp_path / "06_analysis" / "nmakit" / "figures" / "fig1_network.png").write_bytes(b"png")
        assert gate().returncode == 0
    finally:
        link.unlink()


# --------------------------------------------------------------------------- #132


def test_scopus_proxy_refusal_names_the_host_and_is_not_retried(tmp_path, monkeypatch):
    """A CONNECT 403 from the sandbox proxy was retried four times and reported as a bare ProxyError."""
    import requests
    sys.path.insert(0, str(SEARCH))
    import scopus_fetch

    calls, sleeps = [], []

    def refused(*a, **k):
        calls.append(1)
        raise requests.exceptions.ProxyError(
            "HTTPSConnectionPool(host='api.elsevier.com', port=443): Max retries exceeded with url: "
            "/content/search/scopus?query=q (Caused by ProxyError('Unable to connect to proxy', "
            "OSError('Tunnel connection failed: 403 Forbidden')))")

    monkeypatch.setattr(scopus_fetch.requests, "get", refused)
    monkeypatch.setattr(scopus_fetch.time, "sleep", sleeps.append)
    monkeypatch.setattr(sys, "argv", ["scopus_fetch.py", "--query", "q", "--api-key", "SECRET-KEY",
                                      "--out-json", str(tmp_path / "s.json"), "--out-bib", str(tmp_path / "s.bib"),
                                      "--out-log", str(tmp_path / "s.log")])
    with pytest.raises(SystemExit) as stop:
        scopus_fetch.main()
    log = (tmp_path / "s.log").read_text()
    assert len(calls) == 1 and sleeps == []
    assert "api.elsevier.com" in str(stop.value) and "network" in str(stop.value)
    assert "Tunnel connection failed: 403 Forbidden" in log and "complete: False" in log and "retrieved: 0" in log
    assert "SECRET-KEY" not in log + str(stop.value)

    class Denied:
        status_code = 401

    with pytest.raises(scopus_fetch.FetchFailed, match="API key"):
        scopus_fetch.fetch_page("k", None, "q", 0, 25, "eid", session=type("S", (), {"get": lambda *a, **k: Denied()})())


# --------------------------------------------------------------------------- search scripts: an incomplete search


class _Page:
    status_code = 200

    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def _run_fetch(module_name, monkeypatch, tmp_path, responder, *args):
    """Run a fetch script's main() with requests.get replayed; returns (exit, log text, bib text)."""
    sys.path.insert(0, str(SEARCH))
    mod = _load(SEARCH / f"{module_name}.py", f"{module_name}_r6")
    monkeypatch.setattr(mod.requests, "get", responder)
    if hasattr(mod, "time"):
        monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    monkeypatch.setattr(sys, "argv", [f"{module_name}.py", *map(str, args), "--out-json", str(tmp_path / "o.json"),
                                      "--out-bib", str(tmp_path / "o.bib"), "--out-log", str(tmp_path / "o.log")])
    try:
        mod.main()
        code = 0
    except SystemExit as stop:
        code = stop.code if stop.code is not None else 0
    log = (tmp_path / "o.log").read_text() if (tmp_path / "o.log").exists() else ""
    bib = (tmp_path / "o.bib").read_text() if (tmp_path / "o.bib").exists() else ""
    return code, log, bib


def test_cochrane_unrecognised_page_is_not_the_end_of_the_search(tmp_path, monkeypatch):
    """An error object, or records under an unknown key, ended the search with `complete: True`, 0 records."""
    code, log, _ = _run_fetch("cochrane_fetch", monkeypatch, tmp_path,
                              lambda *a, **k: _Page({"message": "quota exceeded"}), "--query", "q")
    assert code not in (0, None) and "complete: False" in log and "held no result list" in log


def test_cochrane_short_page_is_not_the_end_of_the_search(tmp_path, monkeypatch):
    """A server that returns 25 a page when 50 were asked for: 25 of 60 was logged complete."""
    records = [{"title": f"Review {i}", "doi": f"10.1002/x{i}"} for i in range(60)]

    def server(url, headers=None, params=None, timeout=None):
        start = (params["page"] - 1) * 25
        return _Page({"items": records[start:start + 25]})

    code, log, bib = _run_fetch("cochrane_fetch", monkeypatch, tmp_path, server, "--query", "q")
    assert code == 0 and "retrieved: 60" in log and "complete: True" in log and bib.count("@article") == 60
    code, log, _ = _run_fetch("cochrane_fetch", monkeypatch, tmp_path, server, "--query", "q", "--max-pages", "1")
    assert code not in (0, None) and "retrieved: 25" in log and "complete: False" in log


def test_ctgov_capped_search_says_incomplete_and_exits_nonzero(tmp_path, monkeypatch):
    """--max-pages stopped the search at 2 of 5 studies: exit 0 and no `complete:` line."""
    studies = [{"protocolSection": {"identificationModule": {"nctId": f"NCT0000000{i}", "briefTitle": f"Trial {i}"}}}
               for i in range(5)]

    def server(url, params=None, timeout=None):
        start = int(params.get("pageToken") or 0)
        nxt = start + params["pageSize"]
        return _Page({"totalCount": 5, "studies": studies[start:nxt],
                      **({"nextPageToken": str(nxt)} if nxt < 5 else {})})

    code, log, _ = _run_fetch("ctgov_fetch", monkeypatch, tmp_path, server,
                              "--term", "x", "--page-size", 1, "--max-pages", 2)
    assert code not in (0, None) and "retrieved: 2" in log and "complete: False" in log
    code, log, _ = _run_fetch("ctgov_fetch", monkeypatch, tmp_path, server, "--term", "x", "--page-size", 2)
    assert code == 0 and "retrieved: 5" in log and "complete: True" in log
    # a response that states no total cannot be shown complete
    code, log, _ = _run_fetch("ctgov_fetch", monkeypatch, tmp_path, lambda *a, **k: _Page({"studies": []}),
                              "--term", "y")
    assert code not in (0, None)


def test_scopus_capped_search_exits_nonzero_without_strict_cap(tmp_path, monkeypatch):
    """--max-records 2 of 5: `complete: False` in the log, but exit 0 unless --strict-cap was passed."""
    def server(url, headers=None, params=None, timeout=None):
        entries = [{"dc:title": f"T{i}", "eid": f"2-s2.0-{i}", "prism:doi": f"10.1/{i}", "prism:coverDate": "2020-01-01"}
                   for i in range(params["start"], min(params["start"] + params["count"], 5))]
        return _Page({"search-results": {"opensearch:totalResults": "5", "entry": entries}})

    code, log, _ = _run_fetch("scopus_fetch", monkeypatch, tmp_path, server,
                              "--query", "q", "--api-key", "k", "--count", 2, "--max-records", 2)
    assert "complete: False" in log and code not in (0, None)
    code, log, _ = _run_fetch("scopus_fetch", monkeypatch, tmp_path, server, "--query", "q", "--api-key", "k", "--count", 2)
    assert "complete: True" in log and code == 0


# --------------------------------------------------------------------------- build_queries.py / expand_terms.py


def test_a_description_sentence_is_not_a_search_term(tmp_path):
    """The template's `description:` sentence became one exact [tiab] phrase: PubMed found 0 records, exit 0."""
    pico = tmp_path / "pico.yaml"
    pico.write_text("population:\n  description: Adults with HER2-positive early breast cancer\n"
                    "intervention:\n  description: Trastuzumab deruxtecan given before surgery\n", encoding="utf-8")
    res = _run(SEARCH / "build_queries.py", "--pico", pico, "--out", tmp_path / "q.txt")
    assert res.returncode != 0 and not (tmp_path / "q.txt").exists()
    assert "'population' is a description, not search terms" in res.stderr and "terms: [" in res.stderr
    # the same sentence next to listed terms is fine, and a listed term is never judged by its length
    pico.write_text("population:\n  description: Adults with HER2-positive early breast cancer\n"
                    "  terms: [breast cancer, human epidermal growth factor receptor 2 positive]\n"
                    "intervention: trastuzumab deruxtecan; T-DXd\n", encoding="utf-8")
    res = _run(SEARCH / "build_queries.py", "--pico", pico, "--out", tmp_path / "q.txt")
    assert res.returncode == 0, res.stderr
    assert '"human epidermal growth factor receptor 2 positive"[tiab]' in (tmp_path / "q.txt").read_text()


@pytest.mark.parametrize("project", ["tdxd-neoadjuvant-bc", "dlbcl-frontline-nma"])
def test_the_example_projects_description_only_pico_is_refused_with_the_fix(tmp_path, project):
    res = _run(SEARCH / "build_queries.py", "--pico", REPO / "projects" / project / "01_protocol" / "pico.yaml",
               "--out", tmp_path / "q.txt")
    assert res.returncode != 0 and "is a description, not search terms" in res.stderr


@pytest.mark.parametrize("pico", [
    "population: follicular lymphoma\nintervention: mosunetuzumab; epcoritamab\noutcomes:\n  primary: overall survival\n",
    "population:\n  description: Adults with relapsed follicular lymphoma after two lines\n  terms: [follicular lymphoma]\n"
    "interventions: [{name: mosunetuzumab}, {name: epcoritamab}]\noutcomes:\n  primary: [{name: overall survival}]\n",
])
def test_expand_terms_reads_every_pico_shape(tmp_path, monkeypatch, pico):
    """A plain-string pico was an AttributeError; `terms:` and `interventions:` were not read at all."""
    import yaml
    sys.path.insert(0, str(SEARCH))
    mod = _load(SEARCH / "expand_terms.py", "expand_terms_r6")
    monkeypatch.setattr(mod, "expand_terms", lambda labels, *a, **k: [*labels, *(f"{t} (MeSH)" for t in labels)])
    (tmp_path / "pico.yaml").write_text(pico, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["expand_terms.py", "--pico", str(tmp_path / "pico.yaml"),
                                      "--out", str(tmp_path / "e.yaml")])
    mod.main()
    out = yaml.safe_load((tmp_path / "e.yaml").read_text())
    assert out["population"] == ["follicular lymphoma", "follicular lymphoma (MeSH)"]
    assert set(out["intervention"]) >= {"mosunetuzumab", "epcoritamab"} and "overall survival" in out["outcomes"]
    res = _run(SEARCH / "build_queries.py", "--expanded", tmp_path / "e.yaml", "--out", tmp_path / "q.txt")
    assert res.returncode == 0 and "epcoritamab[tiab]" in (tmp_path / "q.txt").read_text()


# --------------------------------------------------------------------------- full-text retrieval


@pytest.mark.parametrize("script", ["unpaywall_fetch.py", "unpaywall_fetch_robust.py"])
def test_unpaywall_lists_the_records_it_did_not_look_up(tmp_path, monkeypatch, script):
    """3 included records, 1 without a DOI: the CSV held 2 rows and the third was nowhere."""
    mod = _load(FULLTEXT / script, script[:-3] + "_r6")
    monkeypatch.setattr(mod.requests, "get", lambda url, params=None, timeout=None: _Page(
        {"is_oa": True, "oa_status": "gold", "best_oa_location": {"url_for_pdf": "https://example.org/a.pdf"}}))
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    (tmp_path / "in.bib").write_text(
        "@article{a, title={A}, doi={10.1/a}}\n@article{b, title={B}, pmid={123}}\n@article{c, title={C}, doi={10.1/c}}\n")
    monkeypatch.setattr(sys, "argv", [script, "--in-bib", str(tmp_path / "in.bib"), "--email", "x@example.org",
                                      "--max-records", "1", "--out-csv", str(tmp_path / "u.csv"),
                                      "--out-log", str(tmp_path / "u.log")])
    try:
        mod.main()
    except SystemExit as stop:
        assert not stop.code
    rows = {r["record_id"]: r for r in _read(tmp_path / "u.csv")}
    assert set(rows) == {"a", "b", "c"}
    assert (rows["a"]["oa_status"], rows["b"]["oa_status"], rows["c"]["oa_status"]) == ("gold", "no_doi", "not_queried")
    assert rows["b"]["is_oa"] == "" and rows["b"]["pmid"] == "123" and rows["b"]["best_oa_pdf_url"] == ""


def test_validate_pdfs_claims_no_source_and_deletes_nothing(tmp_path):
    """Every valid PDF was noted "open access via Unpaywall", also one obtained by hand, and a file that
    failed the check (here a 2 kB PDF) was deleted."""
    from tests.test_round5_search_retrieval import FILLER, _pdf

    proj = tmp_path / "projects" / "demo"
    (proj / "04_fulltext/pdf").mkdir(parents=True)
    for rid in ("hand", "auto"):
        (proj / f"04_fulltext/pdf/{rid}.pdf").write_bytes(_pdf([f"page {i}. " + FILLER for i in range(40)]))
    small = b"%PDF-1.4\n" + b"x" * 2000
    (proj / "04_fulltext/pdf/small.pdf").write_bytes(small)
    cols = ["record_id", "retrieval_status", "file_path", "data_source", "access_notes", "needs_pdf", "nctid"]
    _write(proj / "04_fulltext/manifest.csv", cols, [
        {"record_id": "hand", "access_notes": "institutional access, library, 2026-12-01"},
        {"record_id": "auto", "access_notes": "no OA PDF; abstract is the available source"},   # an earlier run's note
        {"record_id": "small"}])
    res = _run(HERE / "validate_pdfs.py", "--project", "demo", env={"MA_PIPE_ROOT": str(tmp_path)})
    assert res.returncode == 0, res.stderr
    rows = {x["record_id"]: x for x in _read(proj / "04_fulltext/manifest.csv")}
    assert rows["hand"]["retrieval_status"] == rows["auto"]["retrieval_status"] == "retrieved_pdf"
    assert rows["hand"]["access_notes"] == "institutional access, library, 2026-12-01"
    assert rows["auto"]["access_notes"] == "validated PDF on disk"
    assert not any("Unpaywall" in r["access_notes"] for r in rows.values())
    assert rows["small"]["retrieval_status"] == "unavailable" and "small.not-a-pdf" in rows["small"]["access_notes"]
    assert (proj / "04_fulltext/pdf/small.not-a-pdf").read_bytes() == small


# --------------------------------------------------------------------------- registry clients


def test_registry_windows_survive_29_february():
    """`date.replace(year - 1)` raises ValueError on 29 February: the OSF search and the whole scan stopped."""
    import datetime as dt
    from tests import test_topic_competitor_scan as T

    session = T.FakeSession(T.OsfResponse([T.osf_item("a", "x")], 1))
    total, hits = T.oc.OsfClient(session=session, sleep=lambda s: None, interval_s=0).search_all(
        "x", since=dt.date(2028, 2, 29))
    assert total == 1 and len(hits) == 1
    assert session.calls[0][1]["params"]["filter[date_created][gte]"] == "2027-02-28"
    assert T.tcs.years_before(dt.date(2028, 2, 29), 3) == dt.date(2025, 2, 28)
    assert T.tcs.years_before(dt.date(2026, 12, 30), 3) == dt.date(2023, 12, 30)


@pytest.mark.parametrize("registry", ["inplasy", "osf", "prospero"])
def test_registry_search_cli_exits_nonzero_when_truncated(registry, monkeypatch, capsys):
    """`search` printed "ok": false (or TRUNCATED) for 1 of 7 hits and exited 0."""
    from tests import test_topic_competitor_scan as T

    hit = {"inplasy": T.ic.InplasyHit("INPLASY202430009", "t", "Ongoing", 2024, "2024-03-02", "u"),
           "osf": T.oc.parse_registration(T.osf_item("a", "x")),
           "prospero": None}[registry]
    mod = {"inplasy": T.ic, "osf": T.oc, "prospero": T.pc}[registry]
    cls = {"inplasy": "InplasyClient", "osf": "OsfClient", "prospero": "ProsperoClient"}[registry]
    for total, expected in ((7, 2), (1 if hit else 0, 0)):
        fake = type("Fake", (), {"search_all": lambda self, *a, total=total, **k: (total, [hit] if hit else [])})
        monkeypatch.setattr(mod, cls, lambda *a, **k: fake())
        assert mod.main(["search", "x"]) == expected
    capsys.readouterr()


# --------------------------------------------------------------------------- ai_screen.py


def test_fulltext_screening_sends_the_whole_report_and_notes_a_cut(tmp_path, monkeypatch):
    """The full-text stage sent the first 10 pages / 15,000 characters and wrote nothing about it:
    an exclusion criterion stated on page 12 never reached the reviewer."""
    from types import SimpleNamespace

    import ai_screen
    from tests.test_round5_search_retrieval import FILLER, _pdf

    pages = [f"page {i}. " + FILLER for i in range(11)] + ["Page twelve: all participants were zebrafish."]
    (tmp_path / "01_protocol").mkdir()
    (tmp_path / "01_protocol/eligibility.md").write_text("Adult RCTs only.")
    (tmp_path / "04_fulltext/pdf").mkdir(parents=True)
    (tmp_path / "04_fulltext/pdf/r1.pdf").write_bytes(_pdf(pages))
    (tmp_path / "04_fulltext/manifest.csv").write_text(
        "record_id,title,file_path,retrieval_status\nr1,Study 1,pdf/r1.pdf,retrieved\n")
    stub = tmp_path / "reviewer.sh"
    stub.write_text("if grep -q 'zebrafish'; then\n"
                    "  printf 'DECISION: EXCLUDE\\nREASON: animal study\\nCONFIDENCE: HIGH\\nEXCLUSION_CODE: S3\\n'\n"
                    "else\n"
                    "  printf 'DECISION: INCLUDE\\nREASON: meets criteria\\nCONFIDENCE: HIGH\\nEXCLUSION_CODE: NONE\\n'\n"
                    "fi\n")
    monkeypatch.setenv("MA_LLM_BACKEND", "cmd")
    monkeypatch.setenv("MA_LLM_CMD", f"sh {stub}")
    monkeypatch.setattr(ai_screen.llm_backend, "record_use", lambda *a, **k: None)
    screen = lambda: ai_screen.run_fulltext_screening(
        SimpleNamespace(project="fixture", reviewer=1, workers=1), tmp_path)

    screen()
    row = _read(tmp_path / "04_fulltext/fulltext_decisions.csv")[0]
    assert row["FT_Reviewer1_Decision"] == "exclude" and "SOURCE CUT" not in row["FT_Reviewer1_Reason"]

    # a report longer than the limit: the row says what the reviewer did not see
    (tmp_path / "04_fulltext/fulltext_decisions.csv").unlink()
    monkeypatch.setenv("MA_LLM_SOURCE_CHARS", "500")
    screen()
    row = _read(tmp_path / "04_fulltext/fulltext_decisions.csv")[0]
    assert row["FT_Reviewer1_Decision"] == "include" and "SOURCE CUT: only the first 500" in row["FT_Reviewer1_Reason"]


def test_batched_screening_logs_only_the_records_it_sent(tmp_path, monkeypatch):
    """--batch reruns logged every record of the file again; the AI-use disclosure adds the runs up
    (4 records screened once were disclosed as 8 after a rerun that sent nothing)."""
    from types import SimpleNamespace

    import ai_screen

    logged = []
    monkeypatch.setattr(ai_screen.llm_backend, "record_use",
                        lambda project, step, n, output="", note="", n_failed=0: logged.append((n, n_failed)))
    records = [{"RecordID": f"r{i}", "Title": "t", "Abstract": "a", "Reviewer1_Decision": "", "Reviewer1_Reason": "",
                "Notes": ""} for i in range(4)]

    def fake_batched(recs, *a, **k):
        pending = [r for r in recs if not r["Reviewer1_Decision"]]
        for r in pending:
            r["Reviewer1_Decision"], r["Reviewer1_Reason"] = "include", "ok"
        return pending

    args = SimpleNamespace(reviewer=1)
    for _ in range(2):                                   # the second run finds everything decided
        asked = fake_batched(records)
        ai_screen._write_and_summarise(records, list(records[0]), tmp_path / "decisions.csv", "Reviewer1_Decision",
                                       args, tmp_path / "03_screening" / "round-01", None, asked)
    assert logged == [(4, 0), (0, 0)]
    # and the real batch runner hands back exactly what it sent
    monkeypatch.setattr(ai_screen.llm_backend, "map_ordered", lambda fn, items, *a, **k: [(None, RuntimeError("x"))] * len(items))
    fresh = [{"RecordID": "n1", "Title": "t", "Abstract": "a", "Reviewer1_Decision": "", "Reviewer1_Reason": ""},
             {"RecordID": "n2", "Title": "t", "Abstract": "a", "Reviewer1_Decision": "include", "Reviewer1_Reason": "ok"}]
    sent = ai_screen._run_batched(fresh, 5, "criteria", "Reviewer1_Decision", "Reviewer1_Reason", 1, 1)
    assert [r["RecordID"] for r in sent] == ["n1"]


# --------------------------------------------------------------------------- run outside the uv project


@pytest.mark.parametrize("script", [HERE / "bib_to_csv.py", REPO / "ma-manuscript-quarto/scripts/verify_doi.py",
                                    SEARCH / "enrich_abstracts.py"])
def test_missing_dependency_message_names_the_project_not_uv_add(script):
    """Run without `--project tooling/python` these said "Run: uv add bibtexparser", which fails
    outside a project and adds a dependency to whatever project the user is standing in."""
    code = ("import runpy, sys; sys.modules['bibtexparser'] = None; sys.argv = [sys.argv[1]]; "
            "runpy.run_path(sys.argv[0], run_name='__main__')")
    res = subprocess.run([sys.executable, "-c", code, str(script)], capture_output=True, text=True, timeout=60)
    assert res.returncode == 1
    assert "uv run --project tooling/python" in res.stderr and "uv add" not in res.stderr


# --------------------------------------------------------------------------- PRISMA flow diagram


def test_the_only_prisma_generator_checks_its_arithmetic(tmp_path):
    """The two legacy generators drew any five numbers (150 identified, 0 duplicates, 122 screened;
    "Reason1 (n = NA)" in the exclusion box), exit 0, and installed PRISMA2020 at run time. They are gone;
    the generator that is left refuses counts that do not add up."""
    import shutil

    scripts = sorted(p.name for p in SEARCH.glob("*.R"))
    assert scripts == ["prisma2020_flow.R"]
    assert "install.packages" not in (SEARCH / "prisma2020_flow.R").read_text()
    assert "generate_prisma_flowchart" not in (REPO / "ma-search-bibliography" / "SKILL.md").read_text()
    if shutil.which("Rscript") is None:
        pytest.skip("R not installed")
    spec = tmp_path / "spec.yaml"
    spec.write_text("identification:\n  databases: {PubMed: 150}\n  removed: {Duplicate records: 0}\n"
                    "screening:\n  screened: 122\n  excluded: 117\n  sought: 9\n  not_retrieved: 0\n  assessed: 9\n"
                    "  excluded_reports: {Wrong design: 4}\nincluded_reports: 5\nincluded_studies: 5\n")
    res = subprocess.run(["Rscript", str(SEARCH / "prisma2020_flow.R"), str(spec), str(tmp_path / "flow")],
                         capture_output=True, text=True, timeout=120)
    if "there is no package called" in res.stderr:
        pytest.skip("R package missing")
    assert res.returncode == 2, res.stdout + res.stderr
