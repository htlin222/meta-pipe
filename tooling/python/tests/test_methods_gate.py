"""Methods gate, time-point selection and evidence profile.

A clean fixture project passes every stage; each seeded defect must fail exactly the check
that is meant to catch it, so the gates cannot silently stop working.
"""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

REPO = Path(__file__).resolve().parents[3]
GATE = REPO / "ma-end-to-end/scripts/methods_gate.py"
TIMEPOINTS = REPO / "ma-data-extraction/scripts/select_timepoints.py"
PROFILE = REPO / "ma-network-meta-analysis/scripts/evidence_profile.py"
HOOK = REPO / "tooling/hooks/methods-gate.sh"
for d in ("ma-end-to-end/scripts", "ma-data-extraction/scripts", "ma-network-meta-analysis/scripts"):
    if str(REPO / d) not in sys.path:
        sys.path.insert(0, str(REPO / d))

import methods_gate  # noqa: E402
import select_timepoints  # noqa: E402
import evidence_profile  # noqa: E402


def run(script: Path, *args) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *map(str, args)], capture_output=True, text=True)


def put(root: Path, rel: str, text: str) -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


PICO = """analysis_type:
  confirmed: nma
analysis_plan:
  reference: "Usual care"
  outcomes:
    - name: pain
      measure: MD
      mid: 1
      mid_source: "Salaffi 2004"
  timepoints:
    applicable: true
    windows: ["short:0-13:13", "mid:13-26:26"]
    rule: closest
    sensitivity_rules: [earliest]
  harms_outcomes: ["adverse events"]
  restrictions: ["diabetes_only"]
  software: "R 4.4.1, netmeta 3.0.1"
"""

EXTRACTION = """study,treatment,outcome,timepoint,mean,sd,n,diabetes_only
A,ESWT,pain,12 weeks,3,1,20,no
A,Usual care,pain,12 weeks,5,1,20,no
B,Steroid,pain,6 weeks,3,1,20,no
B,Steroid,pain,12 weeks,4,1,20,no
B,Usual care,pain,6 weeks,5,1,20,no
B,Usual care,pain,12 weeks,4.5,1,20,no
C,MUA,pain,3 months,3,1,20,no
C,ESWT,pain,3 months,3.5,1,20,no
"""

MANUSCRIPT = """# Methods

Within each window we used the assessment closest to the target time point (12 weeks short term, 26 weeks
mid term), and repeated the analysis with the earliest assessment. Effects were read against a minimal
important difference of 1 point. Analyses used R 4.4.1 and netmeta version 3.0.1.

# Results

Shockwave probably reduces pain compared with usual care (moderate certainty).
Manipulation under anaesthesia (MUA) has no direct trial against usual care; its estimate is indirect.
Adverse events were incompletely reported, so their absence is not evidence of no harm.
Two of three trials were restricted to people with diabetes, which limits applicability.

# Data availability

Data and code are available at https://osf.io/abcde.
"""

GRADE = """outcome,comparison,certainty,indirectness,explanation
pain,ESWT vs Usual care,moderate,no concerns,risk of bias; 68% indirect evidence with transitivity judged plausible
pain,MUA vs Usual care,low,some concerns,no direct trial; transitivity judged from effect modifiers
pain,Steroid vs Usual care,moderate,no concerns,imprecision
"""


def build(root: Path) -> Path:
    put(root, "01_protocol/pico.yaml", PICO)
    ext = put(root, "05_extraction/extraction.csv", EXTRACTION)
    r = run(TIMEPOINTS, "--input", ext, "--window", "short:0-13:13", "--window", "mid:13-26:26",
            "--rule", "closest", "--alt-rules", "earliest", "--out-dir", root / "05_extraction/timepoints")
    assert r.returncode == 0, r.stderr
    nk = root / "06_analysis/nmakit"
    put(root, "06_analysis/nmakit/tables/effects_vs_reference.csv",
        "treatment,TE,lower,upper,k_direct,is_ref\nESWT,-2,-3,-1,1,FALSE\nMUA,-1.5,-3,0,0,FALSE\n"
        "Steroid,-0.7,-1.1,-0.3,1,FALSE\nUsual care,0,NA,NA,NA,TRUE\n")
    put(root, "06_analysis/nmakit/tables/netsplit.csv", "comparison,k,prop_direct,p\nESWT:Usual care,1,0.32,0.4\n")
    put(root, "06_analysis/nmakit/summary.json", json.dumps({"reference": "Usual care", "sm": "MD"}))
    r = run(PROFILE, "--nmakit-dir", nk, "--mid", "1")
    assert r.returncode == 0, r.stderr
    put(root, "06_analysis/tables/adverse_events.csv", "trial,arm,events\nA,ESWT,1\n")
    put(root, "08_reviews/grade_summary.csv", GRADE)
    put(root, "07_manuscript/02_main.qmd", MANUSCRIPT)
    return root


