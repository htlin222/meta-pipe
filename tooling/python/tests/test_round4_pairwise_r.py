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
