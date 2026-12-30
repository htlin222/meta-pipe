"""Regression tests for round 3 of the audit: Python that computes or judges statistics and quality.

Each test reproduces one finding: a script that finished without an error while its result
was wrong, was never computed, or a score/gate that did not react to a failure.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
AGREEMENT = REPO / "ma-screening-quality" / "scripts" / "dual_review_agreement.py"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _run(script: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True, timeout=120)


def _write_csv(path: Path, rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


# ------------------------------------------------------------------ 1. Cohen's kappa


def test_kappa_is_undefined_not_zero_when_both_reviewers_use_one_label(tmp_path):
    """Both reviewers excluded all 50 records: pe = 1, kappa = 0/0. It was printed as 0.000."""
    mod = _load("dual_review_agreement", AGREEMENT)
    stats = mod.agreement_stats(["exclude"] * 50, ["exclude"] * 50)
    assert stats["po"] == 1.0 and stats["kappa"] is None and stats["ci_low"] is None
    po, kappa, *_ = mod.compute_agreement(["exclude"] * 50, ["exclude"] * 50)
    assert po == 1.0 and kappa != kappa  # NaN, never 0.0

    data = _write_csv(tmp_path / "d.csv", [{"a": "exclude", "b": "exclude"}] * 50)
    out = tmp_path / "agreement.md"
    done = _run(AGREEMENT, "--file", str(data), "--col-a", "a", "--col-b", "b", "--out", str(out))
    assert done.returncode == 0, done.stderr
    text = out.read_text(encoding="utf-8")
    assert "Cohen's kappa: undefined" in text and "Cohen's kappa: 0.000" not in text


def test_kappa_matches_the_published_worked_example_with_interval():
    """McHugh 2012: po 0.94, pe 0.57, n 222 gives kappa 0.85 to 0.86, SE 0.037 [mchugh2012]."""
    mod = _load("dual_review_agreement", AGREEMENT)
    a = ["y"] * 154 + ["n"] * 68
    b = ["y"] * 147 + ["n"] * 7 + ["y"] * 6 + ["n"] * 62
    stats = mod.agreement_stats(a, b)
    assert stats["po"] == pytest.approx(0.941, abs=1e-3) and stats["pe"] == pytest.approx(0.573, abs=1e-3)
    assert stats["kappa"] == pytest.approx(0.863, abs=1e-3)
    assert stats["se"] == pytest.approx(0.037, abs=1e-3)
    assert stats["ci_low"] == pytest.approx(0.790, abs=2e-3) and stats["ci_high"] == pytest.approx(0.935, abs=2e-3)
    assert any(line.startswith("95% CI: 0.790 to 0.935") for line in mod.report_lines(stats))


def test_kappa_compares_labels_without_case():
    """'Include' vs 'include' were two categories: full agreement scored po 0.000, kappa 0.000."""
    mod = _load("dual_review_agreement", AGREEMENT)
    stats = mod.agreement_stats(["Include"] * 5 + ["Exclude "] * 5, ["include"] * 5 + ["exclude"] * 5)
    assert stats["po"] == 1.0 and stats["kappa"] == pytest.approx(1.0)


def test_records_with_one_reviewer_are_reported_and_stop_the_run(tmp_path):
    """40 of 43 records had only reviewer A's decision; the report said 'Records analyzed: 3', exit 0."""
    rows = ([{"a": "include", "b": "include"}, {"a": "exclude", "b": "exclude"}, {"a": "exclude", "b": "include"}]
            + [{"a": "include", "b": ""}] * 40 + [{"a": "", "b": ""}] * 7)
    data = _write_csv(tmp_path / "d.csv", rows)
    out = tmp_path / "agreement.md"
    args = ("--file", str(data), "--col-a", "a", "--col-b", "b", "--out", str(out))
    done = _run(AGREEMENT, *args)
    assert done.returncode == 1 and "40 record(s)" in done.stderr
    text = out.read_text(encoding="utf-8")
    assert "40 record(s) have a decision from only one reviewer (A only: 40, B only: 0)" in text
    assert "Records with no decision from either reviewer: 7" in text
    assert _run(AGREEMENT, *args, "--allow-incomplete").returncode == 0


