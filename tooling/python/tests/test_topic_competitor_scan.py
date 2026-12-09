"""Tests for the PROSPERO client and the topic competitor scan (offline, fake HTTP).

The point of these tests is the fail-closed contract: no failure, truncation or error
payload may ever be read as "zero competing registrations".
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import sys
from pathlib import Path

import pytest
import requests

SCRIPTS = Path(__file__).resolve().parents[3] / "ma-topic-intake" / "scripts"
sys.path.insert(0, str(SCRIPTS))


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


pc = _load("prospero_client")
ic = _load("inplasy_client")
oc = _load("osf_client")
tcs = _load("topic_competitor_scan")


# --------------------------------------------------------------------------- fakes


class FakeResponse:
    def __init__(self, status: int = 200, payload=None, text: str | None = None):
        self.status_code = status
        self._payload = payload
        self.text = text if text is not None else ("" if payload is None else "json")
        self.ok = 200 <= status < 300

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


class FakeSession:
    """Returns queued responses (or raises queued exceptions) in order; records calls."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def _next(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        item = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(item, Exception):
            raise item
        return item

    post = _next
    get = _next


def search_payload(hits, total=None, status="ok"):
    return [{
        "note": {"status": status} if status == "ok" else {"status": "error", "errormessage": {"errormessage": "boom"}},
        "retvals": {"aggs": {}, "hits": {"total": {"value": len(hits) if total is None else total}, "hits": [
            {"_id": str(i), "_source": {"accessionnumber": acc, "title": f"<p>{title}</p>", "reviewstatus": status_,
                                        "yearfirstpublished": str(year), "recordtype": "Clinical"}}
            for i, (acc, title, status_, year) in enumerate(hits)]}},
    }]


def client(*responses):
    return pc.ProsperoClient(session=FakeSession(*responses), cache=pc.PublicCache(enabled=False), sleep=lambda s: None)


# --------------------------------------------------------------------------- prospero_client


def test_search_sends_identical_term_and_actual():
    c = client(FakeResponse(payload=search_payload([])))
    c.search("romiplostim", field="TI")
    body = c.session.calls[0][1]["data"]
    assert '"term": "(romiplostim):TI"' in body and '"actual": "(romiplostim):TI"' in body


def test_search_parses_and_unescapes_html():
    c = client(FakeResponse(payload=search_payload([("CRD1", "Plerixafor &#43; G-CSF", "Ongoing", 2026)])))
    page = c.search("x")
    assert page.total_hits == 1
    assert page.hits[0].title == "Plerixafor + G-CSF"
    assert page.hits[0].year_first_published == 2026
    assert page.hits[0].url.endswith("/CRD1")


@pytest.mark.parametrize("response, code", [
    (FakeResponse(payload=search_payload([], status="error")), "SEARCH_ERROR"),
    (FakeResponse(payload={"unexpected": True}), "INVALID_RESPONSE"),
    (FakeResponse(payload=[{"note": {"status": "ok"}, "retvals": {}}]), "INVALID_RESPONSE"),
    (FakeResponse(status=200, payload=None, text="<html>"), "INVALID_RESPONSE"),
    (FakeResponse(status=404, text="nope"), "HTTP_ERROR"),
    (FakeResponse(status=403), "AUTH_REQUIRED"),
])
def test_search_failures_raise_never_return_empty(response, code):
    with pytest.raises(pc.ProsperoError) as err:
        client(response).search("x")
    assert err.value.code == code


def test_retryable_errors_retry_then_raise():
    c = client(FakeResponse(status=503))
    with pytest.raises(pc.ProsperoError) as err:
        c.search("x")
    assert err.value.code == "SITE_UNAVAILABLE"
    assert len(c.session.calls) == len(pc.RETRY_DELAYS_S) + 1


def test_retry_recovers_after_timeout():
    c = client(requests.Timeout("slow"), FakeResponse(payload=search_payload([("CRD1", "t", "Ongoing", 2026)])))
    assert c.search("x").total_hits == 1


def test_similar_records_error_status_raises():
    # Live PROSPERO answers anonymous calls with HTTP 200 + status:error; the TS original returned [].
    c = client(FakeResponse(payload={"status": "error", "errormessage": {"errormessage": "An error occurred"}}))
    with pytest.raises(pc.ProsperoError) as err:
        c.check_similar(title="t", review_question="q")
    assert err.value.code == "SIMILAR_CHECK_ERROR"


