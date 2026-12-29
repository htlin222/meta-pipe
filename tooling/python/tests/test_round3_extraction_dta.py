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
    # assess_rob2.py and extract_arms_llm.py take the outcome and the nodes from the protocol
    (proj / "01_protocol").mkdir(parents=True, exist_ok=True)
    (proj / "01_protocol/pico.yaml").write_text(
        'outcomes:\n  primary: "pCR"\nanalysis_plan:\n  nodes: ["N1 control", "N2 experimental"]\n')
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


# --------------------------------------------------------------------------- extraction validator

def _validate(tmp_path: Path, header: str, line: str, data_dict: Path) -> subprocess.CompletedProcess:
    (tmp_path / "e.csv").write_text(header + "\n" + line + "\n", encoding="utf-8")
    return subprocess.run([sys.executable, str(HERE / "validate_extraction.py"), "--csv", str(tmp_path / "e.csv"),
                           "--data-dict", str(data_dict), "--out-md", str(tmp_path / "report.md")],
                          capture_output=True, text=True, timeout=60, cwd=HERE)


def test_validator_reads_the_templates_critical_fields_and_refuses_a_missing_dictionary(tmp_path):
    """The shipped template lists 11 critical fields under '## ...'; only '### ...' was read, so 1 was checked."""
    template = REPO / "ma-data-extraction" / "templates" / "prognostic_factor.md"
    header = ("study_id,record_id,n_total,n_exposed,n_unexposed,events_exposed,events_unexposed,"
              "effect_estimate,ci_lower,ci_upper,outcome_name")
    r = _validate(tmp_path, header, "S1,r1,100,50,50,20,10,,,,death", template)
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert r.returncode == 2 and "Critical fields checked**: 11" in report
    assert "missing critical field 'effect_estimate'" in report

    r = _validate(tmp_path, header, "S1,r1,100,50,50,20,10,1.5,1.1,2.0,death", tmp_path / "no_such_dictionary.md")
    assert r.returncode != 0 and "not found" in r.stderr
    (tmp_path / "empty.md").write_text("# Data dictionary\n\n`study_id`\n", encoding="utf-8")
    r = _validate(tmp_path, header, "S1,r1,100,50,50,20,10,1.5,1.1,2.0,death", tmp_path / "empty.md")
    assert r.returncode != 0 and "No critical fields" in r.stderr


def test_validator_flags_more_events_than_participants(tmp_path):
    from validate_extraction import validate

    headers = ["study_id", "events_exposed", "n_exposed", "pcr_control_n", "pcr_control_total"]
    rows = [dict(zip(headers, ["S1", "60", "50", "10", "40"])), dict(zip(headers, ["S2", "20", "50", "41", "40"])),
            dict(zip(headers, ["S3", "20", "50", "NR", "40"]))]
    issues = validate(rows, headers, ["study_id"])
    assert len(issues) == 2
    assert any(i.startswith("S1") and "events_exposed" in i for i in issues)
    assert any(i.startswith("S2") and "pcr_control_n" in i for i in issues)


# --------------------------------------------------------------------------- time-point selection

def test_timepoint_selection_refuses_two_rows_for_one_arm_and_time(tmp_path):
    """Two arms mapped to one treatment label: the second (42 patients) was dropped, exit 0, nothing reported."""
    src = tmp_path / "in.csv"
    src.write_text("study,treatment,outcome,timepoint,mean,sd,n\n"
                   "T1,Steroid,pain,6 weeks,3.1,1.0,40\n"
                   "T1,Steroid,pain,42 days,4.4,1.2,42\n"
                   "T1,Placebo,pain,6 weeks,5.0,1.1,41\n", encoding="utf-8")
    script = REPO / "ma-data-extraction" / "scripts" / "select_timepoints.py"
    cmd = [sys.executable, str(script), "--input", str(src), "--window", "short:0-13:13", "--out-dir", str(tmp_path / "out")]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert r.returncode == 2 and "lines 2, 3" in r.stderr and "Steroid" in r.stderr
    assert not (tmp_path / "out" / "short.csv").exists()

    src.write_text(src.read_text(encoding="utf-8").replace("T1,Steroid,pain,42 days", "T1,Steroid high,pain,42 days"), encoding="utf-8")
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert len(list(csv.DictReader((tmp_path / "out" / "short.csv").open(encoding="utf-8")))) == 3


# --------------------------------------------------------------------------- diagnostic test accuracy (R)

RSCRIPT = shutil.which("Rscript")


def _has_r_pkgs(*pkgs: str) -> bool:
    if not RSCRIPT:
        return False
    expr = "q(status = as.integer(!all(sapply(c(%s), requireNamespace, quietly = TRUE))))" % ",".join(
        f'"{p}"' for p in pkgs)
    return subprocess.run([RSCRIPT, "-e", expr], capture_output=True).returncode == 0


