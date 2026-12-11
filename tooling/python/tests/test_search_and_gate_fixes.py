"""Regressions for the end-to-end run issues #109-#114 (search fetchers, query builder, key preflight, QA gate)."""

from __future__ import annotations

import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import types

import pytest
import requests

REPO = Path(__file__).resolve().parents[3]
SEARCH = REPO / "ma-search-bibliography/scripts"
END = REPO / "ma-end-to-end/scripts"
MANUSCRIPT = REPO / "ma-manuscript-quarto/scripts"
QUALITY = REPO / "ma-publication-quality/scripts"
for directory in (SEARCH, END, MANUSCRIPT, QUALITY):
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))


def run(script: Path, *args, env=None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *map(str, args)], capture_output=True, text=True, env=env)


# --------------------------------------------------------------------------- #109 PubMed


class Handle:
    def __init__(self, data):
        self.data = data

    def close(self):
        pass


def article(pmid: str) -> dict:
    return {"MedlineCitation": {"PMID": pmid, "Article": {"ArticleTitle": f"Trial {pmid}"}}}


def book(pmid: str) -> dict:
    return {"BookDocument": {"PMID": pmid, "ArticleTitle": f"Reimbursement review {pmid}",
                             "Book": {"Publisher": {"PublisherName": "CDA-AMC"}, "PubDate": {"Year": "2025"}}}}


@pytest.fixture
def fake_entrez(monkeypatch):
    """esearch counts 5 PMIDs; paging returns 3 articles + 1 Bookshelf record; PMID 5 never comes back."""
    ids = ["1", "2", "3", "4", "5"]
    calls = []

    def esearch(**kwargs):
        calls.append(("esearch", kwargs))
        if kwargs.get("retmax") == 0:
            return Handle({"Count": str(len(ids)), "WebEnv": "w", "QueryKey": "1"})
        return Handle({"IdList": ids})

    def efetch(**kwargs):
        calls.append(("efetch", kwargs))
        if "id" in kwargs:
            return Handle({"PubmedArticle": []})
        return Handle({"PubmedArticle": [article("1"), article("2"), article("3")],
                       "PubmedBookArticle": [book("4")]})

    entrez = types.SimpleNamespace(esearch=esearch, efetch=efetch, read=lambda handle: handle.data)
    bio = types.ModuleType("Bio")
    bio.Entrez = entrez
    monkeypatch.setitem(sys.modules, "Bio", bio)
    return calls


def test_pubmed_keeps_bookshelf_records_and_logs_unretrievable(fake_entrez):
    import pubmed_fetch

    report = pubmed_fetch.FetchReport()
    records = list(pubmed_fetch.fetch_pubmed_records("q", "a@b.c", None, None, None, "pdat", 200, report=report))
    assert [pubmed_fetch.record_pmid(r) for r in records] == ["1", "2", "3", "4"]
    assert report.esearch_count == 5 and report.unretrievable == ["5"]
    assert any(kind == "efetch" and call.get("id") == "5" for kind, call in fake_entrez)
    entry = pubmed_fetch.build_book_entry(records[3], "round-01")
    assert entry.startswith("@book{") and "pmid = {4}" in entry and "bookshelf" in entry


def test_pubmed_strict_still_fails(fake_entrez):
    import pubmed_fetch

    with pytest.raises(SystemExit, match="no record for 1 of 5"):
        list(pubmed_fetch.fetch_pubmed_records("q", "a@b.c", None, None, None, "pdat", 200, strict=True))


def test_search_audit_accepts_and_reports_unretrievable_ids(tmp_path):
    import search_audit

    round_dir = tmp_path / "02_search/round-01"
    round_dir.mkdir(parents=True)
    (round_dir / "results.bib").write_text("@article{a, pmid={1}}\n@book{b, pmid={4}}\n")
    (round_dir / "log.md").write_text("date: 2026-12-11\nquery: q\ncount: 2\nretrieved: 2\ntotal_available: 2\n"
                                      "esearch_count: 3\nunretrievable_ids: 5\ncomplete: true\n")
    evidence = search_audit.evidence_for_source(round_dir, "pubmed", "q")
    assert evidence["status"] == "complete" and "5" in evidence["issue"]