def test_ai_disclosure_does_not_report_an_undefined_kappa_as_one(tmp_path):
    """The manuscript sentence read 'kappa 1.00' when both reviewers excluded every record."""
    mod = _load("ai_disclosure", REPO / "tooling" / "python" / "ai_disclosure.py")
    proj = tmp_path / "projects" / "p"
    (proj / "00_overview").mkdir(parents=True)
    _write_csv(proj / "03_screening" / "round-01" / "decisions.csv",
               [{"Reviewer1_Decision": "exclude", "Reviewer2_Decision": "exclude", "Final_Decision": "exclude"}] * 6)
    md, methods = mod.build(proj)
    assert "kappa 1.00" not in methods and "kappa undefined" in methods
    assert "| 100.0% | undefined" in md


# ------------------------------------------------------------------ 2. readiness: cross-references

READINESS = REPO / "ma-end-to-end" / "scripts" / "publication_readiness_score.py"
CROSSREF = REPO / "ma-publication-quality" / "scripts" / "crossref_check.py"


def test_readiness_score_reads_the_findings_of_the_crossref_report(tmp_path):
    """A report listing an unreferenced figure and an undefined @fig citation scored 10/10."""
    mod = _load("publication_readiness_score", READINESS)
    root = tmp_path / "p"
    (root / "07_manuscript").mkdir(parents=True)
    (root / "06_analysis" / "figures").mkdir(parents=True)
    (root / "06_analysis" / "tables").mkdir()
    (root / "06_analysis" / "figures" / "forest_os.png").write_bytes(b"x")
    (root / "07_manuscript" / "03_results.qmd").write_text("Survival improved (@fig-forest).\n", encoding="utf-8")
    assert _run(CROSSREF, "--root", str(root)).returncode == 0
    report = (root / "09_qa" / "crossref_report.md").read_text(encoding="utf-8")
    assert "- forest_os.png" in report and "- @fig-forest" in report  # the report does hold the findings

    score, maximum, issues = mod.check_crossreference_validation(root)
    assert (score, maximum) == (0, 10)
    assert any("forest_os.png" in i for i in issues) and any("@fig-forest" in i for i in issues)

    # a clean report keeps full marks; a report that could not look keeps none of them for free
    (root / "07_manuscript" / "03_results.qmd").write_text(
        "![Forest](../06_analysis/figures/forest_os.png){#fig-forest}\n\nSee @fig-forest.\n", encoding="utf-8")
    assert _run(CROSSREF, "--root", str(root)).returncode == 0
    assert mod.check_crossreference_validation(root) == (10, 10, [])
    (root / "09_qa" / "crossref_report.md").write_text("# Cross-Reference Report\n", encoding="utf-8")
    assert mod.check_crossreference_validation(root)[0] == 0


# ------------------------------------------------------------------ 3. readiness: GRADE table


def test_readiness_score_reads_the_grade_table_the_pipeline_writes(tmp_path):
    """init_grade_summary.py writes `certainty`/`notes`; the score read `quality_rating`/`explanation`."""
    mod = _load("publication_readiness_score", READINESS)
    extraction = _write_csv(tmp_path / "extraction.csv", [
        {"study_id": "s1", "outcome_id": "os", "outcome_name": "Overall survival"},
        {"study_id": "s1", "outcome_id": "pfs", "outcome_name": "Progression-free survival"},
    ])
    root = tmp_path / "p"
    grade = root / "08_reviews" / "grade_summary.csv"
    grade.parent.mkdir(parents=True)
    done = _run(REPO / "ma-peer-review" / "scripts" / "init_grade_summary.py", "--extraction", str(extraction),
                "--out-csv", str(grade), "--out-md", str(grade.with_suffix(".md")))
    assert done.returncode == 0, done.stderr

    # the untouched template is not a finished assessment
    score, _, issues = mod.check_grade_assessment(root)
    assert score == 7 and len(issues) == 2

    with grade.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row.update(risk_of_bias="Not serious", inconsistency="Not serious", indirectness="Not serious",
                   imprecision="Serious", publication_bias="Not serious", certainty="Moderate",
                   notes="Downgraded one level for imprecision: the interval crosses the MID")
    _write_csv(grade, rows)
    assert mod.check_grade_assessment(root) == (15, 15, [])  # was 7/15, "2 outcomes missing quality rating"


def test_readiness_score_rejects_placeholder_ratings(tmp_path):
    """A table holding 'TBD', 'TODO' and an observational 'High' scored 15/15."""
    mod = _load("publication_readiness_score", READINESS)
    root = tmp_path / "p"
    _write_csv(root / "08_reviews" / "grade_summary.csv", [
        {"outcome": "Overall survival", "quality_rating": "TBD", "explanation": "TODO", "study_design": "observational"},
        {"outcome": "PFS", "quality_rating": "High", "explanation": "<insert reason>", "study_design": "Observational"},
    ])
    score, _, issues = mod.check_grade_assessment(root)
    assert score == 5 and len(issues) == 3, issues