def failures(root: Path, stage: str) -> list[str]:
    return methods_gate.run(root, [stage], skip_unreached=False)[stage]["issues"]


@pytest.fixture
def project(tmp_path: Path) -> Path:
    return build(tmp_path / "proj")


def test_clean_project_passes_every_stage(project):
    result = methods_gate.run(project, list(methods_gate.STAGES), skip_unreached=False)
    assert {st: r["issues"] for st, r in result.items() if r["issues"]} == {}
    assert run(GATE, "--root", project, "--all").returncode == 0


@pytest.mark.parametrize("old,new,needle", [
    ("      mid: 1\n      mid_source: \"Salaffi 2004\"\n", "", "mid missing"),
    ("    rule: closest\n", "    rule: nearest\n", "rule"),
    ("  reference: \"Usual care\"\n", "", "reference"),
    ("  harms_outcomes: [\"adverse events\"]\n", "", "harms_outcomes"),
    ("  software: \"R 4.4.1, netmeta 3.0.1\"\n", "", "software"),
])
def test_protocol_contract_defects(project, old, new, needle):
    pico = project / "01_protocol/pico.yaml"
    pico.write_text(pico.read_text().replace(old, new))
    assert any(needle in i for i in failures(project, "01"))


def test_missing_contract_fails_stage_01(tmp_path):
    put(tmp_path, "01_protocol/pico.yaml", "analysis_type: pairwise\n")
    assert "no `analysis_plan:`" in failures(tmp_path, "01")[0]


def test_timepoints_wrong_rule_and_unread_and_stale(project):
    summary = project / "05_extraction/timepoints/timepoint_summary.json"
    s = json.loads(summary.read_text())
    s["rule"] = "latest"
    s["unread"] = 2
    summary.write_text(json.dumps(s))
    issues = failures(project, "05")
    assert any("rule 'latest'" in i for i in issues)
    assert any("could not be read" in i for i in issues)
    ext = project / "05_extraction/extraction.csv"
    os.utime(ext, (summary.stat().st_mtime + 60,) * 2)
    assert any("changed after time points were selected" in i for i in failures(project, "05"))


def test_split_trial_needs_justification(project):
    ext = project / "05_extraction/extraction.csv"
    ext.write_text(ext.read_text().replace("C,ESWT,pain,3 months", "C,ESWT,pain,6 weeks"))
    run(TIMEPOINTS, "--input", ext, "--window", "short:0-13:13", "--window", "mid:13-26:26",
        "--rule", "closest", "--alt-rules", "earliest", "--out-dir", project / "05_extraction/timepoints")
    assert any("arms read at different times" in i for i in failures(project, "05"))
    put(project, "05_extraction/timepoints/justifications.csv", "window,study,reason\nshort,C,only time reported\n")
    assert failures(project, "05") == []


def test_missing_evidence_profile_and_harms(project):
    (project / "06_analysis/nmakit/tables/evidence_profile.csv").unlink()
    (project / "06_analysis/tables/adverse_events.csv").unlink()
    issues = failures(project, "06")
    assert any("evidence profile missing" in i for i in issues)
    assert any("no harms result" in i for i in issues)


def test_certainty_needs_indirectness_and_transitivity_reason(project):
    g = project / "08_reviews/grade_summary.csv"
    g.write_text(g.read_text().replace("low,some concerns,no direct trial; transitivity judged from effect modifiers",
                                       "low,no concerns,imprecision"))
    assert any("MUA has no direct trial" in i for i in failures(project, "08"))
    g.write_text("outcome,comparison,certainty,explanation\npain,ESWT vs Usual care,moderate,Indirectness and reporting bias not rated.\n")
    assert any("indirectness not rated" in i for i in failures(project, "08"))