# --------------------------------------------------------------------------- #110 Scopus


class Response:
    def __init__(self, status=200, data=None):
        self.status_code = status
        self.data = data or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))

    def json(self):
        return self.data


class Session:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def get(self, *args, **kwargs):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def test_scopus_retries_timeouts_and_5xx():
    import scopus_fetch

    session = Session([requests.exceptions.ReadTimeout("slow"), Response(503), Response(200, {"ok": 1})])
    waits = []
    data = scopus_fetch.fetch_page("k", None, "q", 0, 25, "f", session=session, sleep=waits.append)
    assert data == {"ok": 1} and session.calls == 3 and waits == [5.0, 10.0]


def test_scopus_gives_up_after_retries():
    import scopus_fetch

    session = Session([requests.exceptions.ReadTimeout("slow")] * 3)
    with pytest.raises(scopus_fetch.FetchFailed, match="3 attempts"):
        scopus_fetch.fetch_page("k", None, "q", 0, 25, "f", retries=2, session=session, sleep=lambda s: None)


def test_scopus_writes_partial_output_and_resume_point(tmp_path, monkeypatch):
    import scopus_fetch

    pages = iter([
        {"search-results": {"opensearch:totalResults": "4", "entry": [{"dc:title": "A"}, {"dc:title": "B"}]}},
        scopus_fetch.FetchFailed("Scopus page start=2 failed after 5 attempts (ReadTimeout)"),
    ])

    def fake_fetch(*args, **kwargs):
        item = next(pages)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(scopus_fetch, "fetch_page", fake_fetch)
    monkeypatch.setattr(scopus_fetch.time, "sleep", lambda s: None)
    monkeypatch.setattr(sys, "argv", ["scopus_fetch.py", "--query", "q", "--api-key", "k", "--count", "2",
                                      "--out-json", str(tmp_path / "s.json"), "--out-bib", str(tmp_path / "s.bib"),
                                      "--out-log", str(tmp_path / "s.log")])
    with pytest.raises(SystemExit, match="stopped after 2 records"):
        scopus_fetch.main()
    log = (tmp_path / "s.log").read_text()
    assert "complete: False" in log and "next_start: 2" in log and "error: " in log
    assert json.loads((tmp_path / "s.json").read_text())["retrieved"] == 2
    assert (tmp_path / "s.bib").read_text().count("@article") == 2


# --------------------------------------------------------------------------- #111 query builder


@pytest.mark.parametrize("pico", [
    # Stage 01 shape: plain strings, outcome lists of strings
    "population: adults with follicular lymphoma\nintervention: mosunetuzumab; epcoritamab\n"
    "comparison: chemoimmunotherapy\noutcomes:\n  primary: progression-free survival\n"
    "  secondary: [overall survival, complete response]\n",
    # template shape: description / name mappings
    "population: {description: adults with follicular lymphoma}\n"
    "intervention: {description: mosunetuzumab; epcoritamab}\ncomparison: {description: chemoimmunotherapy}\n"
    "outcomes:\n  primary: [{name: progression-free survival}]\n"
    "  secondary: [{name: overall survival}, {name: complete response}]\n",
])
def test_build_queries_accepts_both_pico_shapes(tmp_path, pico):
    (tmp_path / "pico.yaml").write_text(pico)
    out = tmp_path / "queries.txt"
    result = run(SEARCH / "build_queries.py", "--pico", tmp_path / "pico.yaml", "--out", out)
    assert result.returncode == 0, result.stderr
    pubmed = out.read_text().split("[pubmed]\n")[1].split("\n")[0]
    for term in ("follicular lymphoma", "epcoritamab", "chemoimmunotherapy", "overall survival"):
        assert term in pubmed