def test_similar_records_ok():
    c = client(FakeResponse(payload={"results": [{"AccessionNumber": "CRD9", "Title": "<b>T</b>", "ReviewQ": "Q", "percent": "61.5"}]}))
    out = c.check_similar(title="t", review_question="q")
    assert out[0].accession_number == "CRD9" and out[0].score == 61.5 and out[0].title == "T"


def test_health_positive_control():
    ok = client(FakeResponse(payload=search_payload([(pc.POSITIVE_CONTROL_ACCESSION, "t", "Ongoing", 2025)])))
    assert ok.health()["ok"] is True
    missing = client(FakeResponse(payload=search_payload([])))
    assert missing.health()["ok"] is False
    down = client(FakeResponse(status=500))
    assert down.health()["error"]["code"] == "SITE_UNAVAILABLE"


def test_search_all_pages_and_dedupes():
    p1 = search_payload([(f"CRD{i}", "t", "Ongoing", 2026) for i in range(50)], total=60)
    p2 = search_payload([(f"CRD{i}", "t", "Ongoing", 2026) for i in range(45, 60)], total=60)
    c = client(FakeResponse(payload=p1), FakeResponse(payload=p2))
    total, hits = c.search_all("x", max_records=100)
    assert total == 60 and len(hits) == 60


def test_build_pico_query_and_filters():
    q = pc.build_pico_query(condition=["pancreatic cancer"], intervention=["nal-IRI", "S-1"], fielded=True)
    assert q == '("pancreatic cancer"):PA AND ("nal-IRI" OR "S-1"):IV'
    assert pc.build_filters(year_first_published=[2025, 2026]) == [{"name": "yearfirstpublished", "value": ["2025", "2026"]}]


def test_export_formats():
    hits = [pc.ProsperoHit("CRD1", "Title", "Ongoing", "Clinical", 2026, "1", "u")]
    assert "AN  - CRD1" in pc.export_hits(hits, "ris")
    assert pc.export_hits(hits, "csv").splitlines()[1].startswith("CRD1,Title")


def test_cache_never_stores_failures(tmp_path):
    cache = pc.PublicCache(directory=tmp_path, enabled=True)
    c = pc.ProsperoClient(session=FakeSession(FakeResponse(payload=search_payload([], status="error"))), cache=cache, sleep=lambda s: None)
    with pytest.raises(pc.ProsperoError):
        c.search("x")
    assert not list(tmp_path.rglob("*.json"))


# --------------------------------------------------------------------------- classification / decision


PICO = {
    "condition": ["chemotherapy-induced thrombocytopenia"],
    "intervention": ["romiplostim", "thrombopoietin receptor agonists"],
    "exclude_terms": ["pediatric"],
}


@pytest.mark.parametrize("title, level", [
    ("Romiplostim for chemotherapy-induced thrombocytopenia: a network meta-analysis", "high"),
    ("Platelet transfusion thresholds in chemotherapy-induced thrombocytopenia", "partial"),
    ("Romiplostim in immune thrombocytopenia", "low"),
    ("Thrombopoietin receptor agonists for chemotherapy-induced thrombocytopenia in pediatric patients", "partial"),
    ("Romiplostim for chemotherapy-induced thrombocytopenia: a case report", "partial"),
])
def test_classify_overlap(title, level):
    assert tcs.classify_overlap(title, PICO)[0] == level


def test_setting_is_required_for_high_when_given():
    pico = {"condition": ["pancreatic cancer"], "intervention": ["therapies"], "setting": ["second-line"]}
    assert tcs.classify_overlap("Second-line therapies for pancreatic cancer", pico)[0] == "high"
    assert tcs.classify_overlap("First-line therapies for pancreatic cancer", pico)[0] == "partial"


