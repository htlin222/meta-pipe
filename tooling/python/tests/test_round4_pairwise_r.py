"""Fourth audit round, pairwise R templates: the script ran and the result was wrong or never computed.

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
# 1. Prediction interval narrower than the confidence interval
# --------------------------------------------------------------------------------------
# WIDE: Hartung-Knapp variance above the conventional one (tau2 = 0, q = 1.2). meta's default
# prediction interval was -1.00 to -0.10 against a confidence interval of -1.05 to -0.06.
# CLOSE: five studies that agree closely, so the Hartung-Knapp variance is far below the
# conventional one; metafor's predict() gave -0.52 to -0.48.
WIDE = "yi <- c(-0.66, -0.58, -0.76, 0.56); se <- c(0.27, 0.18, 0.58, 0.61)"
CLOSE = "yi <- c(-0.5, -0.52, -0.48, -0.5, -0.51); se <- c(0.2, 0.25, 0.3, 0.22, 0.5)"
# Independent of the scripts: Higgins 2009 with the larger of the two variances of the mean.
EXPECTED_PI = """
  conv <- metafor::rma(yi, sei = se, method = "REML", test = "z")
  hk <- metafor::rma(yi, sei = se, method = "REML", test = "knha")
  half <- qt(0.975, length(yi) - 2) * sqrt(conv$tau2 + max(conv$se, hk$se)^2)
  expected <- c(conv$b[1] - half, conv$b[1] + half)
