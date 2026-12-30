"""Fifth audit round, pairwise R templates: the script ran and the result was wrong or never computed.

Each test runs the template on a small fixture and compares the key number with an
independent calculation. Skipped when R or a package is missing.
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
ROBUST = pytest.mark.skipif(not _has_r_pkgs("meta", "metafor", "ggplot2"), reason="R packages not available")


def _r(code: str, cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([RSCRIPT, "-e", code], cwd=cwd, capture_output=True, text=True,
                          timeout=300, env={**os.environ, **(env or {})})


def _rscript(script: Path, args: list[str], cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([RSCRIPT, str(script), *args], cwd=cwd, capture_output=True, text=True,
                          timeout=300, env={**os.environ, **(env or {})})


def _project(tmp_path: Path, rows: list[str], header: str = HEADER) -> Path:
    (tmp_path / "05_extraction").mkdir()
    work = tmp_path / "06_analysis"
    work.mkdir()
    (tmp_path / "05_extraction" / "extraction.csv").write_text(header + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return work


def _binary(study: str, e1: int, n1: int, e2: int, n2: int) -> list[str]:
    return [f"{study},dth,Drug,,,,{e1},{n1},binary", f"{study},dth,Placebo,,,,{e2},{n2},binary"]


def _rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


MODELS = f'source("{PAIRWISE}/02_effect_sizes.R"); source("{PAIRWISE}/03_models.R")'

# --------------------------------------------------------------------------------------
# 1. Hartung-Knapp interval narrower than the conventional one
# --------------------------------------------------------------------------------------
# CLOSE: five trials that agree far more closely than their standard errors predict. The
# Hartung-Knapp interval was -0.511 to -0.493 (P = 9e-09); the conventional one is -0.726 to
# -0.278. SPREAD: heterogeneous trials, where Hartung-Knapp is the wider one and must stay.
CLOSE = "yi <- c(-0.50, -0.51, -0.49, -0.505, -0.50); se <- c(0.2, 0.25, 0.3, 0.22, 0.5)"
SPREAD = "yi <- c(-0.9, -0.1, -0.5, 0.2, -0.7); se <- c(0.2, 0.25, 0.3, 0.22, 0.5)"
# Independent of the templates: metafor, both intervals, the wider one.
WIDER = """
  conv <- metafor::rma(yi, sei = se, method = "REML", test = "z")
  hk <- metafor::rma(yi, sei = se, method = "REML", test = "knha")
  expected <- if (hk$ci.ub - hk$ci.lb < conv$ci.ub - conv$ci.lb) c(conv$ci.lb, conv$ci.ub) else c(hk$ci.lb, hk$ci.ub)
