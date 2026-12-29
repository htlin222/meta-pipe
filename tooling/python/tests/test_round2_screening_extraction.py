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
                     "extracted_data": {"events": 12, "total": 60}}]