# ------------------------------------------------------------------ 4. claim audit: I² and p as written

CLAIM_AUDIT = REPO / "ma-publication-quality" / "scripts" / "claim_audit.py"


@pytest.mark.parametrize("written", ["I² = 82.5%", "I² = 82%", "*I*^2^ = 82%", "$I^2$ = 82\\%", "I2: 82.0 %", "I²=82%"])
def test_claim_audit_compares_i_squared_with_its_description_however_written(tmp_path, written):
    """Only the exact spelling 'I²=82%' was compared: 'low heterogeneity (I² = 82.5%)' passed."""
    abstract = tmp_path / "a.qmd"
    results = tmp_path / "r.qmd"
    out = tmp_path / "audit.md"
    abstract.write_text("Survival improved (HR 0.66, 95% CI 0.51 to 0.86).\n", encoding="utf-8")
    results.write_text(
        f"Survival improved (HR 0.66, 95% CI 0.51 to 0.86). There was low heterogeneity across trials ({written}).\n",
        encoding="utf-8")
    done = _run(CLAIM_AUDIT, "--abstract", str(abstract), "--results", str(results), "--out", str(out))
    assert done.returncode == 1, done.stderr  # a HIGH issue fails the run (round 4)
    report = out.read_text(encoding="utf-8")
    assert "HETEROGENEITY_MISMATCH" in report and "**Severity**: HIGH" in report, report


def test_claim_audit_reads_markdown_p_values_and_every_occurrence():
    """'*p* = 0.04' was not a p-value, and of two equal p-values only the first was looked at."""
    mod = _load("claim_audit", CLAIM_AUDIT)
    text = "This is strong evidence of benefit (*p* = 0.04)."
    assert [v for _, v in mod.extract_p_values(text)] == [0.04]
    assert [i["type"] for i in mod.check_p_value_claims(text)] == ["P_VALUE_MISMATCH"]
    far = "Response improved (p=0.03). " + "Filler sentence. " * 30 + "Robust evidence of a survival gain (p=0.03)."
    assert len(mod.check_p_value_claims(far, mod.extract_p_values(far))) == 1
    assert mod.extract_i_squared("CI 2 = 5% and I² statistic") == []
    assert mod.check_heterogeneity_claims("Low heterogeneity (I² = 12.5%).") == []


# ------------------------------------------------------------------ 5. GRADE statistics collector

COLLECT = REPO / "ma-peer-review" / "scripts" / "collect_analysis_stats.py"
AUTO_GRADE = REPO / "ma-peer-review" / "scripts" / "auto_grade_suggestion.py"
PCR_TABLE = """Trial,N_Total,pCR_ICI,pCR_Control,RR,CI_95,Weight,P_value
T1,1174,508/784 (64.8%),200/390 (51.2%),1.26,"[1.13, 1.41]",52.6%,<0.001
T2,333,95/165 (57.6%),69/168 (41.1%),1.4,"[1.12, 1.75]",12.6%,0.0044
T3,174,47/88 (53.4%),38/86 (44.2%),1.21,"[0.89, 1.64]",6.7%,0.2240
T4,280,67/138 (48.6%),63/142 (44.4%),1.09,"[0.85, 1.41]",10%,0.4800
T5,441,126/222 (56.8%),98/219 (44.7%),1.27,"[1.05, 1.53]",18.1%,0.0040
POOLED (Random-effects),2402,843/1397,468/1005,1.26,"[1.16, 1.37]",100.0%,0.001501
"""


def _analysis_dir(tmp_path: Path) -> Path:
    analysis = tmp_path / "06_analysis"
    (analysis / "tables").mkdir(parents=True)
    (analysis / "pCR_REPORT.md").write_text(
        "# pCR\n\nHeterogeneity: I² = 0.0%. Egger's test p=0.713.\n", encoding="utf-8")
    (analysis / "tables" / "pCR_meta_analysis_results.csv").write_text(PCR_TABLE, encoding="utf-8")
    return analysis