@pytest.mark.parametrize("failures, active, equivalent, gates, unadj, expected", [
    (["PROSPERO search failed"], [{"accession_number": "X", "year_first_published": 2026, "title": "t"}], [], {}, [], "UNKNOWN"),
    ([], [{"accession_number": "X", "year_first_published": 2026, "title": "t"}], [], {}, [], "HOLD_OR_REJECT"),
    ([], [], [{"pmid": "1", "pubdate": "2026/01/01", "title": "t"}], {}, [], "REJECT"),
    ([], [], [], {"connected_rct_network": False}, [], "REJECT"),
    ([], [], [], {"connected_rct_network": True, "transitivity": False}, [], "REJECT"),
    ([], [], [], {"connected_rct_network": True, "transitivity": True, "substantive_novelty": False}, [], "REJECT"),
    ([], [], [], {"connected_rct_network": True, "transitivity": None}, [], "PENDING_REVIEW"),
    ([], [], [], dict.fromkeys(tcs.MANUAL_GATES, True), [{"accession_number": "CRD1"}], "PENDING_REVIEW"),
    ([], [], [], dict.fromkeys(tcs.MANUAL_GATES, True), [], "GO"),
])
def test_decision_rule_order(failures, active, equivalent, gates, unadj, expected):
    assert tcs.decide(failures, active, equivalent, gates, unadj)[0] == expected


# --------------------------------------------------------------------------- end-to-end scan (fake HTTP)


class FakePubMed:
    def __init__(self, records=None, fail=False, count=None):
        self.records, self.fail, self.count = records or [], fail, count

    def recent_reviews(self, query, since, retmax=500):
        if self.fail:
            raise tcs.SearchFailed("pubmed", "HTTP 500")
        return (len(self.records) if self.count is None else self.count), [dict(r) for r in self.records]


CAND = {
    "id": "cit", "title": "TPO-RAs for CIT: NMA", "analysis": "nma",
    "pico": PICO,
    "key_trials": [{"name": "RECITE", "date": "2026-03"}],
    "assessments": dict.fromkeys(tcs.MANUAL_GATES, True),
}


def run(prospero, pubmed, cand=CAND, registry_ok=True, inplasy=None, inplasy_ok=True, osf=None, osf_ok=True):
    return tcs.scan_candidate(cand, prospero=prospero, inplasy=inplasy or FakeInplasy(), osf=osf or FakeOsf(),
                              pubmed=pubmed, osf_ok=osf_ok,
                              today=dt.date(2026, 12, 9), registry_since_year=2024,
                              review_since=dt.date(2023, 12, 9), registry_ok=registry_ok,
                              inplasy_ok=inplasy_ok, run_similar=False, max_records=500)


def test_clean_scan_with_gates_passed_is_go():
    res = run(client(FakeResponse(payload=search_payload([]))), FakePubMed())
    assert res.decision == "GO"


def test_registry_failure_is_unknown_not_go():
    res = run(client(FakeResponse(status=500)), FakePubMed())
    assert res.decision == "UNKNOWN"
    assert any("PROSPERO search failed" in r for r in res.reasons)


def test_pubmed_failure_is_unknown_not_go():
    res = run(client(FakeResponse(payload=search_payload([]))), FakePubMed(fail=True))
    assert res.decision == "UNKNOWN"


def test_positive_control_failure_is_unknown():
    res = run(client(FakeResponse(payload=search_payload([]))), FakePubMed(), registry_ok=False)
    assert res.decision == "UNKNOWN"


def test_truncated_search_is_unknown():
    many = search_payload([("CRD1", "unrelated", "Ongoing", 2026)], total=10_000)
    res = run(pc.ProsperoClient(session=FakeSession(FakeResponse(payload=many)), cache=pc.PublicCache(enabled=False),
                                sleep=lambda s: None), FakePubMed())
    # max_records=500 -> 10 pages are requested, each returning one hit: 1 unique of 10,000.
    assert res.decision == "UNKNOWN"
    assert any("truncated" in r for r in res.reasons)


def test_truncated_pubmed_is_unknown():
    res = run(client(FakeResponse(payload=search_payload([]))), FakePubMed(count=900))
    assert res.decision == "UNKNOWN"


def test_active_comparative_protocol_blocks():
    hits = [("CRD420261510944", "Comparative effectiveness of thrombopoietin receptor agonists for chemotherapy-induced "
             "thrombocytopenia: network meta-analysis", "Ongoing", 2026)]
    res = run(client(FakeResponse(payload=search_payload(hits))), FakePubMed())
    assert res.decision == "HOLD_OR_REJECT"
    assert res.active_competitors[0]["accession_number"] == "CRD420261510944"