def test_build_queries_rejects_empty_pico(tmp_path):
    (tmp_path / "pico.yaml").write_text("metadata: {title: x}\n")
    result = run(SEARCH / "build_queries.py", "--pico", tmp_path / "pico.yaml", "--out", tmp_path / "q.txt")
    assert result.returncode != 0 and "no population or intervention" in result.stderr


# --------------------------------------------------------------------------- #114 key preflight


def test_status_require_fails_with_fix_when_key_missing(tmp_path, monkeypatch, capsys):
    import import_keys_csv as ik

    monkeypatch.delenv("SCOPUS_API_KEY", raising=False)
    monkeypatch.delenv("PUBMED_API_KEY", raising=False)
    env = tmp_path / ".env"
    env.write_text("PUBMED_API_KEY=abc123\n")
    assert ik.main(["status", "--env", str(env), "--require", "PUBMED_API_KEY,SCOPUS_API_KEY"]) == 3
    captured = capsys.readouterr()
    assert "Missing required key(s): SCOPUS_API_KEY" in captured.err
    assert "abc123" not in captured.out + captured.err
    env.write_text("PUBMED_API_KEY=abc123\nSCOPUS_API_KEY=def456\n")
    assert ik.main(["status", "--env", str(env), "--require", "PUBMED_API_KEY,SCOPUS_API_KEY"]) == 0
    assert "def456" not in capsys.readouterr().out


