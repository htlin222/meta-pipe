"""Regression tests for SOTA NMA threshold template and QA script polish."""

from __future__ import annotations

import csv
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
CROSSREF_SCRIPT = REPO_ROOT / "ma-publication-quality" / "scripts" / "crossref_check.py"
CLAIM_AUDIT_SCRIPT = REPO_ROOT / "ma-publication-quality" / "scripts" / "claim_audit.py"
THRESHOLD_R = (
    REPO_ROOT / "ma-network-meta-analysis" / "assets" / "r" / "nma_18_decision_threshold.R"
)


def _r_has_packages(*pkgs: str) -> bool:
    if shutil.which("Rscript") is None:
        return False
    checks = " && ".join(f'requireNamespace("{p}", quietly = TRUE)' for p in pkgs)
    proc = subprocess.run(
        ["Rscript", "-e", f"quit(status = ifelse({checks}, 0, 1))"],
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0


def test_crossref_check_root_resolves_project_dirs_and_quarto_labels(tmp_path: Path) -> None:
    """--root writes inside <root>/09_qa (never CWD) and checks Quarto fig/tbl IDs."""
    proj = tmp_path / "demo_proj"
    ms = proj / "07_manuscript"
    figs = proj / "06_analysis" / "figures"
    tabs = proj / "06_analysis" / "tables"
    for d in (ms, figs, tabs):
        d.mkdir(parents=True)

    (figs / "forest.png").write_bytes(b"png")
    (figs / "unused_plot.png").write_bytes(b"png")
    (tabs / "summary.csv").write_text("a,b\n1,2\n")

    (ms / "results.qmd").write_text(
        "See @fig-forest and @tbl-main and broken @fig-missing.\n"
        "Summary comes from summary.csv.\n",
        encoding="utf-8",
    )
    (ms / "figures.qmd").write_text(
        "![Forest](figures/forest.png){#fig-forest}\n"
        "![Orphan](figures/orphan.png){#fig-orphan}\n",
        encoding="utf-8",
    )
    (ms / "tables.qmd").write_text(
        "| A | B |\n|---|---|\n| 1 | 2 |\n\n: Main {#tbl-main}\n",
        encoding="utf-8",
    )

    run_cwd = tmp_path / "elsewhere"
    run_cwd.mkdir()
    proc = subprocess.run(
        [sys.executable, str(CROSSREF_SCRIPT), "--root", str(proj)],
        cwd=run_cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    assert proc.stderr == ""
    assert not (run_cwd / "09_qa").exists()

    report_path = proj / "09_qa" / "crossref_report.md"
    assert report_path.exists()
    report = report_path.read_text(encoding="utf-8")
    assert "- unused_plot.png" in report
    assert "- #fig-orphan" in report
    assert "- @fig-missing" in report
    assert "- forest.png" not in report
    assert "- summary.csv" not in report


def test_crossref_check_inferred_project_root_from_manuscript_dir(tmp_path: Path) -> None:
    """Passing --manuscript-dir <proj>/07_manuscript resolves sibling dirs without writing to CWD."""
    proj = tmp_path / "proj2"
    ms = proj / "07_manuscript"
    ms.mkdir(parents=True)
    (ms / "index.qmd").write_text("No figures.\n", encoding="utf-8")

    run_cwd = tmp_path / "cwd_clean"
    run_cwd.mkdir()
    proc = subprocess.run(
        [sys.executable, str(CROSSREF_SCRIPT), "--manuscript-dir", str(ms)],
        cwd=run_cwd,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "WARNING: Figures directory not found" in proc.stderr
    assert not (run_cwd / "09_qa").exists()
    assert (proj / "09_qa" / "crossref_report.md").exists()


def test_claim_audit_allows_all_cause_compounds_but_flags_real_causal_overclaims(
    tmp_path: Path,
) -> None:
    """Standard clinical terms ('all-cause mortality') must not trigger false-positive causal warnings."""
    abs_f = tmp_path / "abstract.qmd"
    res_f = tmp_path / "results.qmd"
    disc_f = tmp_path / "discussion.qmd"
    out_f = tmp_path / "claim_audit.md"

    abs_f.write_text(
        "All-cause mortality was lower (HR 0.74) with no increase in all-cause grade 3 adverse events.\n",
        encoding="utf-8",
    )
    res_f.write_text(
        "All-cause mortality HR was 0.74 across 3 trials; non-cause-specific deaths were balanced.\n",
        encoding="utf-8",
    )
    disc_f.write_text(
        "Separating serious events from all-cause grade 3 events highlighted toxicity differences.\n\n"
        "## Limitations\n\n"
        "Limitations of this synthesis include sparse single-trial edges across the star-shaped network, "
        "absence of individual patient data to test molecular subgroup interactions, incomplete reporting "
        "of health-related quality of life across recently published trials, potential residual clinical "
        "heterogeneity across geographic regions and baseline brain metastasis prevalence, and inability "
        "to evaluate local loop incoherence formally where zero closed loops exist.\n",
        encoding="utf-8",
    )

    subprocess.run(
        [
            sys.executable,
            str(CLAIM_AUDIT_SCRIPT),
            "--abstract",
            str(abs_f),
            "--results",
            str(res_f),
            "--discussion",
            str(disc_f),
            "--out",
            str(out_f),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    report = out_f.read_text(encoding="utf-8")
    assert "**Total Issues**: 0" in report

    # Real causal overclaim + 'proves' must still be caught
    disc_f.write_text(
        "This meta-analysis proves that Drug A caused higher survival and led to cure.\n",
        encoding="utf-8",
    )
    subprocess.run(
        [
            sys.executable,
            str(CLAIM_AUDIT_SCRIPT),
            "--abstract",
            str(abs_f),
            "--results",
            str(res_f),
            "--discussion",
            str(disc_f),
            "--out",
            str(out_f),
        ],
        check=False,  # 'proves' is CRITICAL: the audit now exits 1 after writing its report
        capture_output=True,
        text=True,
    )
    report2 = out_f.read_text(encoding="utf-8")
    assert "`proves`" in report2
    assert "`caused`" in report2
    assert "`led to`" in report2


@pytest.mark.skipif(
    not _r_has_packages("nmathresh", "netmeta", "dplyr", "readr"),
    reason="R packages nmathresh/netmeta/dplyr/readr not installed",
)
def test_nma_18_decision_threshold_exact_gls_identity_and_outputs(tmp_path: Path) -> None:
    """nma_18_decision_threshold.R enforces exact H*X = I and outputs clean MID/threshold CSVs."""
    contrast_csv = tmp_path / "contrasts.csv"
    with contrast_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["study", "treat1", "treat2", "TE", "seTE"])
        # Star network with 1 multi-arm trial (T3) and 4 treatments vs Chemo
        w.writerow(["Trial1", "DrugA+Chemo", "Chemo", "-0.5108", "0.102"])
        w.writerow(["Trial2", "DrugB+Chemo", "Chemo", "-0.4943", "0.132"])
        w.writerow(["Trial3", "DrugC+Chemo", "Chemo", "-0.3425", "0.092"])
        w.writerow(["Trial3", "DrugD+Chemo", "Chemo", "-0.2107", "0.095"])
        w.writerow(["Trial4", "DrugE+Chemo", "Chemo", "-0.2744", "0.117"])

    env = {
        **dict(__import__("os").environ),
        "NMA_REF_TREAT": "Chemo",
        "NMA_SMALL_VALUES": "desirable",
        "NMA_METRIC": "ratio",
        "NMA_MID": "0.85",
        "NMA_SKIP_FIG": "yes",
    }
    proc = subprocess.run(
        ["Rscript", str(THRESHOLD_R), str(contrast_csv), "none", "test"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "max|H*X - I|" in proc.stdout

    mid_csv = tmp_path / "tables" / "nma_mid_pri_test.csv"
    thr_csv = tmp_path / "tables" / "nma_threshold_test.csv"
    assert mid_csv.exists() and thr_csv.exists()

    with mid_csv.open(encoding="utf-8") as fh:
        mid_rows = list(csv.DictReader(fh))
    assert len(mid_rows) == 5
    assert mid_rows[0]["treatment"] == "DrugA+Chemo"
    assert float(mid_rows[0]["p_mid"]) > 0.90

    with thr_csv.open(encoding="utf-8") as fh:
        thr_rows = list(csv.DictReader(fh))
    assert len(thr_rows) == 5
    # Verify exact marginal GLS H*X = I check logged in CSV
    for row in thr_rows:
        assert float(row["max_hx_err"]) < 1e-10
        assert row["optimal_trt"] == "DrugA+Chemo"
    # Trial1 (DrugA+Chemo, HR ~0.600) switches to DrugB+Chemo around HR ~0.610 (inside 95% CI)
    t1 = next(r for r in thr_rows if r["study"] == "Trial1")
    assert t1["hi_new_opt"] == "DrugB+Chemo"
    assert t1["inside_ci"] == "TRUE"
    assert 0.605 < float(t1["hi_thresh"]) < 0.616