def test_single_drug_protocol_needs_adjudication_not_go():
    hits = [("CRD2", "Romiplostim for chemotherapy-induced thrombocytopenia: a meta-analysis", "Ongoing", 2026)]
    res = run(client(FakeResponse(payload=search_payload(hits))), FakePubMed())
    assert res.decision == "PENDING_REVIEW"
    cand = {**CAND, "adjudications": {"CRD2": {"verdict": "different"}}}
    assert run(client(FakeResponse(payload=search_payload(hits))), FakePubMed(), cand).decision == "GO"
    cand = {**CAND, "adjudications": {"CRD2": "overlap"}}
    assert run(client(FakeResponse(payload=search_payload(hits))), FakePubMed(), cand).decision == "HOLD_OR_REJECT"


def test_old_completed_protocol_does_not_block():
    hits = [("CRD42016", "Thrombopoietin receptor agonists versus placebo for chemotherapy-induced thrombocytopenia",
             "Completed", 2016)]
    assert run(client(FakeResponse(payload=search_payload(hits))), FakePubMed()).decision == "GO"


def test_recent_nma_after_key_trial_is_equivalent():
    rec = {"pmid": "9", "title": "Thrombopoietin receptor agonists for chemotherapy-induced thrombocytopenia: "
                                 "a network meta-analysis", "pubdate": "2026/06/01", "journal": "", "url": ""}
    res = run(client(FakeResponse(payload=search_payload([]))), FakePubMed([rec]))
    assert res.decision == "REJECT"


def test_nma_before_key_trial_is_baseline_not_equivalent():
    rec = {"pmid": "8", "title": "Thrombopoietin receptor agonists for chemotherapy-induced thrombocytopenia: "
                                 "a network meta-analysis", "pubdate": "2025/12/01", "journal": "", "url": ""}
    res = run(client(FakeResponse(payload=search_payload([]))), FakePubMed([rec]))
    assert res.decision == "GO"
    assert res.latest_review["pmid"] == "8"


def test_main_writes_outputs(tmp_path, monkeypatch):
    cfile = tmp_path / "c.yaml"
    cfile.write_text("candidates:\n  - id: a\n    pico: {condition: [x], intervention: [y]}\n", encoding="utf-8")

    class FakeClient:
        def health(self, accession):
            return {"ok": False, "accession": accession, "error": {"code": "NETWORK_ERROR"}}

        def search_all(self, *a, **k):
            raise pc.ProsperoError("NETWORK_ERROR", "down", retryable=True)

    monkeypatch.setattr(tcs, "ProsperoClient", FakeClient)
    monkeypatch.setattr(tcs, "InplasyClient", lambda: FakeInplasy())
    monkeypatch.setattr(tcs, "OsfClient", lambda: FakeOsf())
    monkeypatch.setattr(tcs, "PubMed", lambda: FakePubMed())
    code = tcs.main(["--candidates", str(cfile), "--out", str(tmp_path / "out")])
    assert code == 2
    assert (tmp_path / "out" / "opportunities.csv").read_text().count("UNKNOWN") == 1
    assert "FAILED" in (tmp_path / "out" / "report.md").read_text()


# --------------------------------------------------------------------------- INPLASY


class FakeInplasy:
    """Scan-level fake: returns the given hits for every search, or raises."""

    def __init__(self, hits=(), fail=False, total=None):
        self.hits, self.fail, self.total = list(hits), fail, total
        self.calls = []

    def search_all(self, terms, since=None, max_records=500):
        self.calls.append((tuple(terms), since))
        if self.fail:
            raise ic.InplasyError("NETWORK", "down", retryable=True)
        return (self.total if self.total is not None else len(self.hits)), list(self.hits)

    def health(self):
        return {"ok": True, "accession": ic.POSITIVE_CONTROL_ACCESSION, "error": None}


def wp_page(slug, body, date="2026-03-01T00:00:00"):
    return {"id": 1, "date": date, "slug": slug, "link": f"https://inplasy.com/{slug}/",
            "content": {"rendered": body}}


OLD_LAYOUT = ("<p>INPLASY2021120133</p><p><strong>Comparison of robotic, laparoscopic and open gastrectomy: "
              "A network meta-analysis</strong></p><p>Keywords: gastric cancer</p>"
              "<p>Download PDF - 2021120133</p><p>Review Status: Ongoing</p>")
NEW_LAYOUT = ("<h3>Registered protocol</h3><p>INPLASY2026100115</p><h3>Protocol title</h3><p>Prediction models "
              "for upgrade of atypical ductal hyperplasia: a meta-analysis</p><h3>Review stage at registration</h3>"
              "<p>Preliminary searches</p><h3>Current review stage</h3><p>Ongoing</p>")