def test_collector_reads_result_tables_in_the_tables_directory(tmp_path):
    """Tables in 06_analysis/tables/ were never read: no study count, events or interval.

    Without the study count the GRADE suggestion took an Egger P value from 5 trials as
    'No funnel-plot asymmetry detected', and imprecision was 'NOT ASSESSED: no confidence interval'.
    """
    analysis = _analysis_dir(tmp_path)
    out = tmp_path / "stats.json"
    done = _run(COLLECT, "--analysis-dir", str(analysis), "--out", str(out))
    assert done.returncode == 0, done.stderr
    pcr = json.loads(out.read_text(encoding="utf-8"))["outcomes"]["pCR"]
    assert pcr["k_studies"] == 5 and pcr["total_events"] == 1311 and pcr["n_total"] == 2402
    assert (pcr["pooled_effect"], pcr["ci_lower"], pcr["ci_upper"], pcr["effect_measure"]) == (1.26, 1.16, 1.37, "RR")
    assert "_missing" not in pcr

    grade = _write_csv(tmp_path / "grade.csv", [{"outcome_id": "pCR", "outcome_name": "pCR", "study_design": "RCT"}])
    detail = tmp_path / "detail.md"
    done = _run(AUTO_GRADE, "--grade", str(grade), "--stats", str(out), "--out-csv", str(tmp_path / "g.csv"),
                "--out-md", str(tmp_path / "g.md"), "--out-detailed-md", str(detail))
    assert done.returncode == 0, done.stderr
    text = detail.read_text(encoding="utf-8")
    assert "NOT ASSESSED by test: 5 studies" in text and "No funnel-plot asymmetry detected" not in text
    assert "NOT ASSESSED: no confidence interval" not in text


