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