class WPResponse(FakeResponse):
    def __init__(self, pages, total, status=200):
        super().__init__(status, pages)
        self.headers = {"X-WP-Total": str(total)} if total is not None else {}


def iclient(*responses):
    return ic.InplasyClient(session=FakeSession(*responses), sleep=lambda s: None, interval_s=0)


def test_inplasy_parses_both_layouts():
    old = ic.parse_protocol_page(wp_page("inplasy-2021-12-0133", OLD_LAYOUT))
    assert (old.accession_number, old.review_status, old.year_first_published) == ("INPLASY2021120133", "Ongoing", 2021)
    assert old.title.startswith("Comparison of robotic")
    new = ic.parse_protocol_page(wp_page("inplasy-2026-10-0115", NEW_LAYOUT))
    assert (new.accession_number, new.review_status, new.year_first_published) == ("INPLASY2026100115", "Ongoing", 2026)
    assert new.title.startswith("Prediction models")


def test_inplasy_unparseable_page_raises():
    with pytest.raises(ic.InplasyError):
        ic.parse_protocol_page(wp_page("inplasy-2026-1-0001", "<p>nothing here</p>"))


def test_inplasy_drops_listing_pages_and_corrects_total():
    pages = [wp_page("inplasy-2021-12-0133", OLD_LAYOUT), wp_page("march-april-2026", "<p>INPLASY202030017</p><p>x</p>")]
    total, hits = iclient(WPResponse(pages, 2)).search_all(["gastric cancer"])
    assert total == 1 and [h.accession_number for h in hits] == ["INPLASY2021120133"]


@pytest.mark.parametrize("response", [
    WPResponse([], None),                 # missing X-WP-Total
    FakeResponse(200, None, text="<html>"),  # not JSON
    FakeResponse(403, {"code": "forbidden"}),
    FakeResponse(200, {"not": "a list"}),
])
def test_inplasy_failures_raise_never_return_empty(response):
    if not hasattr(response, "headers"):
        response.headers = {"X-WP-Total": "0"}
    with pytest.raises(ic.InplasyError):
        iclient(response).search_all(["x"])


def test_inplasy_retries_then_raises():
    with pytest.raises(ic.InplasyError):
        iclient(requests.ConnectionError("boom")).search_all(["x"])


def test_inplasy_build_search_quotes_and_strips_exclusion():
    assert ic.build_search(["breast cancer", "-PD-1", 'a"b']) == '"breast cancer" "PD-1" "ab"'


def test_inplasy_health():
    ok = iclient(WPResponse([wp_page(ic.POSITIVE_CONTROL_SLUG, "<p>INPLASY202030017</p><p>JAK NMA</p>")], 1)).health()
    assert ok["ok"]
    assert not iclient(WPResponse([], 0)).health()["ok"]


def test_inplasy_active_comparative_protocol_blocks():
    hit = ic.InplasyHit("INPLASY2026050001", "Thrombopoietin receptor agonists for chemotherapy-induced "
                        "thrombocytopenia: a network meta-analysis", "ongoing", 2026, "2026-05-01", "u")
    res = run(client(FakeResponse(payload=search_payload([]))), FakePubMed(), inplasy=FakeInplasy([hit]))
    assert res.decision == "HOLD_OR_REJECT"
    assert res.active_competitors[0]["registry"] == "INPLASY"


def test_inplasy_failure_is_unknown_not_go():
    res = run(client(FakeResponse(payload=search_payload([]))), FakePubMed(), inplasy=FakeInplasy(fail=True))
    assert res.decision == "UNKNOWN"
    assert any("INPLASY search failed" in r for r in res.reasons)


def test_inplasy_truncated_is_unknown():
    res = run(client(FakeResponse(payload=search_payload([]))), FakePubMed(), inplasy=FakeInplasy(total=900))
    assert res.decision == "UNKNOWN"


def test_inplasy_positive_control_failure_is_unknown():
    res = run(client(FakeResponse(payload=search_payload([]))), FakePubMed(), inplasy_ok=False)
    assert res.decision == "UNKNOWN"


def test_inplasy_searches_every_synonym_combination():
    fake = FakeInplasy()
    run(client(FakeResponse(payload=search_payload([]))), FakePubMed(), inplasy=fake)
    n_c, n_i = len(CAND["pico"]["condition"]), len(CAND["pico"]["intervention"])
    assert len(fake.calls) == n_c * n_i + n_c
    assert all(since is None for terms, since in fake.calls[:n_c * n_i])
    assert all(since == dt.date(2024, 1, 1) and len(terms) == 1 for terms, since in fake.calls[n_c * n_i:])


