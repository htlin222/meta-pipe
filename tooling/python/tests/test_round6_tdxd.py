"""Pipeline problems found by rerunning projects/tdxd-neoadjuvant-bc on the current pipeline.

Each test reproduces a documented command that could not do its job on a real project.
No live LLM.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[3]
PY = REPO / "tooling/python"
sys.path.insert(0, str(PY))
sys.path.insert(0, str(REPO / "ma-end-to-end/scripts"))


def put(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def read_rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


# --- Stage 04b: a study known only from its registry record ------------------------------------

def test_saved_registry_record_can_be_adjudicated(tmp_path, monkeypatch):
    """TALENT was found in ClinicalTrials.gov and has no publication: its report is the registry
    record, saved in the project and named in the manifest. Status `registry_only` forced
    `not_retrieved` on every run and discarded the documented adjudication, so a study the review
    includes could not be an included report. A registry row with no saved record stays not retrieved."""
    import ai_screen

    put(tmp_path / "01_protocol/eligibility.md", "Prospective studies.")
    put(tmp_path / "05_extraction/registry/NCT1.json", "{}")
    put(tmp_path / "04_fulltext/manifest.csv",
        "record_id,title,file_path,retrieval_status\n"
        "NCT1,Saved record,05_extraction/registry/NCT1.json,registry_only\n"
        "NCT2,No saved record,,registry_only\n")
    fields = ["record_id", "title", "FT_Adjudicated_Decision", "FT_Adjudication_Reason", "FT_Adjudication_Code"]
    with (tmp_path / "04_fulltext/fulltext_decisions.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for rid in ("NCT1", "NCT2"):
            writer.writerow({"record_id": rid, "title": rid, "FT_Adjudicated_Decision": "include",
                             "FT_Adjudication_Reason": "registry record read; see evidence summary"})
    monkeypatch.setattr(ai_screen.llm_backend, "record_use", lambda *a, **k: None)
    for reviewer in (1, 2):
        ai_screen.run_fulltext_screening(SimpleNamespace(project="fixture", reviewer=reviewer, workers=1), tmp_path)
    rows = {r["record_id"]: r for r in read_rows(tmp_path / "04_fulltext/fulltext_decisions.csv")}
    assert rows["NCT1"]["FT_Final_Decision"] == "include"
    # the reviewers could not read a JSON record: the inclusion rests on the adjudication alone
    assert rows["NCT1"]["FT_Reviewer1_Decision"] == rows["NCT1"]["FT_Reviewer2_Decision"] == "unclear"
    assert rows["NCT2"]["FT_Final_Decision"] == "not_retrieved"


# --- Stage 05: validate_extraction.py on an arm-level sheet -------------------------------------

def test_arm_level_extraction_is_not_all_duplicates():
    """One row per arm repeats the study_id by design. The validator called every second arm a
    duplicate, so no NMA extraction (and not the repository's own fixture) could pass it."""
    from validate_extraction import validate

    fixture = read_rows(REPO / "tests/fixtures/05_extraction/extraction.csv")
    assert not [i for i in validate(fixture, list(fixture[0]), ["study_id"]) if "duplicate" in i]

    headers = ["study_id", "treatment", "events", "n"]
    arms = [{"study_id": "T1", "treatment": "A", "events": "1", "n": "9"},
            {"study_id": "T1", "treatment": "B", "events": "2", "n": "9"}]
    assert validate(arms, headers, ["study_id"]) == []
    twice = validate(arms + [dict(arms[0])], headers, ["study_id"])
    assert len(twice) == 1 and "duplicate study_id 'T1' with the same treatment" in twice[0]
    # one row per study: a repeated study_id is still the duplicate
    wide = [{"study_id": "S1", "n_total": "10"}, {"study_id": "S1", "n_total": "12"}]
    assert any("duplicate study_id 'S1' (first at row 1)" in i for i in validate(wide, ["study_id", "n_total"], []))