@pytest.mark.parametrize("old,new,needle", [
    ("Shockwave probably reduces pain", "MUA reduces pain", "wording stronger than certainty"),
    ("Adverse events were incompletely reported, so their absence is not evidence of no harm.",
     "All treatments were well tolerated.", "safety claim"),
    ("Manipulation under anaesthesia (MUA) has no direct trial against usual care; its estimate is indirect.",
     "Manipulation under anaesthesia (MUA) improved flexion.", "never says its estimate is indirect"),
    ("closest to the target time point", "at the target", "time-point rule"),
    ("Analyses used R 4.4.1 and netmeta version 3.0.1.", "Analyses used R.", "software versions"),
    ("# Data availability\n\nData and code are available at https://osf.io/abcde.", "", "data/code availability"),
    ("which limits applicability", "as reported", "applicability"),
    ("minimal\nimportant difference of 1 point", "threshold", "MIDs are not reported"),
])
def test_manuscript_defects(project, old, new, needle):
    ms = project / "07_manuscript/02_main.qmd"
    text = ms.read_text()
    assert old in text
    ms.write_text(text.replace(old, new))
    if needle == "applicability":  # needs a restricted-population flag in the profile
        ep = project / "06_analysis/nmakit/tables/evidence_profile.csv"
        rows = list(csv.DictReader(ep.open()))
        rows[0]["flags"] += "; 2 of 3 trials diabetes_only"
        with ep.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=rows[0].keys())
            w.writeheader()
            w.writerows(rows)
    assert any(needle in i for i in failures(project, "07")), failures(project, "07")


def test_clinical_importance_without_mid(project):
    pico = project / "01_protocol/pico.yaml"
    pico.write_text(pico.read_text().replace("mid: 1\n      mid_source: \"Salaffi 2004\"", "mid: none\n      mid_reason: not set"))
    ms = project / "07_manuscript/02_main.qmd"
    ms.write_text(ms.read_text() + "\nThe benefit was clinically meaningful.\n")
    assert any("clinically meaningful" in i for i in failures(project, "07"))


def test_reference_list_is_not_a_claim(project):
    ms = project / "07_manuscript/02_main.qmd"
    ms.write_text(ms.read_text().replace("# Data availability\n\nData and code are available at https://osf.io/abcde.", "")
                  + "\n# References\n\n1. Smith. Data availability at osf.io. 2020.\n")
    assert any("data/code availability" in i for i in failures(project, "07"))


def test_advance_only_blocks_only_past_a_failing_stage(project):
    pico = project / "01_protocol/pico.yaml"
    pico.write_text(pico.read_text().replace("    rule: closest\n", "    rule: nearest\n"))
    r = run(GATE, "--root", project, "--all", "--advance-only")
    assert r.returncode == 1 and "moved past failing stage(s) 01" in r.stdout
    # a project still at Stage 01 may work on it while it fails
    only = build(project.parent / "early")
    for d in ("05_extraction", "06_analysis", "07_manuscript", "08_reviews"):
        subprocess.run(["rm", "-rf", str(only / d)], check=True)
    p2 = only / "01_protocol/pico.yaml"
    p2.write_text(p2.read_text().replace("    rule: closest\n", "    rule: nearest\n"))
    assert run(GATE, "--root", only, "--all", "--advance-only").returncode == 0


def test_hook_blocks_once_then_reports(project, tmp_path):
    projects = REPO / "projects"
    link = projects / "zz-methods-gate-fixture"
    pico = project / "01_protocol/pico.yaml"
    pico.write_text(pico.read_text().replace("    rule: closest\n", "    rule: nearest\n"))
    link.symlink_to(project, target_is_directory=True)
    try:
        env = {**os.environ}
        first = subprocess.run(["bash", str(HOOK), "--project", link.name, "--stdin", "--format", "claude-json"],
                               input='{"stop_hook_active": false}', capture_output=True, text=True, env=env)
        again = subprocess.run(["bash", str(HOOK), "--project", link.name, "--stdin", "--format", "claude-json"],
                               input='{"stop_hook_active": true}', capture_output=True, text=True, env=env)
    finally:
        link.unlink()
    assert first.returncode == 2 and "[01]" in first.stderr
    assert again.returncode == 0 and "[01]" in again.stderr


# ------------------------------------------------------------- unit checks ----
@pytest.mark.parametrize("text,weeks", [
    ("6 weeks", 6), ("12w", 12), ("3 months", 13), ("3 mo", 13), ("day 14", 2), ("10 d", 10 / 7),
    ("1 year", 52), ("8-12 weeks", 10), ("6", 6), ("at 6 weeks post-injection", 6), ("soon", None), ("", None),
])
def test_parse_weeks(text, weeks):
    got = select_timepoints.parse_weeks(text)
    assert (got is None) if weeks is None else got == pytest.approx(weeks, rel=1e-6)


def test_windows_must_not_overlap():
    with pytest.raises(ValueError):
        select_timepoints.prepare_windows(["a:0-13:13", "b:12-26:26"])


def test_pick_rules():
    assert select_timepoints.pick([2, 6, 12], "closest", 13) == 12
    assert select_timepoints.pick([2, 6, 12], "earliest", 13) == 2
    assert select_timepoints.pick([10, 16], "closest", 13) == 16  # tie -> later
    assert select_timepoints.pick([10, 16], "closest", 13, tie="earlier") == 10