"""


@BASE
@pytest.mark.parametrize("data", [WIDE, CLOSE])
def test_prediction_interval_contains_the_confidence_interval(tmp_path, data):
    code = f"""
      suppressMessages(library(meta))
      {data}
      cont_model <- metagen(yi, se, sm = "SMD", method.tau = "REML", method.random.ci = "HK")
      source("{PUBQ}/10_hakn_prediction.R")
      p <- read.csv("tables/prediction_intervals.csv")
      {EXPECTED_PI}
      stopifnot(p$pi_low < p$ci_low, p$pi_high > p$ci_high,
                abs(p$pi_low - expected[1]) < 1e-6, abs(p$pi_high - expected[2]) < 1e-6,
                grepl("k-2", p$pi_method, fixed = TRUE))
      # never narrower than the conventional interval of Higgins 2009 (meta: "HTS")
      hts <- metagen(yi, se, sm = "SMD", method.tau = "REML", method.random.ci = "HK",
                     prediction = TRUE, method.predict = "HTS")
      stopifnot(p$pi_low <= hts$lower.predict + 1e-9, p$pi_high >= hts$upper.predict - 1e-9)
      # the summary file states the same interval, and only that one
      txt <- readLines("tables/hakn_summary.txt")
      stopifnot(sum(grepl("Prediction interval", txt)) == 1,
                any(grepl(sprintf("%.4f to %.4f", p$pi_low, p$pi_high), txt, fixed = TRUE)))
      cat(if (p$k < 5) nzchar(p$pi_note) else !nzchar(ifelse(is.na(p$pi_note), "", p$pi_note)))
    """
    out = _r(code, tmp_path)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip().endswith("TRUE")


@BASE
def test_prediction_interval_with_two_studies_is_not_estimable(tmp_path):
    code = f"""
      suppressMessages(library(meta))
      bin_model <- metagen(c(-0.4, -0.1), c(0.2, 0.3), sm = "RR", method.tau = "REML", method.random.ci = "HK")
      source("{PUBQ}/10_hakn_prediction.R")
      p <- read.csv("tables/prediction_intervals.csv")
      stopifnot(is.na(p$pi_low), is.na(p$effect_pi_high), grepl("fewer than 3", p$pi_note))
    """
    out = _r(code, tmp_path)
    assert out.returncode == 0, out.stderr


@BASE
@pytest.mark.skipif(not _has_r_pkgs("ggplot2"), reason="ggplot2 not available")
@pytest.mark.parametrize("data", [WIDE, CLOSE])
def test_robustness_reports_the_same_prediction_interval(tmp_path, data):
    code = f"""
      {data}
      write.csv(data.frame(study = paste0("S", seq_along(yi)), yi = yi, sei = se), "in.csv", row.names = FALSE)
      {EXPECTED_PI}
      cat(sprintf("95%% PI %.2f to %.2f", expected[1], expected[2]))
    """
    expected = _r(code, tmp_path)
    assert expected.returncode == 0, expected.stderr
    run = _rscript(PAIRWISE / "10_robustness.R", ["in.csv", "t"], tmp_path, {"MA_MEASURE": "SMD"})
    assert run.returncode == 0, run.stderr
    primary = _rows(tmp_path / "tables" / "robustness_t.csv")[0]
    assert expected.stdout.strip() in primary["note"], primary["note"]


# --------------------------------------------------------------------------------------
# 2. Sparse binary data: the continuity correction was applied without a word
# --------------------------------------------------------------------------------------
# 4 events among 1,420 on the drug, 27 among 710 on placebo; three trials with an empty arm;
# G has no events at all. With 0.5 added to the zero-cell trials the inverse-variance model
# gives RR 0.10 (0.07 to 0.14); without a correction it is 0.07 (0.03 to 0.21).
RARE = (_binary("A", 0, 200, 4, 100) + _binary("B", 1, 150, 5, 75) + _binary("C", 0, 300, 3, 150)
        + _binary("D", 2, 250, 7, 125) + _binary("E", 0, 120, 2, 60) + _binary("F", 1, 400, 6, 200)
        + _binary("G", 0, 80, 0, 300))
COMMON = (_binary("A", 30, 200, 45, 200) + _binary("B", 22, 150, 30, 150) + _binary("C", 51, 300, 66, 300))


@BASE
def test_sparse_binary_data_get_an_analysis_without_continuity_correction(tmp_path):
    work = _project(tmp_path, RARE)
    out = _r(MODELS, work)
    assert out.returncode == 0, out.stderr
    assert "continuity correction" in out.stderr          # the reader is told
    rows = _rows(work / "tables" / "rare_events_sensitivity.csv")
    assert [r["status"] for r in rows] == ["fitted"] * 3
    primary, mh, glmm = rows
    assert (primary["measure"], mh["measure"], glmm["measure"]) == ("RR", "RR", "OR")
    assert "3 of 6 studies in the model have a zero cell" in primary["note"]
    assert "1 left out for no events in either arm" in primary["note"]
    # Mantel-Haenszel without correction, by hand: sum(a * n2 / N) / sum(c * n1 / N).
    trials = [(0, 200, 4, 100), (1, 150, 5, 75), (0, 300, 3, 150), (2, 250, 7, 125), (0, 120, 2, 60), (1, 400, 6, 200)]
    rr_mh = (sum(a * n2 / (n1 + n2) for a, n1, c, n2 in trials)
             / sum(c * n1 / (n1 + n2) for a, n1, c, n2 in trials))
    assert abs(float(mh["estimate"]) - rr_mh) < 1e-9
    # The corrected primary estimate is nearer the null and its interval is narrower on the
    # log scale: the difference the table exists to show. (Until round 5 the interval was
    # under half as wide, 0.07 to 0.14: the Hartung-Knapp interval, here narrower than the
    # conventional one, which is now the one reported: 0.04 to 0.25.)
    import math
    width = lambda r: math.log(float(r["ci_high"])) - math.log(float(r["ci_low"]))
    assert float(primary["estimate"]) > 1.3 * float(mh["estimate"])
    assert width(primary) < width(mh)
    assert abs(float(primary["ci_low"]) - 0.0401) < 1e-3 and abs(float(primary["ci_high"]) - 0.2492) < 1e-3
    assert abs(float(glmm["estimate"]) - float(mh["estimate"])) < 0.01


@BASE
def test_data_that_are_not_sparse_say_so_and_replace_an_old_table(tmp_path):
    work = _project(tmp_path, COMMON)
    (work / "tables").mkdir()
    (work / "tables" / "rare_events_sensitivity.csv").write_text("analysis\nfrom an earlier run\n", encoding="utf-8")
    out = _r(MODELS, work)
    assert out.returncode == 0, out.stderr
    rows = _rows(work / "tables" / "rare_events_sensitivity.csv")
    assert len(rows) == 1 and "not sparse" in rows[0]["note"]
    assert "continuity correction" not in out.stderr


@BASE
def test_a_sensitivity_model_that_cannot_be_fitted_is_a_row_not_a_gap(tmp_path):
    # No event in any control arm: the Mantel-Haenszel risk ratio has a zero denominator.
    work = _project(tmp_path, _binary("A", 3, 100, 0, 100) + _binary("B", 2, 120, 0, 115) + _binary("C", 4, 90, 0, 95))
    out = _r(MODELS, work)
    assert out.returncode == 0, out.stderr
    rows = _rows(work / "tables" / "rare_events_sensitivity.csv")
    assert len(rows) == 3
    mh = rows[1]
    assert mh["status"] == "not fitted" and mh["note"] and mh["estimate"] in ("NA", "")


# --------------------------------------------------------------------------------------
# 3. Dose-response: a fit that did not converge was reported as the primary result
# --------------------------------------------------------------------------------------
DOSE = pytest.mark.skipif(not _has_r_pkgs("dosresmeta", "ggplot2"), reason="dosresmeta not available")
ALCOHOL = """
  suppressMessages(library(dosresmeta)); data(alcohol_cvd)
  write.csv(alcohol_cvd[c("id", "author", "type", "dose", "cases", "n", "logrr", "se")], "in.csv", row.names = FALSE)
