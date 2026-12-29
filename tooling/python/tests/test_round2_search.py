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