def test_timing_imbalance_reported(project):
    s = json.loads((project / "05_extraction/timepoints/timepoint_summary.json").read_text())
    trts = {t["treatment"] for t in s["timing_imbalance"]}
    assert "Steroid" not in trts  # same-time choice: trial B read at 12 weeks for both arms


def test_evidence_profile_values(tmp_path):
    netsplit = [{"comparison": "ESWT:Usual care", "prop_direct": "0.32"}]
    assert evidence_profile.prop_direct_vs_ref("ESWT", "Usual care", 2, netsplit) == pytest.approx(0.32)
    assert evidence_profile.prop_direct_vs_ref("MUA", "Usual care", 0, netsplit) == 0.0
    assert evidence_profile.prop_direct_vs_ref("X", "Usual care", 3, netsplit) == 1.0
    assert evidence_profile.mid_category(-0.7, -1.1, -0.3, 1, False).startswith("point estimate below MID")
    assert evidence_profile.mid_category(-2.5, -3.5, -1.5, 1, False) == "whole CI beyond MID"
    import math
    assert evidence_profile.mid_category(math.log(1.6), math.log(1.0), math.log(2.55), 1.25, True).startswith("point estimate beyond MID")


def test_evidence_profile_covariates(tmp_path):
    put(tmp_path, "nk/tables/effects_vs_reference.csv",
        "treatment,TE,lower,upper,k_direct,is_ref\nA,-1,-2,0,2,FALSE\nRef,0,NA,NA,NA,TRUE\n")
    put(tmp_path, "data.csv", "study,treatment\nS1,A\nS1,Ref\nS2,A\nS2,Ref\n")
    put(tmp_path, "cov.csv", "study,diabetes_only\nS1,yes\nS2,no\n")
    r = run(PROFILE, "--nmakit-dir", tmp_path / "nk", "--reference", "Ref", "--sm", "MD",
            "--data", tmp_path / "data.csv", "--covariates", tmp_path / "cov.csv", "--restriction", "diabetes_only")
    assert r.returncode == 0, r.stderr
    row = next(csv.DictReader((tmp_path / "nk/tables/evidence_profile.csv").open()))
    assert row["restricted_populations"] == "diabetes_only: 1/2" and "1 of 2 trials diabetes_only" in row["flags"]


# ----------------------------------------------------------------- meta-regression
METAREG = """  meta_regression:
    covariates:
      - {name: year, type: continuous, per: 5, rationale: "era"}
"""


def add_metareg(root: Path, block: str = METAREG) -> None:
    pico = root / "01_protocol/pico.yaml"
    pico.write_text(pico.read_text() + block)


def metareg_result(root: Path, status: str, name: str = "year") -> None:
    put(root, "06_analysis/tables/meta_regression_main.csv", f"covariate,status,reason\n{name},{status},why\n")


def test_metareg_plan_required_for_new_projects_only(project):
    assert not failures(project, "01")
    put(project, ".ma_meta.json", '{"gate_version": 3}')
    assert any("meta_regression" in i for i in failures(project, "01"))
    add_metareg(project)
    assert not failures(project, "01")


@pytest.mark.parametrize("block,needle", [
    ("  meta_regression: {applicable: false}\n", "no reason"),
    ("  meta_regression: {applicable: true, covariates: []}\n", "at least one covariate"),
    ("  meta_regression: {covariates: [{name: year, type: number, rationale: era}]}\n", "type must be"),
    ("  meta_regression: {covariates: [{name: year, type: continuous}]}\n", "rationale missing"),
    ("  meta_regression: {covariates: [year]}\n", "each entry needs"),
])
def test_metareg_plan_defects(project, block, needle):
    add_metareg(project, block)
    assert any(needle in i for i in failures(project, "01"))


def test_planned_metareg_must_be_run(project):
    add_metareg(project)
    assert any("was not run" in i for i in failures(project, "06"))
    # the effects table is not a result table
    put(project, "06_analysis/tables/meta_regression_main_effects.csv", "covariate,status\nyear,fitted\n")
    metareg_result(project, "fitted", name="other")
    assert any("was not run" in i for i in failures(project, "06"))


@pytest.mark.parametrize("status,passes", [("fitted", True), ("too_few_studies", True), ("no_variation", True),
                                           ("disconnected", True), ("missing_column", False), ("failed", False)])
def test_metareg_status(project, status, passes):
    add_metareg(project)
    metareg_result(project, status)
    assert (failures(project, "06") == []) is passes


def test_planned_metareg_is_reported(project):
    add_metareg(project)
    assert any("never reports it" in i for i in failures(project, "07"))
    ms = project / "07_manuscript/02_main.qmd"
    ms.write_text(ms.read_text() + "\nMeta-regression on year was planned but not possible.\n")
    assert failures(project, "07") == []