"""


@DOSE
def test_dose_response_primary_model_is_a_converged_fit(tmp_path):
    assert _r(ALCOHOL, tmp_path).returncode == 0
    run = _rscript(PAIRWISE / "11_dose_response.R", ["in.csv", "t"], tmp_path, {"DR_DOSES": "30,60", "DR_REF": "0"})
    assert run.returncode == 0, run.stderr
    # Independent fit: the same spline basis, iterated until dosresmeta reports convergence.
    code = """
      suppressMessages(library(dosresmeta)); d <- read.csv("in.csv"); d <- d[order(d$id, d$dose), ]
      kn <- unname(quantile(d$dose, c(0.10, 0.50, 0.90)))
      pp <- function(u) pmax(u, 0)^3
      sp <- function(x) cbind(x, (pp(x - kn[1]) - pp(x - kn[2]) * (kn[3] - kn[1]) / (kn[3] - kn[2]) +
                                    pp(x - kn[3]) * (kn[2] - kn[1]) / (kn[3] - kn[2])) / (kn[3] - kn[1])^2)
      fit <- function(maxiter) suppressWarnings(dosresmeta(logrr ~ sp(dose), id = id, type = type, se = se, cases = cases,
                                                           n = n, data = d, proc = "1stage", method = "reml",
                                                           control = list(maxiter = maxiter)))
      good <- fit(5000); stopifnot(isTRUE(good$converged))
      # the package default (100 iterations) does not converge here: the case the script hid
      stopifnot(!isTRUE(fit(100)$converged))
      X <- sp(c(30, 60)) - sp(c(0, 0))
      se <- sqrt(rowSums((X %*% vcov(good)) * X))
      cat(sprintf("%.6f %.6f %.6f", exp(X %*% coef(good)), exp(X %*% coef(good) - 1.96 * se), exp(X %*% coef(good) + 1.96 * se)), sep = "\\n")
    """
    ref = _r(code, tmp_path)
    assert ref.returncode == 0, ref.stderr
    expected = [[float(x) for x in line.split()] for line in ref.stdout.strip().splitlines()]
    spline = [r for r in _rows(tmp_path / "tables" / "dose_response_t.csv") if r["model"] == "Spline (one-stage)"]
    assert len(spline) == 2
    for row, exp in zip(spline, expected):
        got = [float(row["rr"]), float(row["lo"]), float(row["hi"])]
        assert all(abs(g - e) < 5e-5 * e for g, e in zip(got, exp)), (got, exp)
    assert "NOT FITTED" not in (tmp_path / "dose_response_t.md").read_text(encoding="utf-8")


@DOSE
def test_dose_response_names_a_fit_that_did_not_converge_and_labels_each_model(tmp_path):
    assert _r(ALCOHOL, tmp_path).returncode == 0
    run = _rscript(PAIRWISE / "11_dose_response.R", ["in.csv", "t"], tmp_path, {"DR_MAXITER": "100"})
    assert run.returncode == 0, run.stderr
    assert "did not converge" in run.stderr
    models = {r["model"] for r in _rows(tmp_path / "tables" / "dose_response_t.csv")}
    assert models == {"Spline (two-stage)", "Linear (one-stage)"}
    report = (tmp_path / "dose_response_t.md").read_text(encoding="utf-8")
    assert "NOT FITTED: spline, one-stage model did not converge in 100 iterations" in report
    assert "spline model: two-stage, linear model: one-stage" in report
    methods = (tmp_path / "manuscript_snippets" / "dose_response_t_methods.md").read_text(encoding="utf-8")
    assert "The primary model was a one-stage" not in methods
    assert "the linear trend is from a one-stage and the spline from a two-stage" in methods


# --------------------------------------------------------------------------------------
# 4. Robustness set: an analysis that did not run left no row, and the Methods text claimed it
# --------------------------------------------------------------------------------------
ROBUST = pytest.mark.skipif(not _has_r_pkgs("metafor", "ggplot2"), reason="R packages not available")
ROBUST_SET = ["PET-PEESE", "selection model", "Limit meta-analysis", "Trim-and-fill", "TSA-adjusted CI"]


@ROBUST
def test_robustness_records_every_analysis_that_did_not_run(tmp_path):
    # Two trials with generic input: no bias-adjustment method can be fitted, and there are no counts for a TSA.
    (tmp_path / "in.csv").write_text("study,yi,sei\nA,-0.4,0.2\nB,-0.1,0.3\n", encoding="utf-8")
    run = _rscript(PAIRWISE / "10_robustness.R", ["in.csv", "t"], tmp_path, {"MA_MEASURE": "HR"})
    assert run.returncode == 0, run.stderr
    rows = _rows(tmp_path / "tables" / "robustness_t.csv")
    assert rows[0]["status"] == "fitted" and "not estimable" in rows[0]["note"]     # the prediction interval, k = 2
    for name in ROBUST_SET:
        match = [r for r in rows if name in r["analysis"]]
        assert len(match) == 1, name
        assert match[0]["status"] == "not run" and match[0]["note"] and match[0]["est"] in ("NA", ""), match[0]
        assert f"NOT RUN: {match[0]['analysis']}" in run.stderr
    report = (tmp_path / "robustness_t.md").read_text(encoding="utf-8")
    # One report line per row that did not run. The Bayesian row is one of them where bayesmeta is not
    # installed (as in CI), so the count comes from the table, not from a fixed number.
    not_run = [r for r in rows if r["status"] == "not run"]
    assert len(not_run) >= len(ROBUST_SET)
    assert report.count("| NOT RUN |") == len(not_run) and "NA (NA to NA)" not in report

    methods = (tmp_path / "manuscript_snippets" / "robustness_t_methods.md").read_text(encoding="utf-8")
    done, planned = methods.split("Planned but not run:") if "Planned but not run:" in methods else (methods, "")
    # The text used to say "in three ways. First ... Third ..." and "adjusted the estimate with
    # PET-PEESE, a three-parameter selection model and limit meta-analysis".
    for claim in ("PET-PEESE", "selection model", "limit meta-analysis", "trim-and-fill", "trial sequential analysis"):
        assert claim not in done, claim
    assert "three ways" not in done and "Third," not in done
    ways = sum(word in done for word in ("First,", "Second,", "Third,"))
    # Where bayesmeta is not installed (as in CI) the Bayesian analysis is not run either, and the text says so.
    one = "As a sensitivity analysis" in done or "None of the planned sensitivity analyses" in done
    assert {0: one, 2: "two ways" in done}.get(ways, False), done
    for name in ("PET-PEESE", "selection model", "Limit meta-analysis", "Trim-and-fill", "TSA-adjusted CI"):
        assert name in planned, name


@ROBUST
def test_robustness_methods_text_lists_the_analyses_that_ran(tmp_path):
    rows_in = ["study,yi,sei"] + [f"S{i},{y},{s}" for i, (y, s) in enumerate(
        [(-0.51, 0.34), (-0.41, 0.22), (-0.09, 0.46), (-0.34, 0.17), (-0.82, 0.51), (-0.2, 0.12), (-0.6, 0.4),
         (0.05, 0.15), (-0.45, 0.3), (-0.3, 0.25), (-0.7, 0.45)])]
    (tmp_path / "in.csv").write_text("\n".join(rows_in) + "\n", encoding="utf-8")
    run = _rscript(PAIRWISE / "10_robustness.R", ["in.csv", "t"], tmp_path, {"MA_MEASURE": "HR"})
    assert run.returncode == 0, run.stderr
    rows = {r["analysis"]: r for r in _rows(tmp_path / "tables" / "robustness_t.csv")}
    methods = (tmp_path / "manuscript_snippets" / "robustness_t_methods.md").read_text(encoding="utf-8")
    done = methods.split("Planned but not run:")[0]
    claims = {"PET-PEESE": "PET-PEESE", "selection model": "selection model", "Limit meta-analysis": "limit meta-analysis",
              "Trim-and-fill": "trim-and-fill"}
    for key, claim in claims.items():
        row = next(r for a, r in rows.items() if key in a)
        assert (claim in done) == (row["status"] == "fitted"), (key, row["status"])
    assert any(r["status"] == "fitted" for a, r in rows.items() if "PET-PEESE" in a)   # the fixture does exercise the claim
    assert "trial sequential analysis" not in done                                      # no counts: no TSA


# --------------------------------------------------------------------------------------
# 5. Meta-regression: an empty covariate passed the gate as "same value in every trial"
# --------------------------------------------------------------------------------------
METAREG = pytest.mark.skipif(not _has_r_pkgs("metafor", "yaml"), reason="R packages not available")
MR_ENV = {"MR_COVARIATES": "age:continuous:10", "MA_MEASURE": "HR", "MR_PERM": "0"}
MR_TRIALS = [(-0.42, 0.15), (-0.10, 0.22), (-0.55, 0.18), (-0.31, 0.12), (0.05, 0.25), (-0.61, 0.20), (-0.24, 0.14),
             (-0.38, 0.28), (-0.02, 0.16), (-0.47, 0.19), (-0.29, 0.11), (-0.66, 0.27)]
MR_AGE = [48, 61, 44, 52, 68, 41, 57, 50, 66, 46, 55, 40]


def _metareg_inputs(tmp_path: Path, label, ages=MR_AGE) -> None:
    (tmp_path / "in.csv").write_text(
        "study,yi,sei\n" + "".join(f"Trial {i + 1},{y},{s}\n" for i, (y, s) in enumerate(MR_TRIALS)), encoding="utf-8")
    (tmp_path / "cov.csv").write_text(
        "study,age\n" + "".join(f"{label(i + 1)},{'' if a is None else a}\n" for i, a in enumerate(ages)), encoding="utf-8")


@METAREG
def test_meta_regression_stops_when_no_study_label_matches_the_covariate_file(tmp_path):
    # "trial 1" against "Trial 1": the join found nothing, the table said "no_variation: same value
    # in every trial" for a covariate that ranges from 40 to 68, and the Stage 06 gate accepts that status.
    _metareg_inputs(tmp_path, lambda i: f"trial {i}")
    run = _rscript(PAIRWISE / "12_meta_regression.R", ["in.csv", "t", "cov.csv"], tmp_path, MR_ENV)
    assert run.returncode != 0
    assert "labels do not match" in run.stderr
    assert not (tmp_path / "tables" / "meta_regression_t.csv").exists()


@METAREG
def test_meta_regression_fits_when_labels_match_and_counts_trials_without_a_value(tmp_path):
    _metareg_inputs(tmp_path, lambda i: f"Trial {i}")
    run = _rscript(PAIRWISE / "12_meta_regression.R", ["in.csv", "t", "cov.csv"], tmp_path, MR_ENV)
    assert run.returncode == 0, run.stderr
    (row,) = _rows(tmp_path / "tables" / "meta_regression_t.csv")
    assert row["status"] == "fitted" and row["k"] == "12"
    # Four trials without a value: 8 left, below the 10 needed. The reason says how many are missing.
    _metareg_inputs(tmp_path, lambda i: f"Trial {i}", ages=MR_AGE[:8] + [None] * 4)
    run = _rscript(PAIRWISE / "12_meta_regression.R", ["in.csv", "t", "cov.csv"], tmp_path, MR_ENV)
    assert run.returncode == 0, run.stderr
    (row,) = _rows(tmp_path / "tables" / "meta_regression_t.csv")
    assert row["status"] == "too_few_studies" and "4 of 12 trials have no value" in row["reason"]


@METAREG
def test_meta_regression_empty_covariate_column_is_a_failure_not_no_variation(tmp_path):
    (tmp_path / "in.csv").write_text(
        "study,yi,sei,age\n" + "".join(f"Trial {i + 1},{y},{s},\n" for i, (y, s) in enumerate(MR_TRIALS)), encoding="utf-8")
    run = _rscript(PAIRWISE / "12_meta_regression.R", ["in.csv", "t"], tmp_path, MR_ENV)
    assert run.returncode == 0, run.stderr
    (row,) = _rows(tmp_path / "tables" / "meta_regression_t.csv")
    assert row["status"] == "failed" and "no value in any of the 12 trials" in row["reason"]
    assert "ACTION NEEDED" in run.stderr            # a status the Stage 06 gate does not accept