def _dta(tmp_path: Path, script: str, table: str, env: dict | None = None) -> subprocess.CompletedProcess:
    (tmp_path / "in.csv").write_text("study,test,TP,FP,FN,TN\n" + textwrap.dedent(table).strip() + "\n", encoding="utf-8")
    return subprocess.run([RSCRIPT, str(DTA / script), "in.csv", "t"], cwd=tmp_path, capture_output=True, text=True,
                          timeout=240, env={**os.environ, **(env or {})})


def _table(path: Path) -> dict[str, dict]:
    return {r["test"]: r for r in csv.DictReader(path.open(encoding="utf-8"))}


@pytest.mark.skipif(not _has_r_pkgs("lme4", "mada", "ggplot2"), reason="R packages not available")
def test_dta_singular_glmm_is_kept_and_a_fallback_names_its_continuity_correction(tmp_path):
    """A singular fit was treated as non-convergence: 87/89 true positives were reported as sensitivity 0.945
    by the normal approximation after 0.5 was added to every cell, with no word of the correction."""
    r = _dta(tmp_path, "dta_01_bivariate.R", """
        s1,sparse,12,1,0,40
        s2,sparse,19,0,1,55
        s3,sparse,10,2,0,30
        s4,sparse,15,0,0,61
        s5,sparse,22,3,1,80
        s6,sparse,9,0,0,25
        s1,perfect,20,0,0,50
        s2,perfect,30,0,0,70
        s3,perfect,25,1,0,60
        """)
    assert r.returncode == 0, r.stderr[-2000:]
    t = _table(tmp_path / "tables" / "dta_pooled_t.csv")
    sparse, perfect = t["sparse"], t["perfect"]
    assert sparse["method"].startswith("bivariate GLMM") and sparse["fallback_reason"] == ""
    assert abs(float(sparse["sens"]) - 87 / 89) < 0.005      # exact binomial: the pooled proportion, not 0.945
    assert sparse["continuity_correction"] == "none"
    # no false negative in any study: the logit has no finite estimate, so the fallback is used and said
    assert perfect["method"].startswith("Reitsma") and "zero in every study" in perfect["fallback_reason"]
    assert perfect["continuity_correction"].startswith("0.5 added")
    methods = (tmp_path / "manuscript_snippets" / "dta_t_methods.md").read_text(encoding="utf-8")
    assert "For perfect the mixed model gave no usable estimate" in methods and "adding 0.5" in methods
    assert "For sparse" not in methods


NETWORK = """
    s1,A,45,10,5,90
    s2,A,30,8,10,72
    s3,A,60,20,15,105
    s4,A,25,3,5,67
    s5,A,80,25,20,175
    s6,A,18,6,2,54
    s1,B,40,5,10,95
    s2,B,28,4,12,76
    s3,B,55,12,20,113
    s4,B,24,2,6,68
    s7,C,285,6,15,594
    """


@pytest.mark.skipif(not _has_r_pkgs("rjags", "coda", "ggplot2"), reason="R packages not available")
def test_dta_nma_single_study_test_is_not_decided_by_the_sd_prior(tmp_path):
    """Test C: one study, 285/300 and 594/600. With one Uniform(0, 5) SD per test its averaged
    sensitivity and specificity came out as 0.80 and 0.82, and P(best) as 0.32."""
    _dta(tmp_path, "dta_02_nma_bayes.R", NETWORK, {"DTA_ITER": "10000"})
    c = _table(tmp_path / "tables" / "dta_nma_t.csv")["C"]
    assert float(c["sens"]) > 0.90 and float(c["spec"]) > 0.95
    assert float(c["p_best_youden"]) > 0.8
    assert "One study only: C" in (tmp_path / "dta_nma_t.md").read_text(encoding="utf-8")
    assert "common to all tests" in (tmp_path / "manuscript_snippets" / "dta_nma_t_methods.md").read_text(encoding="utf-8")

    r = _dta(tmp_path, "dta_02_nma_bayes.R", NETWORK, {"DTA_ITER": "500", "DTA_TAU": "by_test"})
    assert r.returncode != 0 and "one study only: C" in r.stderr


@pytest.mark.skipif(not _has_r_pkgs("rjags", "coda", "ggplot2"), reason="R packages not available")
def test_dta_nma_unconverged_run_fails_and_writes_no_results_paragraph(tmp_path):
    """300 iterations: Rhat 1.5, effective sample size 25, exit 0 and a clean Results paragraph."""
    r = _dta(tmp_path, "dta_02_nma_bayes.R", NETWORK, {"DTA_ITER": "300"})
    results = (tmp_path / "manuscript_snippets" / "dta_nma_t_results.md").read_text(encoding="utf-8")
    assert r.returncode != 0 and "did not converge" in r.stderr
    assert results.startswith("[NOT CONVERGED") and "sensitivity of" not in results
    assert (tmp_path / "tables" / "bayes_diagnostics_t.csv").exists()   # kept for diagnosis

    r = _dta(tmp_path, "dta_02_nma_bayes.R", NETWORK, {"DTA_ITER": "20000"})
    assert r.returncode == 0, r.stderr[-2000:]
    assert "sensitivity of" in (tmp_path / "manuscript_snippets" / "dta_nma_t_results.md").read_text(encoding="utf-8")
