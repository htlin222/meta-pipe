"""Round 4 audit: LLM extraction and risk of bias, screening, full-text retrieval.

Each test reproduces a run that finished cleanly with a wrong result, or a check
that passed on input it should have refused. No network and no live LLM: HTTP is
stubbed and the scripted steps run against a `cmd` backend that prints a canned
answer.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent.parent
REPO = HERE.parent.parent

sys.path.insert(0, str(HERE))


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write(path: Path, cols: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


PICO = textwrap.dedent(
    """
    outcomes:
      primary: "all-cause mortality at 90 days"
    analysis_plan:
      nodes:
        - "PLA placebo"
        - "DRUGA drug A, any dose"
    """
)

ROB_LOW = {k: "Low" for k in ("d1_randomization", "d2_deviations", "d3_missing_data", "d4_measurement",
                              "d5_selective_reporting", "overall")}
ARMS = [{"arm_label": "A", "node": "druga", "n_randomized": 50, "pcr_events": 5, "outcome": "pCR"},
        {"arm_label": "B", "node": "N2", "n_randomized": 50, "pcr_events": 7}]


def _llm_project(tmp_path: Path, rids: list[str], files: dict[str, str] | None = None, pico: str | None = PICO) -> Path:
    """Included records rec0..recN; `files` maps a record to its manifest file_path. The fake model echoes the prompt
    to prompts/<rid>.txt and answers a valid RoB 2 object or arm list."""
    proj = tmp_path / "projects" / "demo"
    for d in ("01_protocol", "03_screening", "04_fulltext/pdfs", "05_extraction/sources/epmc", "08_reviews"):
        (proj / d).mkdir(parents=True, exist_ok=True)
    if pico is not None:
        (proj / "01_protocol/pico.yaml").write_text(pico, encoding="utf-8")
    rows = [{"record_id": rid, "title": f"{rid} randomised trial", "FT_Final_Decision": "include"} for rid in rids]
    _write(proj / "04_fulltext/fulltext_decisions.csv", ["record_id", "title", "FT_Final_Decision"], rows)
    _write(proj / "04_fulltext/manifest.csv", ["record_id", "file_path", "nctid", "year", "source"],
           [{"record_id": rid, "file_path": (files or {}).get(rid, ""), "nctid": "", "year": "2024", "source": "pubmed"}
            for rid in rids])
    _write(proj / "03_screening/screening-database.csv", ["RecordID", "Abstract"],
           [{"RecordID": rid, "Abstract": ""} for rid in rids])
    (tmp_path / "prompts").mkdir(exist_ok=True)
    (tmp_path / "fake_model.py").write_text(textwrap.dedent(
        f"""
        import json, re, sys
        p = sys.stdin.read()
        rid = re.search(r"(rec\\d+)", p).group(1)
        open({str(tmp_path / 'prompts')!r} + "/" + rid + ".txt", "w").write(p)
        print(json.dumps({ROB_LOW!r} if "RoB 2" in p else {ARMS!r}))
        """))
    return proj


def _run_llm_script(tmp_path: Path, script: str, *extra: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "MA_PIPE_ROOT": str(tmp_path), "MA_LLM_BACKEND": "cmd",
           "MA_LLM_CMD": f"{sys.executable} {tmp_path / 'fake_model.py'}"}
    return subprocess.run([sys.executable, str(HERE / script), "--project", "demo", "--workers", "1", *extra],
                          env=env, capture_output=True, text=True, timeout=120, cwd=HERE)


def _epmc(proj: Path, rid: str) -> None:
    (proj / "05_extraction/sources/epmc" / f"{rid}.xml").write_text(
        f"<article><body><p>{rid} methods and results.</p></body></article>")


# --------------------------------------------------------------------------- a PDF that cannot be read

def test_an_unreadable_pdf_is_an_error_not_no_full_text_retrieved(tmp_path):
    """A PDF on disk that pdfplumber could not open was recorded as "No full text retrieved" / "no source text"
    and both scripts exited 0."""
    proj = _llm_project(tmp_path, ["rec0", "rec1"], files={"rec0": "pdfs/rec0.pdf"})
    (proj / "04_fulltext/pdfs/rec0.pdf").write_bytes(b"<html><body>Access denied</body></html>")
    _epmc(proj, "rec1")

    r = _run_llm_script(tmp_path, "assess_rob2.py")
    rows = {x["record_id"]: x for x in csv.DictReader((proj / "08_reviews/rob2_assessment.csv").open(encoding="utf-8"))}
    assert rows["rec0"]["overall"] == "error"
    assert "No full text retrieved" not in rows["rec0"]["overall_rationale"]
    assert "pdfs/rec0.pdf" in rows["rec0"]["overall_rationale"]
    assert rows["rec1"]["overall"] == "Low"
    assert r.returncode != 0 and "rec0" in r.stderr

    r = _run_llm_script(tmp_path, "extract_arms_llm.py")
    rows = list(csv.DictReader((proj / "05_extraction/arms_llm.csv").open(encoding="utf-8")))
    bad = [x for x in rows if x["record_id"] == "rec0"]
    assert len(bad) == 1 and bad[0]["extraction_notes"].startswith("extraction error")
    assert "pdfs/rec0.pdf" in bad[0]["extraction_notes"]
    assert [x["arm_label"] for x in rows if x["record_id"] == "rec1"] == ["A", "B"]
    assert r.returncode != 0 and "rec0" in r.stderr


# --------------------------------------------------------------------------- the project's outcome and nodes

def test_rob2_and_arm_extraction_use_the_projects_outcome_and_nodes(tmp_path):
    """Every project was assessed for pCR in anti-HER2 trials and its arms were mapped to ten HER2 nodes."""
    proj = _llm_project(tmp_path, ["rec0"])
    _epmc(proj, "rec0")

    r = _run_llm_script(tmp_path, "assess_rob2.py")
    assert r.returncode == 0, r.stderr
    prompt = (tmp_path / "prompts/rec0.txt").read_text()
    assert "all-cause mortality at 90 days" in prompt
    assert "pCR" not in prompt and "HER2" not in prompt and "PATHOLOGICAL" not in prompt
    row = next(csv.DictReader((proj / "08_reviews/rob2_assessment.csv").open(encoding="utf-8")))
    assert row["outcome_assessed"] == "all-cause mortality at 90 days"

    r = _run_llm_script(tmp_path, "extract_arms_llm.py")
    assert r.returncode == 0, r.stderr
    prompt = (tmp_path / "prompts/rec0.txt").read_text()
    assert "all-cause mortality at 90 days" in prompt and "DRUGA drug A, any dose" in prompt
    assert "trastuzumab" not in prompt and "HER2" not in prompt and "ypT0" not in prompt and "N1.." not in prompt
    a, b = csv.DictReader((proj / "05_extraction/arms_llm.csv").open(encoding="utf-8"))
    assert a["outcome"] == b["outcome"] == "all-cause mortality at 90 days"  # the run's outcome, not the model's word
    assert a["node"] == "DRUGA" and a["pcr_events"] == "5"
    assert b["node"] == "" and "'N2' is not a node of this project" in b["extraction_notes"]


def test_rob2_and_arm_extraction_stop_without_an_outcome_or_nodes(tmp_path):
    """No protocol and no argument: nothing may be assessed for a default outcome or mapped to default nodes."""
    proj = _llm_project(tmp_path, ["rec0"], pico=None)
    _epmc(proj, "rec0")

    r = _run_llm_script(tmp_path, "assess_rob2.py")
    assert r.returncode != 0 and "no outcome" in r.stderr and "--outcome" in r.stderr
    assert not (proj / "08_reviews/rob2_assessment.csv").exists()

    r = _run_llm_script(tmp_path, "extract_arms_llm.py")
    assert r.returncode != 0 and "no outcome" in r.stderr
    r = _run_llm_script(tmp_path, "extract_arms_llm.py", "--outcome", "relapse")
    assert r.returncode != 0 and "no treatment nodes" in r.stderr and "--no-nodes" in r.stderr
    assert not (proj / "05_extraction/arms_llm.csv").exists() and not (tmp_path / "prompts/rec0.txt").exists()

    # two primary outcomes in the protocol: the run must be told which one
    (proj / "01_protocol/pico.yaml").write_text("outcomes:\n  primary:\n    - name: relapse\n    - name: death\n")
    r = _run_llm_script(tmp_path, "assess_rob2.py")
    assert r.returncode != 0 and "2 primary outcomes" in r.stderr

    # given on the command line, both run
    (tmp_path / "nodes.txt").write_text("# code definition\nPLA\tplacebo\nDRUGA, drug A\n")
    r = _run_llm_script(tmp_path, "assess_rob2.py", "--outcome", "relapse")
    assert r.returncode == 0, r.stderr
    r = _run_llm_script(tmp_path, "extract_arms_llm.py", "--outcome", "relapse", "--nodes-file", str(tmp_path / "nodes.txt"))
    assert r.returncode == 0, r.stderr
    a, b = csv.DictReader((proj / "05_extraction/arms_llm.csv").open(encoding="utf-8"))
    assert a["outcome"] == "relapse" and a["node"] == "DRUGA" and b["node"] == ""
    r = _run_llm_script(tmp_path, "extract_arms_llm.py", "--outcome", "relapse", "--no-nodes")
    assert r.returncode == 0, r.stderr
    a, b = csv.DictReader((proj / "05_extraction/arms_llm.csv").open(encoding="utf-8"))
    assert a["node"] == "" and "not a node" in a["extraction_notes"]
