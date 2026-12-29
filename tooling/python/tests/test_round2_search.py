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