# --------------------------------------------------------------------------- OSF


class FakeOsf:
    def __init__(self, hits=(), fail=False, total=None):
        self.hits, self.fail, self.total = list(hits), fail, total
        self.calls = []

    def search_all(self, title, since=None, max_records=500):
        self.calls.append((title, since))
        if self.fail:
            raise oc.OsfError("NETWORK", "down", retryable=True)
        return (self.total if self.total is not None else len(self.hits)), list(self.hits)

    def health(self):
        return {"ok": True, "accession": f"OSF:{oc.POSITIVE_CONTROL_ID}", "error": None}


def osf_item(rid, title, registered="2026-05-22T10:00:00", template="OSF Preregistration", withdrawn=False):
    return {"id": rid, "links": {"html": f"https://osf.io/{rid}/"},
            "attributes": {"title": title, "date_registered": registered, "registration_supplement": template,
                           "withdrawn": withdrawn}}


class OsfResponse(FakeResponse):
    def __init__(self, items, total, next_url=None, status=200):
        payload = {"data": items, "links": {"next": next_url, "meta": {"total": total, "per_page": 100}}}
        super().__init__(status, payload)


def osf_client(*responses):
    return oc.OsfClient(session=FakeSession(*responses), sleep=lambda s: None, interval_s=0)


TPO_OSF = ("Thrombopoietin Receptor Agonists for Chemotherapy-Induced Thrombocytopenia: "
           "A Systematic Review and Network Meta-Analysis")


def test_osf_parses_unescapes_and_flags_reviews():
    hit = oc.parse_registration(osf_item("ewrcb", "TPO &amp; CIT: a systematic review"))
    assert (hit.accession_number, hit.title, hit.is_review, hit.review_status) == (
        "OSF:ewrcb", "TPO & CIT: a systematic review", True, "registered")
    assert not oc.parse_registration(osf_item("x", "Platelet transfusion in pregnancy")).is_review
    assert oc.parse_registration(osf_item("y", "Platelets", template="Generalized Systematic Review Registration")).is_review
    assert oc.parse_registration(osf_item("z", "a meta-analysis", withdrawn=True)).review_status == "withdrawn"


def test_osf_pages_follow_next_link():
    first = OsfResponse([osf_item("a", "x")], 2, next_url="https://api.osf.io/v2/registrations/?page=2")
    second = OsfResponse([osf_item("b", "y")], 2)
    session = FakeSession(first, second)
    total, hits = oc.OsfClient(session=session, sleep=lambda s: None, interval_s=0).search_all("x")
    assert total == 2 and [h.accession_number for h in hits] == ["OSF:a", "OSF:b"]
    assert session.calls[1][0][0].endswith("page=2")


@pytest.mark.parametrize("response", [
    FakeResponse(200, {"data": [], "links": {}}),                       # missing total
    FakeResponse(200, None, text="<html>"),                             # not JSON
    FakeResponse(400, {"errors": [{"detail": "not filterable"}]}),
    FakeResponse(200, {"errors": [{"detail": "x"}], "data": []}),
])
def test_osf_failures_raise_never_return_empty(response):
    with pytest.raises(oc.OsfError):
        osf_client(response).search_all("x")


def test_osf_retries_then_raises():
    with pytest.raises(oc.OsfError):
        osf_client(requests.ConnectionError("boom")).search_all("x")


def test_osf_health():
    ok = osf_client(FakeResponse(200, {"data": osf_item(oc.POSITIVE_CONTROL_ID, "ANIMALiA NMA")})).health()
    assert ok["ok"]
    assert not osf_client(FakeResponse(404, {"errors": []})).health()["ok"]


def test_osf_live_review_registration_blocks():
    hit = oc.parse_registration(osf_item("ewrcb", TPO_OSF))
    res = run(client(FakeResponse(payload=search_payload([]))), FakePubMed(), osf=FakeOsf([hit]))
    assert res.decision == "HOLD_OR_REJECT"
    assert res.active_competitors[0]["accession_number"] == "OSF:ewrcb"
    cand = {**CAND, "adjudications": {"OSF:ewrcb": "different"}}
    assert run(client(FakeResponse(payload=search_payload([]))), FakePubMed(), cand, osf=FakeOsf([hit])).decision == "GO"