def test_collector_stops_when_it_finds_no_outcome(tmp_path):
    """An analysis directory in another layout gave {"outcomes": {}} and exit 0."""
    analysis = tmp_path / "06_analysis"
    (analysis / "tables").mkdir(parents=True)
    (analysis / "tables" / "bayes_league_main.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    out = tmp_path / "stats.json"
    done = _run(COLLECT, "--analysis-dir", str(analysis), "--out", str(out))
    assert done.returncode != 0 and "No outcome statistics found" in done.stderr
    assert not out.exists()


def test_collector_flags_what_it_could_not_find(tmp_path):
    analysis = _analysis_dir(tmp_path)
    (analysis / "tables" / "pCR_meta_analysis_results.csv").unlink()
    out = tmp_path / "stats.json"
    done = _run(COLLECT, "--analysis-dir", str(analysis), "--out", str(out))
    assert done.returncode == 0 and "WARNING pCR: not found: confidence interval, number of studies" in done.stderr
    assert json.loads(out.read_text(encoding="utf-8"))["outcomes"]["pCR"]["_missing"] == [
        "confidence interval", "number of studies"]


@pytest.mark.parametrize("rob", [None, "study_id,overall_judgment\ns1,High\ns2,High\ns3,Low\n",
                                 "study_id,overall\ns1,High\ns2,\ns3,Low\n"])
def test_collector_stops_on_a_risk_of_bias_table_it_cannot_read(tmp_path, rob):
    """A missing --rob-csv was skipped; an unread column gave '0 high, 0 some concerns, 0 low' of 3."""
    analysis = _analysis_dir(tmp_path)
    rob_csv = tmp_path / "rob2.csv"
    if rob is not None:
        rob_csv.write_text(rob, encoding="utf-8")
    out = tmp_path / "stats.json"
    done = _run(COLLECT, "--analysis-dir", str(analysis), "--rob-csv", str(rob_csv), "--out", str(out))
    assert done.returncode != 0 and not out.exists()
    assert ("not found" in done.stderr) if rob is None else ("no risk-of-bias judgment" in done.stderr)


def test_collector_summarises_a_complete_risk_of_bias_table(tmp_path):
    analysis = _analysis_dir(tmp_path)
    rob_csv = tmp_path / "rob2.csv"
    rob_csv.write_text("record_id,overall\ns1,High\ns2,Some concerns\ns3,Low\ns4,Low\n", encoding="utf-8")
    out = tmp_path / "stats.json"
    done = _run(COLLECT, "--analysis-dir", str(analysis), "--rob-csv", str(rob_csv), "--out", str(out))
    assert done.returncode == 0, done.stderr
    rob = json.loads(out.read_text(encoding="utf-8"))["rob2_summary"]
    assert (rob["n_studies"], rob["n_high_risk"], rob["n_some_concerns"], rob["n_low_risk"]) == (4, 1, 1, 2)
    assert rob["pct_high_risk"] == 25.0


# ------------------------------------------------------------------ 6. GRADE statistics: P values


def test_collector_reads_p_values_in_scientific_notation_and_as_p_value():
    """'p = 1.2e-03' was read as 1.2 ('no asymmetry'); 'p-value = 2.9e-04' was not read at all."""
    mod = _load("collect_analysis_stats", COLLECT)
    stats = mod.parse_report(
        "Pooled HR 0.80 (95% CI 0.70-0.91) from 12 trials (N=5,400).\n"
        "Heterogeneity: I² = 68.0%; Cochran's Q = 34.4 (df = 11), p-value = 2.9e-04.\n"
        "Egger's test: t = 4.10, df = 10, p = 1.2e-03.\n")
    assert stats["egger_p"] == pytest.approx(0.0012)
    assert stats["q_p_value"] == pytest.approx(0.00029)
    assert stats["i_squared"] == 68.0 and stats["k_studies"] == 12
    assert mod.parse_report("Egger's test P < 0.001")["egger_p"] == 0.001
    assert "egger_p" not in mod.parse_report("Egger's test p > 0.05")


def test_collector_does_not_give_one_test_the_p_value_of_another():
    """Cochran's Q took the next 'p=' on the line, which was Egger's (0.713 for a true 0.707)."""
    mod = _load("collect_analysis_stats", COLLECT)
    line = ("Heterogeneity between trials was low (I²=0%, 95% CI 0%-79.2%; p=0.707 for Cochran's Q). Three of "
            "five trials improved pCR (p<0.005 for each). Asymmetry was not detected (Egger's test p=0.713).")
    stats = mod.parse_report(line)
    assert stats["q_p_value"] == 0.707 and stats["egger_p"] == 0.713
    stats = mod.parse_report("Cochran's Q was not computed. Funnel plot: Egger's test p=0.04; Begg's p = 0.30.")
    assert "q_p_value" not in stats and stats["egger_p"] == 0.04
    assert mod.parse_report("- **Cochran's Q = 0.67** (df=2, p=0.714)")["q_p_value"] == 0.714


# ------------------------------------------------------------------ 7. claim audit: abstract vs results


def test_abstract_numbers_missing_from_results_are_issues_and_cost_points(tmp_path):
    """Abstract HR 0.50 (0.40 to 0.62), Results HR 0.65 (0.51 to 0.83): 'Total Issues: 0', 15/15."""
    readiness = _load("publication_readiness_score", READINESS)
    root = tmp_path / "p"
    manuscript = root / "07_manuscript"
    manuscript.mkdir(parents=True)
    (manuscript / "00_abstract.qmd").write_text("Survival improved (HR 0.50, 95% CI 0.40 to 0.62).\n", encoding="utf-8")
    (manuscript / "03_results.qmd").write_text("Survival improved (HR 0.65, 95% CI 0.51 to 0.83).\n", encoding="utf-8")
    out = root / "09_qa" / "claim_audit.md"
    args = ("--abstract", str(manuscript / "00_abstract.qmd"), "--results", str(manuscript / "03_results.qmd"),
            "--out", str(out))
    assert _run(CLAIM_AUDIT, *args).returncode == 1  # a HIGH issue fails the run (round 4)
    report = out.read_text(encoding="utf-8")
    assert "**Total Issues**: 1" in report and "NUMERIC_MISMATCH" in report and "No overclaims detected" not in report
    score, _, issues = readiness.check_claim_audit(root)
    assert score == 8 and len(issues) == 2, (score, issues)  # one issue (-2) and a mismatch (-5)

    (manuscript / "00_abstract.qmd").write_text("Survival improved (HR 0.65, 95% CI 0.51 to 0.83).\n", encoding="utf-8")
    assert _run(CLAIM_AUDIT, *args).returncode == 0
    assert "**Total Issues**: 0" in out.read_text(encoding="utf-8")
    assert readiness.check_claim_audit(root) == (15, 15, [])


def test_readiness_score_sees_the_mismatch_types_the_claim_audit_writes(tmp_path):
    r"""'\bMISMATCH' never matched HETEROGENEITY_MISMATCH: '_' is a word character."""
    readiness = _load("publication_readiness_score", READINESS)
    root = tmp_path / "p"
    (root / "09_qa").mkdir(parents=True)
    (root / "09_qa" / "claim_audit.md").write_text(
        "# Enhanced Claim Audit Report\n\n- **Total Issues**: 1\n\n### ⚠️ Issue #1: HETEROGENEITY_MISMATCH\n",
        encoding="utf-8")
    score, _, issues = readiness.check_claim_audit(root)
    assert score == 8 and "Evidence-claim inconsistencies detected" in issues
