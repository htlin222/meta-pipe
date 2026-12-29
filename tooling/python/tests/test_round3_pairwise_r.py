"""Third audit round, pairwise R templates: the script ran and the result was wrong or never computed.

Each test runs the template on a small fixture and compares the key number with an
independent calculation (metafor called directly). Skipped when R or a package is missing.
"""

from __future__ import annotations

import csv
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
RSCRIPT = shutil.which("Rscript")
PAIRWISE = REPO / "ma-meta-analysis" / "assets" / "r"
PUBQ = REPO / "ma-publication-quality" / "assets" / "r"
HEADER = "study_id,outcome_id,arm_label,n,mean,sd,events,total,outcome_type"


def _has_r_pkgs(*pkgs: str) -> bool:
    if not RSCRIPT:
        return False
    expr = "q(status = as.integer(!all(sapply(c(%s), requireNamespace, quietly = TRUE))))" % ",".join(
        f'"{p}"' for p in pkgs
    )
    return subprocess.run([RSCRIPT, "-e", expr], capture_output=True).returncode == 0


BASE = pytest.mark.skipif(not _has_r_pkgs("meta", "metafor", "dplyr", "readr"), reason="R packages not available")


def _r(code: str, cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([RSCRIPT, "-e", code], cwd=cwd, capture_output=True, text=True,
                          timeout=300, env={**os.environ, **(env or {})})


def _project(tmp_path: Path, rows: list[str], header: str = HEADER) -> Path:
    (tmp_path / "05_extraction").mkdir()
    work = tmp_path / "06_analysis"
    work.mkdir()
    (tmp_path / "05_extraction" / "extraction.csv").write_text(header + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return work


def _binary(study: str, e1: int, n1: int, e2: int, n2: int, extra: str = "") -> list[str]:
    return [f"{study},dth,Drug,,,,{e1},{n1},binary{extra}", f"{study},dth,Placebo,,,,{e2},{n2},binary{extra}"]


MODELS = f'source("{PAIRWISE}/02_effect_sizes.R"); source("{PAIRWISE}/03_models.R")'

# A: no events in either arm, unequal arms. B, C: ordinary. D: one empty arm.
SPARSE = _binary("A", 0, 50, 0, 200) + _binary("B", 5, 100, 10, 100) + _binary("C", 8, 120, 15, 118) + _binary("D", 0, 300, 6, 100)


@BASE
def test_double_zero_study_is_left_out_and_recorded(tmp_path):
    """0/50 vs 0/200 entered the model as RR 3.94: the 0.5 correction on unequal arms."""
    work = _project(tmp_path, SPARSE)
    res = _r(MODELS + '''
      stopifnot(!"A" %in% bin_es$study, bin_model$k == 3, identical(bin_double_zero$study, "A"))
      ref <- rma(ai = c(5, 8, 0), n1i = c(100, 120, 300), ci = c(10, 15, 6), n2i = c(100, 118, 100),
                 measure = "RR", method = "REML", test = "knha")
      stopifnot(abs(bin_model$TE.random - as.numeric(ref$b)) < 1e-6, abs(bin_model$upper.random - ref$ci.ub) < 1e-6)
    ''', work)
    assert res.returncode == 0, res.stderr[-2500:]
    assert "A" in res.stderr and "no events in either arm" in res.stderr       # said aloud, not only written
    rows = list(csv.DictReader((work / "tables" / "excluded_double_zero.csv").open()))
    assert [r["study"] for r in rows] == ["A"] and "not estimable" in rows[0]["reason"]


@BASE
def test_double_zero_record_is_empty_when_nothing_was_left_out_and_all_zero_stops(tmp_path):
    work = _project(tmp_path, _binary("B", 5, 100, 10, 100) + _binary("C", 8, 120, 15, 118))
    res = _r(MODELS + "; stopifnot(bin_model$k == 2, nrow(bin_double_zero) == 0)", work)
    assert res.returncode == 0, res.stderr[-2500:]
    assert list(csv.DictReader((work / "tables" / "excluded_double_zero.csv").open())) == []
    (tmp_path / "05_extraction" / "extraction.csv").write_text(
        HEADER + "\n" + "\n".join(_binary("A", 0, 50, 0, 200) + _binary("E", 0, 80, 0, 90)) + "\n", encoding="utf-8")
    res = _r(MODELS, work)
    assert res.returncode != 0 and "cannot be pooled" in res.stderr


@BASE
def test_study_without_a_computable_smd_stops_instead_of_vanishing(tmp_path):
    """SD 0 in both arms: escalc() gave NA and metagen() pooled the other two studies in silence."""
    rows = ["A,qol,Drug,10,5,0,,,continuous", "A,qol,Placebo,10,4,0,,,continuous",
            "B,qol,Drug,20,5,2,,,continuous", "B,qol,Placebo,20,4,2,,,continuous",
            "C,qol,Drug,20,6,2,,,continuous", "C,qol,Placebo,20,4,2,,,continuous"]
    work = _project(tmp_path, rows)
    res = _r(MODELS, work)
    assert res.returncode != 0 and "No standardised mean difference can be computed for: A" in res.stderr
    # SD 0 in one arm only is computable and stays in
    rows[0] = "A,qol,Drug,10,5,1,,,continuous"
    (tmp_path / "05_extraction" / "extraction.csv").write_text(HEADER + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    res = _r(MODELS + "; stopifnot(cont_model$k == 3)", work)
    assert res.returncode == 0, res.stderr[-2500:]


LOO_REFERENCE = '''
      ref <- function(drop) {
        m <- rma(ai = c(5, 8, 0)[-drop], n1i = c(100, 120, 300)[-drop], ci = c(10, 15, 6)[-drop],
                 n2i = c(100, 118, 100)[-drop], measure = "RR", method = "REML", test = "knha")
        z <- update(m, test = "z")        # round 5: never narrower than the conventional interval
        if (m$ci.ub - m$ci.lb < z$ci.ub - z$ci.lb) m <- z
        c(as.numeric(m$b), m$ci.lb, m$ci.ub)
      }
      same_as_primary_model <- function(inf) all(sapply(1:3, function(i)
        max(abs(c(inf$TE[i], inf$lower[i], inf$upper[i]) - ref(i))) < 1e-4))
'''


@BASE
def test_leave_one_out_uses_the_random_effects_hartung_knapp_model(tmp_path):
    """metainf() pooled with the common-effect model: its intervals were not those of the primary analysis."""
    work = _project(tmp_path, SPARSE)
    res = _r(MODELS + f'; source("{PAIRWISE}/07_sensitivity.R")' + LOO_REFERENCE + '''
      stopifnot(bin_inf$pooled == "random", same_as_primary_model(bin_inf))
    ''', work)
    assert res.returncode == 0, res.stderr[-2500:]


@BASE
def test_influence_diagnostics_draw_the_plot_and_use_the_primary_model(tmp_path):
    """plot() has no method for a metainf object: the error was swallowed and no figure was written."""
    work = _project(tmp_path, SPARSE)
    res = _r(MODELS + f'; source("{PUBQ}/11_influence_diagnostics.R")', work)
    assert res.returncode == 0, res.stderr[-2500:]
    assert (work / "figures" / "influence_binary.png").stat().st_size > 5000
    assert (work / "figures" / "baujat_binary.png").stat().st_size > 5000
    text = (work / "tables" / "influence_summary.txt").read_text()
    assert "Random effects model (HK" in text and "Common effect model" not in text and "FAILED" not in text


@BASE
def test_influence_diagnostics_record_a_failed_step_and_stop(tmp_path):
    work = _project(tmp_path, SPARSE)
    res = _r(MODELS + f'; baujat <- function(...) stop("boom"); source("{PUBQ}/11_influence_diagnostics.R")', work)
    assert res.returncode != 0 and "Influence diagnostics incomplete" in res.stderr
    text = (work / "tables" / "influence_summary.txt").read_text()
    assert "## FAILED" in text and "Baujat plot, binary outcomes: boom" in text
    assert not (work / "figures" / "baujat_binary.png").exists()          # no empty figure left behind
    assert (work / "figures" / "influence_binary.png").exists()
    res = _r(f'source("{PUBQ}/11_influence_diagnostics.R")', work)            # no model at all
    assert res.returncode != 0 and "03_models.R" in res.stderr


SUBGROUP_HEADER = HEADER + ",design"
# log RR about -0.9, -0.1, -0.7, 0.2 (RCT), -0.5 (cohort), 0.35 (registry): heterogeneous, two subgroups of one
SUBGROUP_ROWS = [row for s, e1, n1, e2, n2, g in [
    ("S1", 40, 400, 98, 400, "RCT"), ("S2", 90, 400, 100, 400, "RCT"), ("S3", 40, 300, 80, 300, "RCT"),
    ("S4", 110, 350, 90, 350, "RCT"), ("S5", 60, 400, 99, 400, "cohort"), ("S6", 128, 400, 90, 400, "registry"),
] for row in _binary(s, e1, n1, e2, n2, "," + g)]
SUBGROUPS = f'; source("{PAIRWISE}/04_subgroups_meta_regression.R")'


@BASE
def test_subgroup_analysis_is_fitted_from_the_extraction_column_or_stops(tmp_path):
    """The column was looked for in bin_es, where it never is: the script finished having fitted nothing."""
    work = _project(tmp_path, SUBGROUP_ROWS, SUBGROUP_HEADER)
    res = _r(MODELS + SUBGROUPS + '; stopifnot(exists("bin_subgroup"), identical(as.integer(bin_subgroup$k.w), c(4L, 1L, 1L)))', work)
    assert res.returncode == 0, res.stderr[-2500:]
    rows = list(csv.DictReader((work / "tables" / "subgroup_binary.csv").open()))
    assert [(r["subgroup"], r["k"]) for r in rows] == [("RCT", "4"), ("cohort", "1"), ("registry", "1")]
    # a column that is not there, or differs between the arms of a study, stops the script
    res = _r(MODELS + SUBGROUPS, work, {"MA_SUBGROUP": "region"})
    assert res.returncode != 0 and "'region' is not in extraction.csv" in res.stderr
    bad = [SUBGROUP_ROWS[0].replace(",RCT", ",cohort")] + SUBGROUP_ROWS[1:]
    (tmp_path / "05_extraction" / "extraction.csv").write_text(SUBGROUP_HEADER + "\n" + "\n".join(bad) + "\n", encoding="utf-8")
    res = _r(MODELS + SUBGROUPS, work)
    assert res.returncode != 0 and "differs between arms in: S1" in res.stderr


@BASE
def test_subgroup_test_pools_tau2_when_a_subgroup_is_too_small_for_its_own(tmp_path):
    """A one-study subgroup entered with tau² = 0: the 'random effects' subgroup test gave P = 0.00001, not 0.39."""
    work = _project(tmp_path, SUBGROUP_ROWS, SUBGROUP_HEADER)
    res = _r(MODELS + SUBGROUPS + '''
      g <- c("RCT", "RCT", "RCT", "RCT", "cohort", "registry")
      ref <- rma(yi, vi, mods = ~ g, data = bin_es, method = "REML")        # mixed-effects model, one residual tau²
      stopifnot(abs(bin_subgroup$Q.b.random - ref$QM) < 0.01, abs(bin_subgroup$pval.Q.b.random - ref$QMp) < 0.001,
                ref$QMp > 0.3, all(abs(bin_subgroup$tau2.w - ref$tau2) < 1e-4))
      separate <- update(bin_model, subgroup = g)                           # what the template did
      stopifnot(separate$pval.Q.b.random < 0.001)
    ''', work)
    assert res.returncode == 0, res.stderr[-2500:]
    rows = list(csv.DictReader((work / "tables" / "subgroup_binary.csv").open()))
    assert {r["tau2_model"] for r in rows} == {"pooled across subgroups"} and 0.3 < float(rows[0]["p_between"]) < 0.5


@pytest.mark.skipif(not _has_r_pkgs("dplyr", "readr", "gtsummary", "gt"), reason="R packages not available")
def test_study_summary_table_is_written_and_counts_studies_and_participants(tmp_path):
    """gtsave() was called without gt and stopped; the table behind it counted (study, n) rows, not studies."""
    rows = (_binary("A", 3, 50, 6, 200) + _binary("B", 5, 100, 10, 100) + [
        "A,qol,Drug,50,5,2,,,continuous", "A,qol,Placebo,200,4,2,,,continuous",      # unequal arms: was counted twice
        "B,qol,Drug,100,5,2,,,continuous", "B,qol,Placebo,100,4,2,,,continuous",    # equal arms: was counted once
        "C,qol,Drug,30,5,2,,,continuous", "C,qol,Placebo,30,4,2,,,continuous"])
    work = _project(tmp_path, rows)
    res = _r(f'source("{PAIRWISE}/06_tables.R")', work)
    assert res.returncode == 0, res.stderr[-2500:]
    got = {(r["outcome_id"], r["study_id"]): (r["arms"], r["participants"])
           for r in csv.DictReader((work / "tables" / "study_summary.csv").open())}
    assert got == {("dth", "A"): ("2", "250"), ("dth", "B"): ("2", "200"),
                   ("qol", "A"): ("2", "250"), ("qol", "B"): ("2", "200"), ("qol", "C"): ("2", "60")}
    html = (work / "tables" / "study_summary.html").read_text(encoding="utf-8")
    assert "studies = 2" in html and "studies = 3" in html and "450" in html and "510" in html
    # an arm without a size is an error, not an "Unknown" cell
    rows[0] = "A,dth,Drug,,,,3,,binary"
    (tmp_path / "05_extraction" / "extraction.csv").write_text(HEADER + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    res = _r(f'source("{PAIRWISE}/06_tables.R")', work)
    assert res.returncode != 0 and "No arm size" in res.stderr and "A / dth" in res.stderr


@BASE
def test_prediction_interval_file_is_this_runs_models_and_names_its_scale(tmp_path):
    """A rerun appended to the old file (stale rows), and log risk ratios were written with no scale."""
    work = _project(tmp_path, _binary("B", 5, 100, 10, 100) + _binary("C", 8, 120, 15, 118) + _binary("D", 12, 300, 20, 290))
    run = MODELS + f'; source("{PUBQ}/10_hakn_prediction.R")'
    assert _r(run, work).returncode == 0
    # the data change (one more study), then the script runs again
    with (tmp_path / "05_extraction" / "extraction.csv").open("a", encoding="utf-8") as fh:
        fh.write("\n".join(_binary("E", 30, 200, 31, 200)) + "\n")
    res = _r(run + '''
      p <- read.csv("tables/prediction_intervals.csv")
      ref <- rma(ai = c(5, 8, 12, 30), n1i = c(100, 120, 300, 200), ci = c(10, 15, 20, 31), n2i = c(100, 118, 290, 200),
                 measure = "RR", method = "REML", test = "knha")
      stopifnot(nrow(p) == 1, p$k == 4, p$measure == "RR", p$scale == "log RR",
                abs(p$estimate - as.numeric(ref$b)) < 1e-6, abs(p$effect - exp(as.numeric(ref$b))) < 1e-6,
                abs(p$effect_ci_high - exp(ref$ci.ub)) < 1e-6, abs(p$effect_pi_low - exp(p$pi_low)) < 1e-12,
                p$effect_pi_low < p$effect, p$effect < p$effect_pi_high)
    ''', work)
    assert res.returncode == 0, res.stderr[-2500:]


def _counts_with_a_double_zero_trial(tmp_path: Path) -> Path:
    (tmp_path / "05_extraction").mkdir()
    work = tmp_path / "06_analysis"
    work.mkdir()
    rows = ["study,eI,nI,eC,nC,year"] + [f"S{i:02d},{10 + i},{100 + 10 * i},{20 + i},{100 + 10 * i},{2000 + i}" for i in range(11)]
    rows.append("Z0,0,50,0,400,2015")                                  # with 0.5 in every cell: "RR 7.9"
    (tmp_path / "05_extraction" / "pairwise_input.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    return work


ELEVEN = '''
  suppressPackageStartupMessages(library(metafor)); i <- 0:10
  ref <- rma(ai = 10 + i, n1i = 100 + 10 * i, ci = 20 + i, n2i = 100 + 10 * i, measure = "RR", %s method = "REML", test = "knha")
'''


@pytest.mark.skipif(not _has_r_pkgs("metafor", "yaml"), reason="R packages not available")
def test_meta_regression_leaves_out_and_names_a_double_zero_trial(tmp_path):
    work = _counts_with_a_double_zero_trial(tmp_path)
    res = subprocess.run([RSCRIPT, str(PAIRWISE / "12_meta_regression.R")], cwd=work, capture_output=True, text=True,
                         timeout=300, env={**os.environ, "MR_COVARIATES": "year:continuous", "MR_PERM": "0"})
    assert res.returncode == 0, res.stderr[-2500:]
    assert "left out of every meta-regression: Z0" in res.stderr
    assert "(Z0) could not enter" in (work / "manuscript_snippets" / "meta_regression_main_results.md").read_text()
    res = _r((ELEVEN % "mods = ~ I(2000 + i),") + '''
      out <- read.csv("tables/meta_regression_main.csv")
      stopifnot(out$status == "fitted", out$k == 11, abs(log(out$estimate) - ref$b[2]) < 1e-6)
    ''', work)
    assert res.returncode == 0, res.stderr[-2500:]


@pytest.mark.skipif(not _has_r_pkgs("metafor", "ggplot2"), reason="R packages not available")
def test_robustness_leaves_out_and_names_a_double_zero_trial(tmp_path):
    work = _counts_with_a_double_zero_trial(tmp_path)
    res = subprocess.run([RSCRIPT, str(PAIRWISE / "10_robustness.R")], cwd=work, capture_output=True, text=True, timeout=300)
    assert res.returncode == 0, res.stderr[-2500:]
    assert "left out of every analysis below: Z0" in res.stderr
    res = _r((ELEVEN % "") + '''
      out <- read.csv("tables/robustness_main.csv")
      z <- update(ref, test = "z")        # round 5: never narrower than the conventional interval
      stopifnot(abs(log(out$est[1]) - as.numeric(ref$b)) < 1e-6, abs(log(out$hi[1]) - max(ref$ci.ub, z$ci.ub)) < 1e-6)
    ''', work)
    assert res.returncode == 0, res.stderr[-2500:]


def test_validation_script_fails_a_sheet_the_models_would_refuse(tmp_path):
    """09_validation.R passed an empty study_id, 150 events of 100, a total of 0 and one-arm studies."""
    if not RSCRIPT:
        pytest.skip("R not available")
    work = _project(tmp_path, [",dth,Drug,,,,150,100,binary", "B,dth,Placebo,,,,-3,0,binary"])
    res = _r(f'source("{PAIRWISE}/09_validation.R")', work)
    assert res.returncode != 0
    for problem in ("study_id is empty (rows 2)", "0 <= events <= total and total > 0 (rows 2, 3)", "not exactly two distinct arms"):
        assert problem in res.stderr, res.stderr
    (tmp_path / "05_extraction" / "extraction.csv").write_text(
        HEADER + "\n" + "\n".join(SPARSE + ["A,qol,Drug,10,5,2,,,continuous", "A,qol,Placebo,10,4,2,,,continuous"]) + "\n",
        encoding="utf-8")
    res = _r(f'source("{PAIRWISE}/09_validation.R")', work)
    assert res.returncode == 0 and "passed validation: 10 rows, 4 studies, 2 outcomes" in res.stdout, res.stderr
    (tmp_path / "05_extraction" / "extraction.csv").write_text(
        HEADER + "\nA,qol,Drug,1,5,-2,,,continuous\nA,qol,Placebo,10,x,2,,,continuous\n", encoding="utf-8")
    res = _r(f'source("{PAIRWISE}/09_validation.R")', work)
    assert res.returncode != 0 and "sd is negative (rows 2)" in res.stderr and "integer n >= 2 (rows 2)" in res.stderr
    assert "without numeric n, mean and sd (rows 3)" in res.stderr


@pytest.mark.skipif(not _has_r_pkgs("readr", "dplyr"), reason="R packages not available")
def test_sof_table_stops_without_a_grade_file_and_the_text_fallback_is_complete(tmp_path):
    """No grade_summary.csv: the script finished with no output. Without gt: the text table lost columns."""
    work = tmp_path / "06_analysis"
    work.mkdir()
    res = _r(f'source("{PUBQ}/12_sof_table.R")', work)
    assert res.returncode != 0 and "No summary of findings table written" in res.stderr
    (tmp_path / "08_reviews").mkdir()
    columns = ["outcome", "studies", "effect", "risk_of_bias", "inconsistency", "indirectness", "imprecision",
               "publication_bias", "certainty", "reasons_for_the_rating_in_full_sentences"]
    rows = [",".join(columns)] + [",".join([f"outcome{i}"] + [f"value {i} of column {c}" for c in columns[1:]]) for i in range(14)]
    (tmp_path / "08_reviews" / "grade_summary.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    res = _r(f'requireNamespace <- function(...) FALSE; source("{PUBQ}/12_sof_table.R")', work)      # as if gt were missing
    assert res.returncode == 0, res.stderr[-2500:]
    text = (work / "tables" / "grade_summary.txt").read_text()
    assert "value 13 of column certainty" in text and "value 13 of column reasons_for_the_rating_in_full_sentences" in text
    assert len((work / "tables" / "grade_summary.csv").read_text().splitlines()) == 15