def test_osf_primary_study_preregistration_does_not_block():
    hit = oc.parse_registration(osf_item("p1", "Romiplostim versus placebo for chemotherapy-induced thrombocytopenia"))
    res = run(client(FakeResponse(payload=search_payload([]))), FakePubMed(), osf=FakeOsf([hit]))
    assert res.decision == "GO"
    assert res.osf_hits[0]["overlap"] == "partial"


def test_osf_withdrawn_or_old_registration_does_not_block():
    withdrawn = oc.parse_registration(osf_item("w", TPO_OSF, withdrawn=True))
    old = oc.parse_registration(osf_item("o", TPO_OSF, registered="2023-12-31T00:00:00"))
    res = run(client(FakeResponse(payload=search_payload([]))), FakePubMed(), osf=FakeOsf([withdrawn, old]))
    assert res.decision == "PENDING_REVIEW"         # withdrawn but recent -> human looks once
    assert [h["accession_number"] for h in res.needs_adjudication] == ["OSF:w"]
    assert all(h["accession_number"] != "OSF:o" for h in res.osf_hits)


def test_osf_failure_truncation_and_control_are_unknown():
    ok = FakeResponse(payload=search_payload([]))
    assert run(client(ok), FakePubMed(), osf=FakeOsf(fail=True)).decision == "UNKNOWN"
    assert run(client(ok), FakePubMed(), osf=FakeOsf(total=900)).decision == "UNKNOWN"   # every search truncated
    assert run(client(ok), FakePubMed(), osf_ok=False).decision == "UNKNOWN"


def test_osf_one_search_per_condition_synonym_in_window():
    fake = FakeOsf()
    run(client(FakeResponse(payload=search_payload([]))), FakePubMed(), osf=fake)
    assert [t for t, _ in fake.calls] == CAND["pico"]["condition"]
    assert all(since == dt.date(2024, 1, 1) for _, since in fake.calls)


class NarrowingOsf(FakeOsf):
    """Condition synonym `broad` is truncated; intervention searches complete."""

    def __init__(self, hits_by_title, truncated=("CIT",), intervention_truncated=()):
        super().__init__()
        self.by_title, self.truncated, self.itrunc = hits_by_title, set(truncated), set(intervention_truncated)

    def search_all(self, title, since=None, max_records=500):
        self.calls.append((title, since))
        hits = self.by_title.get(title, [])
        if title in self.truncated or title in self.itrunc:
            return 5000, hits[:1]
        return len(hits), hits


def test_osf_broad_acronym_is_narrowed_by_intervention():
    hit = oc.parse_registration(osf_item("ewrcb", "Romiplostim for CIT: a systematic review and network meta-analysis"))
    cand = {**CAND, "pico": {**CAND["pico"], "condition": ["chemotherapy-induced thrombocytopenia", "CIT"]}}
    intv = CAND["pico"]["intervention"]
    fake = NarrowingOsf({"romiplostim": [hit]})
    res = run(client(FakeResponse(payload=search_payload([]))), FakePubMed(), cand, osf=fake)
    assert res.decision == "HOLD_OR_REJECT"           # found through the intervention search
    assert [t for t, _ in fake.calls] == ["chemotherapy-induced thrombocytopenia", "CIT", *intv]
    check = [c for c in res.checks["osf"] if c["title"] == "CIT"][0]
    assert check["ok"] and check["narrowed_by_intervention"]


def test_osf_narrowing_that_truncates_is_unknown():
    cand = {**CAND, "pico": {**CAND["pico"], "condition": ["CIT"]}}
    fake = NarrowingOsf({}, intervention_truncated=(CAND["pico"]["intervention"][0],))
    assert run(client(FakeResponse(payload=search_payload([]))), FakePubMed(), cand, osf=fake).decision == "UNKNOWN"


# --------------------------------------------------------------------------- cross-registry grouping

TPO_TITLE = ("Comparative effectiveness of thrombopoietin receptor agonists for chemotherapy-induced "
             "thrombocytopenia: a systematic review and network meta-analysis")