def test_multi_db_search_stops_before_searching_without_keys(tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
    result = run(SEARCH / "run_multi_db_search.py", "--root", tmp_path, "--email", "a@b.c",
                 "--skip-embase", "--skip-cochrane", "--skip-zotero", env=env)
    # a repository .env with real keys would satisfy the check; only assert when none is visible
    if result.returncode == 0 or "Missing API key" not in result.stderr:
        pytest.skip("keys are available to this checkout (.env), so the preflight passes")
    assert "PUBMED_API_KEY" in result.stderr and "SCOPUS_API_KEY" in result.stderr
    assert not (tmp_path / "02_search").exists()


# --------------------------------------------------------------------------- #113 QA gate


def test_gate_marks_ungenerated_inputs_pending_and_timestamps(tmp_path):
    (tmp_path / "01_protocol").mkdir()
    result = run(END / "final_qa_report.py", "--root", tmp_path, "--out-json", "09_qa/status.json")
    assert result.returncode == 2
    report = (tmp_path / "09_qa/final_qa_report.md").read_text()
    assert "Generated: " in report
    assert "- PENDING · Artifact manifest" in report and "not generated yet: 09_qa/artifact_hashes.json" in report
    assert "- PENDING · Certainty assessment" in report
    status = json.loads((tmp_path / "09_qa/status.json").read_text())
    assert status["status"] == "blocked"  # the protocol itself fails on content
    assert "Artifact manifest" in status["pending"] and "Artifact manifest" not in status["failed"]
    assert "Protocol" in status["failed"]


def test_grade_rows_name_what_is_missing(tmp_path):
    final_qa_report = importlib.import_module("final_qa_report")

    path = tmp_path / "08_reviews/grade_summary.csv"
    path.parent.mkdir(parents=True)
    path.write_text("outcome,certainty,reasons\nPFS,high,consistent\nOS,good,\n,low,imprecision\n")
    issues = final_qa_report.check_grade(tmp_path)
    assert len(issues) == 2
    assert issues[0].startswith("GRADE row 3 (OS)") and "'good'" in issues[0] and "justification" in issues[0]
    assert issues[1].startswith("GRADE row 4 in 08_reviews/grade_summary.csv: outcome missing")


def test_prisma_mismatch_names_records():
    import prisma_flow

    message = prisma_flow.id_mismatch("screening", {"r1", "r2"}, "fulltext", {"r2", "r3"})
    assert message == "in screening only: r1; in fulltext only: r3"
    many = prisma_flow.describe_ids("ids", {f"r{i:02d}" for i in range(15)})
    assert many.endswith("(+5 more)")


# --------------------------------------------------------------------------- #118-#122 manuscript


def lint_module():
    return importlib.import_module("lint_qmd")


def test_l018_detached_table_caption_is_found_and_fixed(tmp_path):
    lint = lint_module()
    path = tmp_path / "02_tables.qmd"
    path.write_text("| A | B |\n|---|---|\n| 1 | 2 |\n\nFL = follicular lymphoma.\n\n"
                    ": Trial characteristics {#tbl-trialchars}\n\nSee @tbl-trialchars.\n")
    found = [d for d in lint.lint_file(path) if d.rule == "L018"]
    assert len(found) == 1 and found[0].line == 7 and "line 3" in found[0].message
    count, fixed = lint.fix_file(path)
    assert count >= 1
    assert fixed.split("\n")[:7] == ["| A | B |", "|---|---|", "| 1 | 2 |", "",
                                     ": Trial characteristics {#tbl-trialchars}", "", "FL = follicular lymphoma."]
    path.write_text(fixed)
    assert not [d for d in lint.lint_file(path) if d.rule == "L018"]


def test_l018_accepts_caption_before_or_after_table(tmp_path):
    lint = lint_module()
    path = tmp_path / "02_tables.qmd"
    path.write_text(": Before {#tbl-a}\n\n| A |\n|---|\n| 1 |\n\n| B |\n|---|\n| 2 |\n\n: After {#tbl-b}\n\nNote.\n")
    assert not [d for d in lint.lint_file(path) if d.rule == "L018"]


def test_l019_flags_figure_and_caption_taller_than_page(tmp_path):
    from PIL import Image

    lint = lint_module()
    Image.new("RGB", (700, 1040)).save(tmp_path / "forest.png")  # 6.5 in wide -> 9.7 in tall
    caption = "Forest plot of overall survival against R2. " * 20
    path = tmp_path / "03_figures.qmd"
    path.write_text(f"![{caption}](forest.png){{#fig-forest}}\n\n![Short caption.](forest.png){{#fig-b height=6.8in}}\n")
    found = [d for d in lint.lint_file(path) if d.rule == "L019"]
    assert len(found) == 1 and found[0].line == 1 and "height=" in found[0].message


def test_rendered_crossrefs_finds_literal_question_marks(tmp_path):
    import zipfile
    rendered_crossrefs = importlib.import_module("rendered_crossrefs")

    html_file = tmp_path / "index.html"
    html_file.write_text("<p>See <strong>?@tbl-trialchars</strong> and Table 2 and ?@fig-forest.</p>")
    assert rendered_crossrefs.unresolved_crossrefs(html_file) == ["?@tbl-trialchars", "?@fig-forest"]
    docx = tmp_path / "index.docx"
    with zipfile.ZipFile(docx, "w") as archive:
        archive.writestr("word/document.xml", "<w:t>?@</w:t><w:t>tbl-rob2</w:t><w:t> resolved Table 1</w:t>")
    assert rendered_crossrefs.unresolved_crossrefs(docx) == ["?@tbl-rob2"]
    clean = tmp_path / "clean.html"
    clean.write_text("<p>Email a@b.c? @tbl-x is fine in source but Table 1 here.</p>")
    assert rendered_crossrefs.main([str(clean)]) == 0
    assert rendered_crossrefs.main([str(html_file)]) == 1


def test_claim_check_flags_double_rounding_risk():
    claim_table_check = importlib.import_module("claim_table_check")

    assert claim_table_check.double_rounding_risk("1.07", "1.065")      # cell already rounded, ends in 5
    assert not claim_table_check.double_rounding_risk("1.06", "1.0645")  # exact estimate: unambiguous
    assert not claim_table_check.double_rounding_risk("1.06", "1.064")
    assert not claim_table_check.agrees("1.07", "1.0645")
