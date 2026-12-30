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