def test_same_review_matches_near_identical_titles_across_registries_only():
    a = {"registry": "PROSPERO", "title": TPO_TITLE, "year_first_published": 2026}
    b = {"registry": "OSF", "title": TPO_TITLE.upper() + " - a protocol", "year_first_published": 2026}
    assert tcs.same_review(a, b)
    assert not tcs.same_review(a, {**b, "registry": "PROSPERO"})                 # same registry: keep both
    assert not tcs.same_review(a, {**b, "year_first_published": 2020})           # years apart: an update
    other = {"registry": "OSF", "year_first_published": 2026,
             "title": "Romiplostim for chemotherapy-induced thrombocytopenia: a pairwise meta-analysis"}
    assert not tcs.same_review(a, other)


def test_duplicate_registrations_are_reported_once():
    prospero = [("CRD420261510944", TPO_TITLE, "Ongoing", 2026)]
    inplasy = ic.InplasyHit("INPLASY2026050001", TPO_TITLE, "ongoing", 2026, "2026-05-01", "u")
    osf = oc.parse_registration(osf_item("ewrcb", TPO_TITLE))
    res = run(client(FakeResponse(payload=search_payload(prospero))), FakePubMed(),
              inplasy=FakeInplasy([inplasy]), osf=FakeOsf([osf]))
    assert res.decision == "HOLD_OR_REJECT"
    assert [h["accession_number"] for h in res.active_competitors] == ["CRD420261510944"]
    assert set(res.active_competitors[0]["also_registered_as"]) == {"INPLASY2026050001", "OSF:ewrcb"}
    assert "also INPLASY2026050001" in res.reasons[0]
    assert res.checks["duplicate_groups"] == 1
    row = tcs.to_row(CAND, res, "now")
    assert (row["prospero_hits_high"], row["inplasy_hits_high"], row["osf_hits_high"]) == (1, 1, 1)
    assert row["registrations_high_unique"] == 1


def test_one_adjudication_covers_the_whole_group():
    prospero = [("CRD420261510944", TPO_TITLE, "Ongoing", 2026)]
    osf = oc.parse_registration(osf_item("ewrcb", TPO_TITLE))
    cand = {**CAND, "adjudications": {"OSF:ewrcb": "different"}}
    res = run(client(FakeResponse(payload=search_payload(prospero))), FakePubMed(), cand, osf=FakeOsf([osf]))
    assert res.decision == "GO"
    crd = [h for h in res.prospero_hits if h["accession_number"] == "CRD420261510944"][0]
    assert (crd["adjudication"], crd["adjudication_via"]) == ("different", "group")


def test_osf_copy_takes_status_from_prospero_copy():
    # Completed on PROSPERO: the OSF copy must not be assumed ongoing and block the topic.
    prospero = [("CRD42024000001", TPO_TITLE, "Completed", 2024)]
    osf = oc.parse_registration(osf_item("ewrcb", TPO_TITLE, registered="2024-03-01T00:00:00"))
    res = run(client(FakeResponse(payload=search_payload(prospero))), FakePubMed(), osf=FakeOsf([osf]))
    assert res.decision == "PENDING_REVIEW"
    assert res.active_competitors == []
    assert len(res.needs_adjudication) == 1 and res.needs_adjudication[0]["accession_number"] == "CRD42024000001"
    osf_hit = res.osf_hits[0]
    assert (osf_hit["review_status"], osf_hit["status_from"]) == ("Completed", "CRD42024000001")


def test_blocked_group_is_not_also_listed_for_adjudication():
    # PROSPERO copy blocks; a single-drug-looking OSF copy of the same review must not be listed again.
    prospero = [("CRD420261510944", TPO_TITLE, "Ongoing", 2026)]
    osf = oc.parse_registration(osf_item("ewrcb", TPO_TITLE.replace("network meta-analysis", "network meta-analyses")))
    res = run(client(FakeResponse(payload=search_payload(prospero))), FakePubMed(), osf=FakeOsf([osf]))
    assert res.needs_adjudication == []
    assert [h["accession_number"] for h in res.active_competitors] == ["CRD420261510944"]


def test_same_review_when_title_cites_the_other_registration():
    a = {"registry": "PROSPERO", "accession_number": "CRD420261325755", "year_first_published": 2026,
         "title": "FOLFIRINOX versus gemcitabine plus nab-paclitaxel: a meta-analysis"}
    b = {"registry": "OSF", "accession_number": "OSF:43cyk", "year_first_published": 2020,
         "title": "Pancreatic cancer chemotherapy review (PROSPERO CRD420261325755)"}
    assert tcs.same_review(a, b)
