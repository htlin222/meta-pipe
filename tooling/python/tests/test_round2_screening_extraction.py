"""Round 2 fail-open fixes in screening and extraction.

Each test reproduces a run that finished and looked normal while the result was
wrong, not computed, or a gate did not block: issues #73, #87, #90, #101, #105.
No live LLM: the `cmd` backend runs a stub command.
"""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[3]
PY = REPO / "tooling/python"
EXTRACTION = REPO / "ma-data-extraction/scripts"


def put(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def run(script: Path, *args, env=None, cwd=None):
    return subprocess.run(
        [sys.executable, str(script), *map(str, args)],
        capture_output=True, text=True, env={**os.environ, **(env or {})}, cwd=cwd,
    )


def bib(ids) -> str:
    return "".join(f"@article{{{r},\n  title = {{Report {r}}}\n}}\n" for r in ids)


# --- #73: the conflict resolver reads the corpus of the round it resolves ---------

DECISIONS = (
    "RecordID,Reviewer1_Decision,Reviewer2_Decision,Final_Decision,Final_Reason\n"
    "r1,include,include,,\n"
    "r2,exclude,exclude,,\n"
)


def resolver_project(tmp_path: Path) -> Path:
    proj = tmp_path / "projects" / "p"
    put(proj / "02_search/round-01/dedupe.bib", bib(["r1", "r2"]))
    put(proj / "03_screening/round-01/decisions.csv", DECISIONS)
    return proj


def resolve(tmp_path: Path, *args):
    return run(PY / "resolve_screening_conflicts.py", "--project", "p", *args,
               env={"MA_PIPE_ROOT": str(tmp_path)})


def test_resolver_uses_the_selected_rounds_corpus(tmp_path):
    proj = resolver_project(tmp_path)
    # A later round with a different corpus must not be picked up for round-01.
    put(proj / "02_search/round-03/dedupe.bib", bib(["other"]))
    done = resolve(tmp_path, "--round", "round-01")
    assert done.returncode == 0, done.stdout + done.stderr
    included = (proj / "03_screening/round-01/included.bib").read_text()
    assert "r1" in included and "other" not in included and "r2" not in included


def test_resolver_checks_the_corpus_before_rewriting_decisions(tmp_path):
    proj = resolver_project(tmp_path)
    (proj / "02_search/round-01/dedupe.bib").unlink()
    done = resolve(tmp_path, "--round", "round-01")
    assert done.returncode != 0
    assert "round-01" in done.stderr and "dedupe.bib" in done.stderr
    assert (proj / "03_screening/round-01/decisions.csv").read_text() == DECISIONS


# --- #87: a source row that cites nothing is not evidence ------------------------

SOURCE_HEADER = "study_id,record_id,file_path,page_reference,notes\n"


def validate_sources(tmp_path: Path, source_rows: str):
    put(tmp_path / "extraction.csv", "study_id\nS01\n")
    put(tmp_path / "source.csv", SOURCE_HEADER + source_rows)
    done = run(EXTRACTION / "validate_sources.py",
               "--extraction", tmp_path / "extraction.csv",
               "--source-csv", tmp_path / "source.csv",
               "--source-db", tmp_path / "none.sqlite",
               "--out", tmp_path / "result.md", "--out-json", tmp_path / "result.json")
    return done, json.loads((tmp_path / "result.json").read_text())


def test_blank_provenance_row_is_not_a_source(tmp_path):
    done, summary = validate_sources(tmp_path, "S01,,,,\n")
    assert done.returncode == 2
    assert summary["studies_missing_source"] == ["S01"]
    assert summary["sources_missing_provenance"] == ["S01"]
    assert "- S01" in (tmp_path / "result.md").read_text()


def test_page_reference_alone_is_not_provenance(tmp_path):
    done, summary = validate_sources(tmp_path, "S01,,,Table 2,\n")
    assert done.returncode == 2 and summary["sources_missing_provenance"] == ["S01"]


@pytest.mark.parametrize("row", [
    "S01,,https://clinicaltrials.gov/study/NCT01234567,Results,\n",   # URL-only source
    "S01,,,Table 2,https://example.org/label.pdf\n",                  # URL in the notes
    "S01,PMID:12345678,,p. 4,\n",                                     # external identifier
])
def test_url_and_identifier_only_sources_still_count(tmp_path, row):
    done, summary = validate_sources(tmp_path, row)
    assert done.returncode == 0, done.stdout + done.stderr
    assert summary["studies_missing_source"] == [] and summary["missing_files"] == 0


def test_local_file_source_still_counts_and_is_checked(tmp_path):
    put(tmp_path / "pdfs/S01.pdf", "x")
    done, summary = validate_sources(tmp_path, "S01,,pdfs/S01.pdf,p. 4,\n")
    assert done.returncode == 0 and summary["studies_missing_source"] == []
    done, summary = validate_sources(tmp_path, "S01,,pdfs/gone.pdf,p. 4,\n")
    assert done.returncode == 2 and summary["missing_files"] == 1


# --- #90: an LLM answer of the wrong JSON shape is a per-record schema error ------

def llm_extract(tmp_path: Path, stub: str, records=("S01",)):
    """Run llm_extract_cli.py with a stub `cmd` backend that prints `stub`."""
    put(tmp_path / "input.jsonl", "".join(
        json.dumps({"record_id": r, "text": "12 events among 60 participants", "error": None}) + "\n"
        for r in records))
    put(tmp_path / "data.md", "- `events`\n- `total`\n")
    answer = put(tmp_path / "answer.txt", stub)
    done = run(PY / "llm_extract_cli.py", "--pdf-jsonl", tmp_path / "input.jsonl",
               "--data-dict", tmp_path / "data.md", "--out-jsonl", tmp_path / "output.jsonl",
               "--cli", "cmd", "--workers", "1",
               env={"MA_LLM_CMD": f"cat {answer}", "PYTHONIOENCODING": "utf-8"})
    out = tmp_path / "output.jsonl"
    rows = [json.loads(line) for line in out.read_text().splitlines()] if out.exists() else []
    return done, rows


@pytest.mark.parametrize("stub", ["null", "[]", "[{\"events\": 12}]", "12", "{}", "{\"mortality\": 3}"])
def test_wrong_shaped_llm_answer_is_a_schema_error_for_every_record(tmp_path, stub):
    done, rows = llm_extract(tmp_path, stub, records=("S01", "S02"))
    assert "Traceback" not in done.stderr
    assert done.returncode != 0
    assert [r["record_id"] for r in rows] == ["S01", "S02"]      # no record left without a disposition
    for row in rows:
        assert row["status"] == "schema_error" and row["extracted_data"] is None
        assert row["error"].startswith("Schema error")


def test_valid_llm_extraction_still_succeeds(tmp_path):
    done, rows = llm_extract(tmp_path, '```json\n{"events": 12, "total": 60}\n```')
    assert done.returncode == 0, done.stdout + done.stderr
    assert rows == [{"record_id": "S01", "status": "success", "error": None,
                     "extracted_data": {"events": 12, "total": 60},
                     "fields_not_returned": [], "source_note": ""}]  # two keys added in round 5


# --- #101: a full-text vote is bound to the file it was made on -------------------

sys.path.insert(0, str(PY))
sys.path.insert(0, str(REPO / "ma-end-to-end/scripts"))

FT_DECISIONS = "04_fulltext/fulltext_decisions.csv"
ELIGIBLE = "Randomised trial in adults. Meets the protocol."
AMENDED = "Amended report: animal study, fails eligibility."


def read_rows(path: Path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


@pytest.fixture
def fulltext(tmp_path, monkeypatch):
    """A one-report project screened by the real code path through a stub `cmd`
    backend: the reviewer excludes a report whose text says it fails eligibility."""
    import ai_screen
    import extract_pdf_text

    put(tmp_path / "01_protocol/eligibility.md", "Adult RCTs only.")
    put(tmp_path / "04_fulltext/manifest.csv",
        "record_id,title,file_path,retrieval_status\nr1,Study 1,pdf/r1.pdf,retrieved\n")
    put(tmp_path / "04_fulltext/pdf/r1.pdf", ELIGIBLE)
    stub = put(tmp_path / "reviewer.sh", (
        "if grep -q 'fails eligibility'; then\n"
        "  printf 'DECISION: EXCLUDE\\nREASON: animal study\\nCONFIDENCE: HIGH\\nEXCLUSION_CODE: S3\\n'\n"
        "else\n"
        "  printf 'DECISION: INCLUDE\\nREASON: meets criteria\\nCONFIDENCE: HIGH\\nEXCLUSION_CODE: NONE\\n'\n"
        "fi\n"))
    monkeypatch.setenv("MA_LLM_BACKEND", "cmd")
    monkeypatch.setenv("MA_LLM_CMD", f"sh {stub}")
    monkeypatch.setattr(extract_pdf_text, "extract_text_from_pdf",
                        lambda path, max_pages=None: {"text": Path(path).read_text(), "error": None})
    monkeypatch.setattr(ai_screen.llm_backend, "record_use", lambda *a, **k: None)

    def screen(*reviewers):
        for reviewer in reviewers:
            ai_screen.run_fulltext_screening(
                SimpleNamespace(project="fixture", reviewer=reviewer, workers=1), tmp_path)
        return read_rows(tmp_path / FT_DECISIONS)[0]

    return SimpleNamespace(root=tmp_path, screen=screen)


def test_replaced_full_text_is_screened_again(fulltext):
    assert fulltext.screen(1, 2)["FT_Final_Decision"] == "include"
    put(fulltext.root / "04_fulltext/pdf/r1.pdf", AMENDED)

    row = fulltext.screen(1)
    # Reviewer 2's vote was made on the earlier file: it cannot finalise anything.
    assert row["FT_Reviewer1_Decision"] == "exclude" and row["FT_Reviewer2_Decision"] == ""
    assert row["FT_Final_Decision"] == "pending"
    row = fulltext.screen(2)
    assert (row["FT_Final_Decision"], row["FT_Exclusion_Code"]) == ("exclude", "S3")

    # The earlier decision is kept as evidence, once.
    log = read_rows(fulltext.root / "04_fulltext/fulltext_decisions_superseded.csv")
    assert len(log) == 1
    assert log[0]["FT_Final_Decision"] == "include" and log[0]["FT_Reviewer2_Decision"] == "include"
    assert log[0]["FT_Reviewer1_Source_SHA256"] != log[0]["current_source_sha256"]


def test_unchanged_full_text_keeps_its_votes(fulltext):
    fulltext.screen(1, 2)
    before = (fulltext.root / FT_DECISIONS).read_text()
    assert fulltext.screen(1, 2)["FT_Final_Decision"] == "include"
    assert (fulltext.root / FT_DECISIONS).read_text() == before
    assert not (fulltext.root / "04_fulltext/fulltext_decisions_superseded.csv").exists()


def test_adjudication_of_stale_votes_is_set_aside_not_lost(fulltext):
    rows = [fulltext.screen(1, 2)]
    rows[0].update(FT_Adjudicated_Decision="include", FT_Adjudication_Reason="Checked Table 1 by hand")
    with (fulltext.root / FT_DECISIONS).open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    put(fulltext.root / "04_fulltext/pdf/r1.pdf", AMENDED)

    row = fulltext.screen(1)
    assert row["FT_Adjudicated_Decision"] == "" and row["FT_Final_Decision"] == "pending"
    log = read_rows(fulltext.root / "04_fulltext/fulltext_decisions_superseded.csv")
    assert log[0]["FT_Adjudication_Reason"] == "Checked Table 1 by hand"


def test_gate_rejects_votes_on_a_replaced_full_text(fulltext):
    from validate_stage_transition import load_fulltext_decisions

    fulltext.screen(1, 2)
    assert load_fulltext_decisions(fulltext.root / FT_DECISIONS) == ({"r1": "include"}, [])
    put(fulltext.root / "04_fulltext/pdf/r1.pdf", AMENDED)      # replaced, screening not re-run
    _, issues = load_fulltext_decisions(fulltext.root / FT_DECISIONS)
    assert len(issues) == 2 and all("r1: full text changed" in issue for issue in issues)


# --- #105: Stage 05 and strict PRISMA apply one report-to-study contract -----------

END = REPO / "ma-end-to-end/scripts"
sys.path.insert(0, str(REPO / "ma-manuscript-quarto/scripts"))


def mapped_project(root: Path, study_map: str) -> set:
    """Two extracted studies (r1 -> S01, r2 -> S02) plus a secondary included report r3."""
    put(root / "04_fulltext/fulltext_decisions.csv",
        "record_id,FT_Final_Decision,FT_Exclusion_Code\n"
        "r1,include,NONE\nr2,include,NONE\nr3,include,NONE\n")
    put(root / "05_extraction/extraction.csv",
        "record_id,study_id,source_locator\nr1,S01,Table 1\nr2,S02,Table 2\n")
    put(root / "05_extraction/study_map.csv", "record_id,study_id\n" + study_map)
    return {"r1", "r2", "r3"}


def stage05_gate(root: Path):
    return run(END / "validate_stage_transition.py", "--root", root, "--from-stage", "04b", "--to-stage", "05",
               "--out", root / "09_qa/transition.md", "--out-json", root / "09_qa/transition.json")


def test_single_secondary_report_link_passes_both(tmp_path):
    import prisma_flow

    included = mapped_project(tmp_path, "r3,S01\n")
    assert stage05_gate(tmp_path).returncode == 0
    assert prisma_flow.study_ids_for_reports(tmp_path, included) == {"S01", "S02"}


def test_conflicting_report_links_fail_stage05_as_they_fail_prisma(tmp_path):
    import prisma_flow
    import stage_assertions as sa
    from validate_stage_transition import extraction_coverage

    included = mapped_project(tmp_path, "r3,S01\nr3,S02\n")
    assert prisma_flow.study_ids_for_reports(tmp_path, included) is None      # strict PRISMA rejects it
    assert "r3" in prisma_flow.mapping_problems(tmp_path, included)

    issues = extraction_coverage(tmp_path, included)[1]
    assert len(issues) == 1 and "Report r3" in issues[0] and "S01, S02" in issues[0]
    done = stage05_gate(tmp_path)
    assert done.returncode != 0
    assert "Report r3 is linked to more than one study" in (tmp_path / "09_qa/transition.md").read_text()
    assert any(code == "A05.1" and "r3" in text for code, text in sa.check_extraction(tmp_path, {}))


def test_report_extracted_under_one_study_and_mapped_to_another_fails(tmp_path):
    from validate_stage_transition import extraction_coverage

    included = mapped_project(tmp_path, "r3,S01\nr2,S01\n")      # r2 is S02 in extraction.csv
    assert any("Report r2" in issue for issue in extraction_coverage(tmp_path, included)[1])