"""


@BASE
@pytest.mark.parametrize("data,narrower", [(CLOSE, True), (SPREAD, False)])
def test_primary_interval_is_never_narrower_than_the_conventional_one(tmp_path, data, narrower):
    code = f"""
      suppressMessages({{library(meta); library(metafor)}})
      {data}
      {WIDER}
      cont_es <- data.frame(yi = yi, vi = se^2, slab = paste0("S", seq_along(yi)))
      source("{PAIRWISE}/03_models.R")
      stopifnot(isTRUE(all.equal(c(cont_model$lower.random, cont_model$upper.random), expected, tolerance = 1e-6)))
      # the files written downstream carry the same interval
      source("{PUBQ}/10_hakn_prediction.R")
      p <- read.csv("tables/prediction_intervals.csv")
      stopifnot(isTRUE(all.equal(c(p$ci_low, p$ci_high), expected, tolerance = 1e-6)))
      stopifnot(p$pi_low <= p$ci_low, p$pi_high >= p$ci_high)
      source("{PAIRWISE}/07_sensitivity.R")
      conv1 <- metafor::rma(yi[-1], sei = se[-1], method = "REML", test = "z")
      stopifnot((cont_inf$upper[1] - cont_inf$lower[1]) >= (conv1$ci.ub - conv1$ci.lb) - 1e-8)
      t <- read.csv("tables/primary_interval.csv")
      stopifnot(isTRUE(all.equal(c(t$hk_ci_low, t$hk_ci_high), c(hk$ci.lb, hk$ci.ub), tolerance = 1e-6)),
                isTRUE(all.equal(c(t$conventional_ci_low, t$conventional_ci_high), c(conv$ci.lb, conv$ci.ub), tolerance = 1e-6)),
                isTRUE(all.equal(c(t$reported_ci_low, t$reported_ci_high), expected, tolerance = 1e-6)))
      cat("REPORTED:", t$reported_interval, "\\n")
    """
    res = _r(code, tmp_path)
    assert res.returncode == 0, res.stderr
    warned = "Hartung-Knapp interval narrower than the conventional one" in res.stderr
    assert warned == narrower, res.stderr
    assert ("REPORTED: conventional" in res.stdout) == narrower, res.stdout


@BASE
def test_hk_adhoc_setting_is_checked_and_can_be_switched_off(tmp_path):
    code = f"""
      suppressMessages({{library(meta); library(metafor)}})
      {CLOSE}
      cont_es <- data.frame(yi = yi, vi = se^2, slab = paste0("S", seq_along(yi)))
      source("{PAIRWISE}/03_models.R")
      cat(sprintf("WIDTH %.4f\\n", cont_model$upper.random - cont_model$lower.random))
      cat("REPORTED:", primary_interval$reported_interval, "\\n")
    """
    off = _r(code, tmp_path, env={"MA_HK_ADHOC": "none"})
    assert off.returncode == 0, off.stderr
    assert "WIDTH 0.0171" in off.stdout and "NARROWER than the conventional interval" in off.stdout, off.stdout
    mkh = _r(code, tmp_path, env={"MA_HK_ADHOC": "se"})      # q* = max(1, q): conventional variance, t(k - 1)
    assert mkh.returncode == 0 and "WIDTH 0.6337" in mkh.stdout, mkh.stdout + mkh.stderr
    bad = _r(code, tmp_path, env={"MA_HK_ADHOC": "yes"})
    assert bad.returncode != 0 and "MA_HK_ADHOC must be" in bad.stderr


@ROBUST
def test_robustness_primary_row_is_never_narrower_than_the_conventional_row(tmp_path):
    (tmp_path / "in.csv").write_text(
        "study,yi,sei\nA,-0.50,0.2\nB,-0.51,0.25\nC,-0.49,0.3\nD,-0.505,0.22\nE,-0.50,0.5\n", encoding="utf-8")
    res = _rscript(PAIRWISE / "10_robustness.R", ["in.csv", "t"], tmp_path, env={"MA_MEASURE": "SMD"})
    assert res.returncode == 0, res.stderr
    rows = _rows(tmp_path / "tables" / "robustness_t.csv")
    primary, conventional = rows[0], rows[1]
    assert primary["analysis"].startswith("Primary") and conventional["analysis"].startswith("Sensitivity: REML, conventional")
    assert abs(float(conventional["lo"]) - -0.7257) < 1e-3 and abs(float(conventional["hi"]) - -0.2783) < 1e-3
    assert float(primary["lo"]) <= float(conventional["lo"]) + 1e-9
    assert float(primary["hi"]) >= float(conventional["hi"]) - 1e-9
    assert "was narrower than the conventional one" in primary["note"]
    results = (tmp_path / "manuscript_snippets" / "robustness_t_results.md").read_text(encoding="utf-8")
    assert "95% CI -0.73 to -0.28" in results and "so the conventional interval is reported" in results


# --------------------------------------------------------------------------------------
# 2. Forest plot with a common-effect diamond under the random-effects one
# --------------------------------------------------------------------------------------
# Heterogeneous trials: common effect RR 0.97 (0.81 to 1.16), random effects 0.77 (0.46 to 1.28).
HETEROGENEOUS = (_binary("A", 20, 200, 40, 200) + _binary("B", 27, 150, 30, 150) + _binary("C", 42, 100, 30, 100)
                 + _binary("D", 18, 120, 30, 120) + _binary("E", 330, 1000, 300, 1000))


@BASE
def test_forest_plot_shows_the_primary_random_effects_model_only(tmp_path):
    work = _project(tmp_path, HETEROGENEOUS)
    (work / "figures").mkdir()
    # The template writes PNG; an uncompressed PDF of the same drawing keeps its text readable.
    res = _r(MODELS + f'''
      stopifnot(abs(bin_model$TE.common - bin_model$TE.random) > 0.1)      # the two models differ here
      png <- function(filename, ...) grDevices::pdf(sub("png$", "pdf", filename), compress = FALSE)
      source("{PAIRWISE}/05_plots.R")
      print(bin_model)
    ''', work)
    assert res.returncode == 0, res.stderr
    drawn = (work / "figures" / "forest_binary.pdf").read_bytes()
    assert b"(Random eff" in drawn
    assert b"(Common eff" not in drawn
    assert "Random effects model" in res.stdout and "Common effect model" not in res.stdout
    # a model handed over with the random-effects part switched off is refused, not drawn
    res = _r(MODELS + f'''
      bin_model <- update(bin_model, random = FALSE, common = TRUE)
      png <- function(filename, ...) grDevices::pdf(sub("png$", "pdf", filename), compress = FALSE)
      source("{PAIRWISE}/05_plots.R")
    ''', work)
    assert res.returncode != 0 and "would not show the primary" in res.stderr


# --------------------------------------------------------------------------------------
# 3. Bayesian priors made for log ratios applied to a mean difference
# --------------------------------------------------------------------------------------
BAYES = pytest.mark.skipif(not _has_r_pkgs("metafor", "ggplot2", "bayesmeta"), reason="R packages not available")
# Mean differences in the outcome's own unit (say mmHg). REML + Hartung-Knapp: -17.9 (-26.9 to -8.9),
# tau 7. With half-normal(0.5) for tau and N(0, 4^2) for the effect: -14.1 (-17.4 to -10.7).
MD_TRIALS = "study,yi,sei\nA,-22,4\nB,-10,5\nC,-30,6\nD,-15,4.5\nE,-25,5\nF,-8,4\n"


@BAYES
def test_bayesian_model_for_a_mean_difference_needs_a_prior_scale_in_its_unit(tmp_path):
    (tmp_path / "md.csv").write_text(MD_TRIALS, encoding="utf-8")
    res = _rscript(PAIRWISE / "10_robustness.R", ["md.csv", "md"], tmp_path, env={"MA_MEASURE": "MD", "MA_TAU_SCALE": ""})
    assert res.returncode == 0, res.stderr
    rows = _rows(tmp_path / "tables" / "robustness_md.csv")
    bayes = [r for r in rows if r["analysis"].startswith("Bayesian")]
    assert len(bayes) == 1 and bayes[0]["status"] == "not run" and "MA_TAU_SCALE" in bayes[0]["note"]
    methods = (tmp_path / "manuscript_snippets" / "robustness_md_methods.md").read_text(encoding="utf-8")
    assert "we fitted Bayesian" not in methods and "Planned but not run: Bayesian RE" in methods
    assert "Bayesian" not in (tmp_path / "manuscript_snippets" / "robustness_md_results.md").read_text(encoding="utf-8")

    res = _rscript(PAIRWISE / "10_robustness.R", ["md.csv", "md"], tmp_path, env={"MA_MEASURE": "MD", "MA_TAU_SCALE": "10"})
    assert res.returncode == 0, res.stderr
    rows = _rows(tmp_path / "tables" / "robustness_md.csv")
    primary = rows[0]
    bayes = [r for r in rows if r["analysis"].startswith("Bayesian")]
    assert [r["analysis"] for r in bayes] == ["Bayesian RE, tau ~ half-normal(10.0)", "Bayesian RE, tau ~ half-normal(20.0)"]
    for r in bayes:
        # the posterior follows the data: near the REML estimate, and not a third as wide
        assert abs(float(r["est"]) - float(primary["est"])) < 1.0
        assert float(r["hi"]) - float(r["lo"]) > 0.8 * (float(primary["hi"]) - float(primary["lo"]))
    methods = (tmp_path / "manuscript_snippets" / "robustness_md_methods.md").read_text(encoding="utf-8")
    assert "an improper uniform prior on the pooled effect" in methods and "(scale 10.0 and 20.0)" in methods


@BAYES
def test_bayesian_priors_for_a_ratio_are_unchanged(tmp_path):
    (tmp_path / "rr.csv").write_text(
        "study,eI,nI,eC,nC\nA,12,100,20,100\nB,30,250,41,250\nC,8,80,15,82\nD,45,400,61,400\n", encoding="utf-8")
    res = _rscript(PAIRWISE / "10_robustness.R", ["rr.csv", "rr"], tmp_path, env={"MA_TAU_SCALE": ""})
    assert res.returncode == 0, res.stderr
    names = [r["analysis"] for r in _rows(tmp_path / "tables" / "robustness_rr.csv") if r["analysis"].startswith("Bayesian")]
    assert names == ["Bayesian RE, tau ~ half-normal(0.5)", "Bayesian RE, tau ~ half-normal(1.0)"]
    methods = (tmp_path / "manuscript_snippets" / "robustness_rr_methods.md").read_text(encoding="utf-8")
    assert "a vague normal prior (mean 0, SD 4) on the pooled effect" in methods and "(scale 0.5 and 1.0)" in methods


# --------------------------------------------------------------------------------------
# 4. Methods and Results paragraphs that claim more than the script did
# --------------------------------------------------------------------------------------
STRONG = "study,eI,nI,eC,nC\nA,12,100,20,100\nB,30,250,41,250\nC,8,80,15,82\nD,45,400,61,400\nE,22,200,30,198\nF,9,120,17,118\n"


@BAYES
def test_robustness_paragraphs_claim_only_what_the_script_did(tmp_path):
    (tmp_path / "in.csv").write_text(STRONG, encoding="utf-8")
    res = _rscript(PAIRWISE / "10_robustness.R", ["in.csv", "t"], tmp_path, env={"MA_TAU_SCALE": ""})
    assert res.returncode == 0, res.stderr
    methods = (tmp_path / "manuscript_snippets" / "robustness_t_methods.md").read_text(encoding="utf-8")
    # no ROB-ME judgement is made here and no funnel plot is drawn
    assert "ROB-ME" not in methods and "funnel" not in methods
    assert "small-study effects" in methods and "PET-PEESE" in methods
    report = (tmp_path / "robustness_t.md").read_text(encoding="utf-8")
    assert "Not done by this script" in report and "ROB-ME" in report and "08_bias.R" in report
    # the posterior probability of benefit is 99.7%: not "100%"
    rows = _rows(tmp_path / "tables" / "robustness_t.csv")
    bayes = next(r for r in rows if r["analysis"].startswith("Bayesian"))
    assert "P(benefit) 99." in bayes["note"]
    results = (tmp_path / "manuscript_snippets" / "robustness_t_results.md").read_text(encoding="utf-8")
    assert "100%" not in results and "probability of any benefit of more than 99%" in results
    # no year column: the TSA is not run, and the reason names the column
    tsa = next(r for r in rows if r["analysis"].startswith("TSA"))
    assert tsa["status"] == "not run" and "no `year` column" in tsa["note"] and "Implausible" not in tsa["note"]


@ROBUST
def test_methods_paragraph_with_two_trials_names_no_bias_method(tmp_path):
    (tmp_path / "two.csv").write_text("study,yi,sei\nA,-0.5,0.2\nB,-0.1,0.25\n", encoding="utf-8")
    res = _rscript(PAIRWISE / "10_robustness.R", ["two.csv", "t"], tmp_path, env={"MA_MEASURE": "SMD"})
    assert res.returncode == 0, res.stderr
    methods = (tmp_path / "manuscript_snippets" / "robustness_t_methods.md").read_text(encoding="utf-8")
    before_not_run = methods.split("Planned but not run")[0]
    assert "small-study" not in before_not_run and "ROB-ME" not in methods and "funnel" not in methods


# --------------------------------------------------------------------------------------
# 5. Instructions that promise "keep double-zero studies" from a model that drops them
# --------------------------------------------------------------------------------------
# Six sparse trials and G, with no events in either arm.
RARE = (_binary("A", 0, 200, 4, 100) + _binary("B", 1, 150, 5, 75) + _binary("C", 0, 300, 3, 150)
        + _binary("D", 2, 250, 7, 125) + _binary("E", 0, 120, 2, 60) + _binary("F", 1, 400, 6, 200)
        + _binary("G", 0, 80, 0, 300))


@BASE
def test_no_rare_events_analysis_keeps_a_double_zero_study_and_the_docs_say_so(tmp_path):
    work = _project(tmp_path, RARE)
    res = _r(MODELS + '''
      # metafor itself: the GLMM the instructions name drops the study, whatever it is given
      d <- rbind(bin_arms, bin_double_zero)
      with_g <- suppressWarnings(metafor::rma.glmm(measure = "OR", ai = ai, n1i = n1i, ci = ci, n2i = n2i, data = d, model = "UM.FS"))
      without <- suppressWarnings(metafor::rma.glmm(measure = "OR", ai = ai, n1i = n1i, ci = ci, n2i = n2i, data = bin_arms, model = "UM.FS"))
      stopifnot(nrow(d) == 7, with_g$k == 6, abs(with_g$b[1] - without$b[1]) < 1e-8)
    ''', work)
    assert res.returncode == 0, res.stderr
    rows = _rows(work / "tables" / "rare_events_sensitivity.csv")
    assert [r["k"] for r in rows] == ["6", "6", "6"]                      # seven studies in the sheet
    assert [r["study"] for r in _rows(work / "tables" / "excluded_double_zero.csv")] == ["G"]
    for doc in (REPO / "ma-meta-analysis" / "SKILL.md", REPO / "ma-end-to-end" / "references" / "methods-best-practices.md"):
        text = " ".join(doc.read_text(encoding="utf-8").split())
        assert "keep double-zero studies" not in text, doc
        assert "in none of" in text and "drops it from the fit" in text, doc
