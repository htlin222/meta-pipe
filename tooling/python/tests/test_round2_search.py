"""Regressions for fail-open search and scan paths (#71, #94, #95, #79, #97).

Each case ran to completion and looked normal while the evidence behind it was missing,
incomplete or unusable. Offline: every HTTP call is faked.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
for directory in (REPO / "ma-topic-intake/scripts", REPO / "ma-search-bibliography/scripts"):
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))

import prospero_client as pc  # noqa: E402
import topic_competitor_scan as tcs  # noqa: E402


class FakeResponse:
    def __init__(self, payload, status: int = 200):
        self.status_code, self.ok, self.text, self._payload = status, 200 <= status < 300, "json", payload

    def json(self):
        return self._payload


class QueueSession:
    """Answers GET/POST from a queue, in order; the last answer repeats."""

    def __init__(self, *payloads):
        self.payloads, self.calls = list(payloads), []

    def _next(self, *args, **kwargs):
        self.calls.append(kwargs)
        return FakeResponse(self.payloads.pop(0) if len(self.payloads) > 1 else self.payloads[0])

    get = post = _next


class NoHits:
    """A registry (INPLASY / OSF) that answers and has nothing."""

    def search_all(self, *args, **kwargs):
        return 0, []


class FakePubMed:
    def __init__(self, records=()):
        self.records = records

    def recent_reviews(self, query, since, retmax=500):
        return len(self.records), [dict(r) for r in self.records]


def prospero_payload(hits, total=None):
    return [{"note": {"status": "ok"}, "retvals": {"aggs": {}, "hits": {
        "total": {"value": len(hits) if total is None else total},
        "hits": [{"_id": str(i), "_source": {"accessionnumber": acc, "title": title, "reviewstatus": status,
                                             "yearfirstpublished": str(year), "recordtype": "Clinical"}}
                 for i, (acc, title, status, year) in enumerate(hits)]}}}]


def prospero(*payloads):
    return pc.ProsperoClient(session=QueueSession(*payloads), cache=pc.PublicCache(enabled=False), sleep=lambda s: None)


NMA_TITLE = "Thrombopoietin receptor agonists for chemotherapy-induced thrombocytopenia: a network meta-analysis"
CAND = {
    "id": "cit", "title": "TPO-RAs for CIT: NMA", "analysis": "nma",
    "pico": {"condition": ["chemotherapy-induced thrombocytopenia"],
             "intervention": ["romiplostim", "thrombopoietin receptor agonists"]},
    "key_trials": [{"name": "RECITE", "date": "2026-03"}],
    "assessments": dict.fromkeys(tcs.MANUAL_GATES, True),
}


def scan(prospero_client=None, pubmed=None, cand=CAND, max_records=500):
    return tcs.scan_candidate(
        cand, prospero=prospero_client or prospero(prospero_payload([])), inplasy=NoHits(), osf=NoHits(),
        pubmed=pubmed or FakePubMed(), today=dt.date(2026, 12, 9), registry_since_year=2024,
        review_since=dt.date(2023, 12, 9), registry_ok=True, inplasy_ok=True, osf_ok=True, run_similar=False,
        max_records=max_records)


# --------------------------------------------------------------------------- #71 ESummary record error


def esearch(*ids):
    return {"esearchresult": {"count": str(len(ids)), "idlist": list(ids)}}


def pubmed(*payloads):
    return tcs.PubMed(session=QueueSession(*payloads), sleep=lambda s: None)


@pytest.mark.parametrize("summary", [
    {"result": {"uids": ["1"], "1": {"error": "cannot fetch record"}}},   # per-record error
    {"result": {"uids": [], }},                                           # searched PMID has no payload
    {"result": {"uids": ["1"], "1": {"uid": "1", "title": "  ", "sortpubdate": "2026/06/01 00:00"}}},  # blank title
])
def test_esummary_record_without_usable_data_is_unknown_not_go(summary):
    with pytest.raises(tcs.SearchFailed):
        pubmed(esearch("1"), summary).recent_reviews("q", dt.date(2023, 12, 9))
    res = scan(pubmed=pubmed(esearch("1"), summary))
    assert res.decision == "UNKNOWN"
    assert any("PubMed search failed" in reason for reason in res.reasons)


def test_valid_zero_hit_esearch_is_still_a_verified_empty_search():
    client = pubmed(esearch())
    assert client.recent_reviews("q", dt.date(2023, 12, 9)) == (0, [])
    assert len(client.session.calls) == 1          # no esummary call for an empty id list
    assert scan(pubmed=pubmed(esearch())).decision == "GO"


def test_usable_esummary_record_is_returned():
    summary = {"result": {"uids": ["9"], "9": {"uid": "9", "title": NMA_TITLE, "sortpubdate": "2026/06/01 00:00"}}}
    count, records = pubmed(esearch("9"), summary).recent_reviews("q", dt.date(2023, 12, 9))
    assert count == 1 and records[0]["pmid"] == "9" and records[0]["title"] == NMA_TITLE


# --------------------------------------------------------------------------- #95 missing essential metadata


def test_prospero_record_without_title_needs_adjudication_not_go():
    blank = prospero_payload([("CRD420261510944", "", "Ongoing", 2026)])
    res = scan(prospero(blank))
    assert res.decision == "PENDING_REVIEW"
    assert [h["accession_number"] for h in res.needs_adjudication] == ["CRD420261510944"]
    assert res.needs_adjudication[0]["matched_terms"] == [tcs.TITLE_MISSING]
    # A human who has opened the record settles it either way.
    different = {**CAND, "adjudications": {"CRD420261510944": "different"}}
    assert scan(prospero(blank), cand=different).decision == "GO"
    overlap = {**CAND, "adjudications": {"CRD420261510944": "overlap"}}
    assert scan(prospero(blank), cand=overlap).decision == "HOLD_OR_REJECT"
    # The same holds for a pairwise candidate: a blank title is never an automatic block or a pass.
    assert scan(prospero(blank), cand={**CAND, "analysis": "pairwise"}).decision == "PENDING_REVIEW"


def test_high_overlap_registration_without_status_or_year_needs_adjudication():
    hit = {"accession_number": "CRD1", "title": NMA_TITLE, "review_status": None, "year_first_published": None,
           "registry": "PROSPERO", "overlap": "high", "matched_terms": [], "adjudication": None}
    res = tcs.CandidateResult(id="x", title="t")
    tcs.registry_competitors([hit], "nma", 2024, res)
    assert [h["accession_number"] for h in res.needs_adjudication] == ["CRD1"] and not res.active_competitors


@pytest.mark.parametrize("pubdate", ["", "in press", None])
def test_competing_nma_without_usable_date_needs_adjudication_not_go(pubdate):
    rec = {"pmid": "8", "title": NMA_TITLE, "pubdate": pubdate or "", "journal": "", "url": ""}
    res = scan(pubmed=FakePubMed([rec]))
    assert res.decision == "PENDING_REVIEW"
    assert [r["pmid"] for r in res.needs_adjudication] == ["8"] and res.latest_review is None
    assert scan(pubmed=FakePubMed([rec]), cand={**CAND, "adjudications": {"PMID:8": "different"}}).decision == "GO"
    assert scan(pubmed=FakePubMed([rec]), cand={**CAND, "adjudications": {"PMID:8": "overlap"}}).decision == "REJECT"


def test_esummary_record_without_date_reaches_the_date_sensitive_branch():
    summary = {"result": {"uids": ["8"], "8": {"uid": "8", "title": NMA_TITLE}}}
    res = scan(pubmed=pubmed(esearch("8"), summary))
    assert res.decision == "PENDING_REVIEW" and res.needs_adjudication[0]["pmid"] == "8"


def test_dated_baseline_review_and_empty_searches_are_still_cleared():
    rec = {"pmid": "8", "title": NMA_TITLE, "pubdate": "2025/12/01", "journal": "", "url": ""}
    res = scan(pubmed=FakePubMed([rec]))
    assert res.decision == "GO" and res.latest_review["pmid"] == "8"
    assert scan().decision == "GO"


# --------------------------------------------------------------------------- #94 --only selects nothing


class HealthyRegistry(NoHits):
    def __init__(self):
        self.searched = False

    def health(self, *args):
        return {"ok": True, "accession": "control"}

    def search_all(self, *args, **kwargs):
        self.searched = True
        return 0, []


@pytest.fixture
def offline_scan(monkeypatch):
    registry = HealthyRegistry()
    for name in ("ProsperoClient", "InplasyClient", "OsfClient"):
        monkeypatch.setattr(tcs, name, lambda: registry)
    monkeypatch.setattr(tcs, "PubMed", lambda: FakePubMed())
    return registry


CANDIDATES = ("candidates:\n"
              "  - id: e2e-01-acute-migraine\n    pico: {condition: [migraine], intervention: [triptans]}\n"
              "  - id: e2e-02-gout\n    pico: {condition: [gout], intervention: [colchicine]}\n")


@pytest.mark.parametrize("only", [["e2e-41-missing"], ["e2e-01-acute-migraine", "e2e-41-missing"]])
def test_strict_scan_rejects_an_unknown_only_selector(tmp_path, offline_scan, only):
    cfile = tmp_path / "c.yaml"
    cfile.write_text(CANDIDATES, encoding="utf-8")
    argv = ["--candidates", str(cfile), "--out", str(tmp_path / "out"), "--strict"]
    for selector in only:
        argv += ["--only", selector]
    with pytest.raises(SystemExit) as stop:
        tcs.main(argv)
    assert stop.value.code not in (0, None) and "e2e-41-missing" in str(stop.value.code)
    # Nothing was searched and no report claims a completed scan.
    assert not offline_scan.searched and not (tmp_path / "out").exists()


@pytest.mark.parametrize("text, message", [
    ("candidates: []\n", "no candidates"),
    ("scan: {registry_years: 3}\n", "no candidates"),
    ("candidates:\n  - {id: a, pico: {condition: [x]}}\n  - {id: a, pico: {condition: [y]}}\n", "more than once"),
])
def test_scan_needs_a_nonempty_set_of_uniquely_named_candidates(tmp_path, offline_scan, text, message):
    cfile = tmp_path / "c.yaml"
    cfile.write_text(text, encoding="utf-8")
    with pytest.raises(SystemExit, match=message):
        tcs.main(["--candidates", str(cfile), "--out", str(tmp_path / "out"), "--strict"])
    assert not offline_scan.searched and not (tmp_path / "out").exists()


def test_only_still_selects_named_candidates(tmp_path, offline_scan):
    cfile = tmp_path / "c.yaml"
    cfile.write_text(CANDIDATES, encoding="utf-8")
    code = tcs.main(["--candidates", str(cfile), "--out", str(tmp_path / "out"), "--strict", "--only", "e2e-02-gout"])
    assert code == 0
    results = json.loads((tmp_path / "out/scan.json").read_text())["results"]
    assert [r["id"] for r in results] == ["e2e-02-gout"]


# --------------------------------------------------------------------------- #79 PROSPERO 1,000-result cap


class ProsperoRegistry:
    """A PROSPERO replay: pages and year-filters a fixed set of condition-only records."""

    def __init__(self, records):
        self.records, self.requests = records, []

    def post(self, url, headers=None, data=None, timeout=None):
        body = json.loads(data)
        self.requests.append(body)
        rows = [] if "romiplostim" in body["term"] else self.records
        for flt in body["filters"]:
            if flt["name"] == "yearfirstpublished":
                rows = [r for r in rows if str(r[3]) in flt["value"]]
        first = (body["page"] - 1) * body["nperpage"]
        return FakeResponse(prospero_payload(rows[first:first + body["nperpage"]], total=len(rows)))


def registry_client(records):
    return pc.ProsperoClient(session=ProsperoRegistry(records), cache=pc.PublicCache(enabled=False), sleep=lambda s: None)


def unrelated(per_year: dict):
    return [(f"CRD{year}{i:05d}", "Exercise for chemotherapy-induced thrombocytopenia", "Completed", year)
            for year, n in per_year.items() for i in range(n)]


def test_prospero_client_states_its_cap_and_reports_the_full_total():
    client = registry_client(unrelated({2024: 487, 2025: 487, 2026: 487}))
    total, hits = client.search_all("x", max_records=1500)
    assert total == 1461 and len(hits) == pc.MAX_RECORDS_PER_SEARCH == 1000
    assert client.session.requests[-1]["page"] == 20         # the cap: 20 pages of 50, whatever was asked for


def test_search_over_the_cap_is_completed_by_year_partition():
    """1,461 hits (the fibromyalgia case): raising --max-records could never get past 1,000."""
    res = scan(registry_client(unrelated({2024: 487, 2025: 487, 2026: 487})), max_records=1500)
    check = res.checks["prospero"][1]
    assert check["total_hits"] == check["retrieved"] == 1461 and check["ok"] and not check["truncated"]
    assert [(p["year"], p["total_hits"], p["retrieved"]) for p in check["partitioned_by_year"]] == [
        (2024, 487, 487), (2025, 487, 487), (2026, 487, 487)]
    assert len(res.prospero_hits) == 1461 and res.decision == "GO"


def test_competitor_beyond_the_first_thousand_is_found_by_partition():
    records = unrelated({2024: 487, 2025: 487, 2026: 486}) + [("CRD420261510944", NMA_TITLE, "Ongoing", 2024)]
    res = scan(registry_client(records), max_records=1500)      # sorted last: record 1,461 of 1,461
    assert res.decision == "HOLD_OR_REJECT" and res.active_competitors[0]["accession_number"] == "CRD420261510944"


def test_year_still_over_the_cap_stays_unknown_with_usable_advice():
    res = scan(registry_client(unrelated({2024: 100, 2025: 1200, 2026: 100})), max_records=1500)
    assert res.decision == "UNKNOWN"
    reason = next(r for r in res.reasons if "truncated" in r)
    assert "1200 of 1400" in reason and "2025" in reason and "1000" in reason
    # exclude_terms only reclassifies retrieved titles, and the cap is already reached.
    assert "exclude_terms" not in reason and "raise --max-records" not in reason
    assert res.checks["prospero"][1]["truncated"] and not res.checks["prospero"][1]["ok"]


def test_partition_that_does_not_reconcile_stays_unknown():
    records = unrelated({2024: 600, 2025: 600}) + unrelated({None: 50})   # 50 records carry no year
    condition_only = {**CAND, "pico": {"condition": CAND["pico"]["condition"]}}   # all-years search has no year filter
    res = scan(registry_client(records), cand=condition_only, max_records=1500)
    assert res.decision == "UNKNOWN"
    assert res.checks["prospero"][0]["total_hits"] == 1250 and res.checks["prospero"][0]["retrieved"] == 1200
    assert any("do not add up" in r for r in res.reasons)


def test_low_max_records_is_named_as_the_limit():
    res = scan(registry_client(unrelated({2026: 300})), max_records=100)
    assert res.decision == "UNKNOWN"
    assert any("raise --max-records" in r and "1000" in r for r in res.reasons)


# --------------------------------------------------------------------------- #97 Scopus placeholder / repeated records


def scopus_entry(n: int, doi: bool = True) -> dict:
    entry = {"dc:title": f"Trial {n}", "dc:creator": f"Author{n} A.", "prism:publicationName": "Journal",
             "prism:coverDate": "2025-01-01", "eid": f"2-s2.0-{85000000000 + n}",
             "dc:identifier": f"SCOPUS_ID:{85000000000 + n}"}
    if doi:
        entry["prism:doi"] = f"10.1000/trial.{n}"
    return entry


def run_scopus(tmp_path, monkeypatch, pages, total):
    """Replay scopus_fetch.py as run_multi_db_search.py runs it (--strict-cap), then audit the round."""
    import scopus_fetch
    import search_audit

    round_dir = tmp_path / "02_search/round-01"
    queue = iter(pages)
    monkeypatch.setattr(scopus_fetch, "fetch_page", lambda *a, **k: {
        "search-results": {"opensearch:totalResults": str(total), "entry": next(queue)}})
    monkeypatch.setattr(scopus_fetch.time, "sleep", lambda s: None)
    monkeypatch.setattr(sys, "argv", [
        "scopus_fetch.py", "--query", "q", "--api-key", "k", "--strict-cap",
        "--out-json", str(round_dir / "scopus.json"), "--out-bib", str(round_dir / "scopus.bib"),
        "--out-log", str(round_dir / "scopus.log")])
    try:
        scopus_fetch.main()
        code = 0
    except SystemExit as stop:
        code = stop.code
    return code, round_dir, search_audit.evidence_for_source(round_dir, "scopus", "q")


def test_scopus_placeholder_record_is_not_a_complete_search(tmp_path, monkeypatch):
    code, round_dir, evidence = run_scopus(
        tmp_path, monkeypatch, [[scopus_entry(1), {"error": "Record unavailable"}]], total=2)
    assert code not in (0, None) and "1 unusable" in str(code)
    log = (round_dir / "scopus.log").read_text()
    assert "complete: False" in log and "unusable_records: 1" in log
    bib = (round_dir / "scopus.bib").read_text()
    assert bib.count("@article") == 1 and "title = {Trial 1}" in bib      # no titleless record in the corpus
    assert evidence["status"] != "complete"


def test_scopus_repeated_record_is_not_a_complete_search(tmp_path, monkeypatch):
    first_page = [scopus_entry(n) for n in range(1, 26)]
    code, round_dir, evidence = run_scopus(
        tmp_path, monkeypatch, [first_page, [scopus_entry(1, doi=False)]], total=26)
    assert code not in (0, None) and "1 repeated" in str(code)
    log = (round_dir / "scopus.log").read_text()
    assert "complete: False" in log and "retrieved: 26" in log and "repeated_records: 1" in log
    assert (round_dir / "scopus.bib").read_text().count("@article") == 25   # 25 unique records, not 26
    assert evidence["status"] != "complete"


def test_scopus_complete_search_keeps_eid_and_audits_complete(tmp_path, monkeypatch):
    pages = [[scopus_entry(n) for n in range(1, 26)], [scopus_entry(26, doi=False)]]
    code, round_dir, evidence = run_scopus(tmp_path, monkeypatch, pages, total=26)
    assert code == 0
    assert "complete: True" in (round_dir / "scopus.log").read_text()
    bib = (round_dir / "scopus.bib").read_text()
    assert bib.count("@article") == 26 and "eid = {2-s2.0-85000000026}" in bib
    assert evidence["status"] == "complete"


def test_search_audit_flags_a_repeated_eid_in_an_archived_export(tmp_path):
    import search_audit

    round_dir = tmp_path / "02_search/round-01"
    round_dir.mkdir(parents=True)
    (round_dir / "scopus.bib").write_text("@article{a1, title={A}, eid={2-s2.0-1}}\n@article{a2, title={A}, eid={2-s2.0-1}}\n")
    (round_dir / "scopus.log").write_text("date: 2026-12-11\nquery: q\ntotal_available: 2\nretrieved: 2\ncomplete: True\n")
    evidence = search_audit.evidence_for_source(round_dir, "scopus", "q")
    assert evidence["status"] == "partial" and "Repeated" in evidence["issue"]
