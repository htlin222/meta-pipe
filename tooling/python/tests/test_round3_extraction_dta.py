"""Round 3 audit, data extraction / risk of bias / diagnostic test accuracy.

Each test reproduces a run that finished cleanly with a wrong result, or a check
that passed on input it should have refused. No live LLM: the scripted steps run
against a `cmd` backend that prints a canned answer.
"""

from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent.parent
REPO = HERE.parent.parent
DTA = REPO / "ma-diagnostic-accuracy" / "assets" / "r"

sys.path.insert(0, str(HERE))


def _write(path: Path, cols: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def _llm_project(tmp_path: Path, answers: dict[str, object]) -> Path:
    """A project whose included records rec0..recN each have full text; the fake model answers per record."""
    proj = tmp_path / "projects" / "demo"
    for d in ("03_screening", "04_fulltext", "05_extraction/sources/epmc", "08_reviews"):
        (proj / d).mkdir(parents=True, exist_ok=True)
    rows = [{"record_id": rid, "title": f"{rid} randomised trial", "FT_Final_Decision": "include"} for rid in answers]
    _write(proj / "04_fulltext/fulltext_decisions.csv", ["record_id", "title", "FT_Final_Decision"], rows)
    _write(proj / "04_fulltext/manifest.csv", ["record_id", "file_path", "nctid", "year", "source"],
           [{"record_id": r["record_id"], "file_path": "", "nctid": "", "year": "2024", "source": "pubmed"} for r in rows])
    _write(proj / "03_screening/screening-database.csv", ["RecordID", "Abstract"],
           [{"RecordID": r["record_id"], "Abstract": ""} for r in rows])
    for rid in answers:
        (proj / "05_extraction/sources/epmc" / f"{rid}.xml").write_text(
            f"<article><body><p>{rid} methods and results.</p></body></article>")
    (tmp_path / "answers.json").write_text(json.dumps(answers))
    (tmp_path / "fake_model.py").write_text(textwrap.dedent(
        f"""
        import json, re, sys
        rid = re.search(r"(rec\\d+)", sys.stdin.read()).group(1)
        a = json.load(open({str(tmp_path / 'answers.json')!r}))[rid]
        print(a if isinstance(a, str) else json.dumps(a))
        """))
    return proj


def _run_llm_script(tmp_path: Path, script: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "MA_PIPE_ROOT": str(tmp_path), "MA_LLM_BACKEND": "cmd",
           "MA_LLM_CMD": f"{sys.executable} {tmp_path / 'fake_model.py'}"}
    return subprocess.run([sys.executable, str(HERE / script), "--project", "demo", "--workers", "1"],
                          env=env, capture_output=True, text=True, timeout=120, cwd=HERE)


# --------------------------------------------------------------------------- RoB 2 overall judgement

def _rob(d1="Low", d2="Low", d3="Low", d4="Low", d5="Low", overall="Low") -> dict:
    return {"d1_randomization": d1, "d2_deviations": d2, "d3_missing_data": d3, "d4_measurement": d4,
            "d5_selective_reporting": d5, "overall": overall, "overall_rationale": "as judged"}


def test_rob2_overall_follows_the_domains_and_a_missing_domain_is_not_low(tmp_path):
    """The model's "overall" was copied as written: Low with a High domain, Low with a domain missing."""
    no_d4 = _rob()
    del no_d4["d4_measurement"]
    proj = _llm_project(tmp_path, {
        "rec0": _rob(d2="High", overall="Low"),              # any High -> High
        "rec1": _rob(d4="Some concerns", overall="Low"),     # not all Low -> Some concerns
        "rec2": no_d4,                                       # a domain the model left out
        "rec3": "I could not find the methods section.",    # no JSON at all
        "rec4": _rob(d1="Some concerns", d4="Some concerns", overall="High"),  # allowed: raised by the assessor
        "rec5": _rob(d3="Unclear", overall="Low"),           # not a RoB 2 judgement
        "rec6": _rob(d1="low", overall="low risk"),          # spelling variants of a valid answer
    })
    r = _run_llm_script(tmp_path, "assess_rob2.py")
    rows = {x["record_id"]: x for x in csv.DictReader((proj / "08_reviews/rob2_assessment.csv").open(encoding="utf-8"))}
    assert rows["rec0"]["overall"] == "High"
    assert rows["rec1"]["overall"] == "Some concerns"
    assert "RoB 2 rule" in rows["rec1"]["overall_rationale"]
    assert rows["rec2"]["overall"] == "error" and "d4_measurement" in rows["rec2"]["overall_rationale"]
    assert rows["rec3"]["overall"] == "error"
    assert rows["rec4"]["overall"] == "High"
    assert rows["rec5"]["overall"] == "error" and "d3_missing_data" in rows["rec5"]["overall_rationale"]
    assert rows["rec6"]["overall"] == "Low" and rows["rec6"]["d1_randomization"] == "Low"
    assert r.returncode != 0 and "rec2" in r.stderr and "rec3" in r.stderr  # written, then reported as failed


# --------------------------------------------------------------------------- arm extraction: impossible numbers

def test_arm_extraction_blanks_numbers_that_cannot_be_reported_counts(tmp_path):
    """"not reported", 22.5 and 60 events among 50 patients were all written as `reported_count`."""
    arm = {"arm_label": "A", "node": "N2", "n_randomized": 50}
    proj = _llm_project(tmp_path, {
        "rec0": [arm | {"pcr_events": 60, "pcr_pct": 45.0}],                 # more events than patients
        "rec1": [arm | {"pcr_events": "not reported", "pcr_pct": "45%"}],   # words in a count cell
        "rec2": [arm | {"pcr_events": 22.5, "pcr_pct": 140}],                # a multiplied-out count, an impossible %
        "rec3": [arm | {"pcr_events": "22", "n_randomized": "1,050", "pcr_pct": "NR"}],  # a real reported count
        "rec4": "The report gives no arm-level data.",                      # nothing to parse
    })
    r = _run_llm_script(tmp_path, "extract_arms_llm.py")
    rows = {x["record_id"]: x for x in csv.DictReader((proj / "05_extraction/arms_llm.csv").open(encoding="utf-8"))}
    assert rows["rec0"]["pcr_events"] == "" and rows["rec0"]["pcr_derivation"] == "pct_only_no_count"
    assert "exceeds the arm size 50" in rows["rec0"]["extraction_notes"]
    assert rows["rec1"]["pcr_events"] == "" and rows["rec1"]["pcr_pct"] == "45"
    assert rows["rec1"]["pcr_derivation"] == "pct_only_no_count"
    assert rows["rec2"]["pcr_events"] == "" and rows["rec2"]["pcr_pct"] == ""
    assert rows["rec2"]["pcr_derivation"] == "unavailable" and "not a count" in rows["rec2"]["extraction_notes"]
    assert rows["rec3"]["pcr_events"] == "22" and rows["rec3"]["n_randomized"] == "1050"
    assert rows["rec3"]["pcr_derivation"] == "reported_count" and "BLANK" not in rows["rec3"]["extraction_notes"]
    assert r.returncode != 0 and "rec4" in r.stderr  # a report that gave no arms is a failure, after the file is written
