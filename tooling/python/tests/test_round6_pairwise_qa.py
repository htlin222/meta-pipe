"""Sixth round, pairwise R templates, manuscript build and QA scripts: known leftovers of the audit rounds.

Each test reproduces one result that looked normal and was wrong, never computed, or a check
that did not block. R tests are skipped when R or a package is missing.
"""

from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
RSCRIPT = shutil.which("Rscript")
PAIRWISE = REPO / "ma-meta-analysis" / "assets" / "r"
PY = REPO / "tooling" / "python"


def _has_r_pkgs(*pkgs: str) -> bool:
    if not RSCRIPT:
        return False
    expr = "q(status = as.integer(!all(sapply(c(%s), requireNamespace, quietly = TRUE))))" % ",".join(
        f'"{p}"' for p in pkgs
    )
    return subprocess.run([RSCRIPT, "-e", expr], capture_output=True).returncode == 0


def need(*pkgs: str) -> None:
    if not _has_r_pkgs(*pkgs):
        pytest.skip("R or packages not available: " + ", ".join(pkgs))


def _rscript(script: Path, args: list[str], cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([RSCRIPT, str(script), *args], cwd=cwd, capture_output=True, text=True,
                          timeout=300, env={**os.environ, **(env or {})})


def _r(code: str, cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([RSCRIPT, "-e", code], cwd=cwd, capture_output=True, text=True,
                          timeout=300, env={**os.environ, **(env or {})})


def _py(script: Path, *args: str, cwd: Path | None = None, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *args], cwd=cwd, capture_output=True, text=True,
                          timeout=300, env={**os.environ, **(env or {})})


def _rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# --- 12_meta_regression.R ---------------------------------------------------------------

def _mr_fixture(tmp_path: Path) -> Path:
    """30 trials in three groups that agree far more closely than their standard errors predict."""
    lines = ["study,yi,sei,region,dose,age"]
    for i in range(30):
        grp = "ABC"[i // 10]
        yi = {"A": -0.5, "B": -0.5, "C": -0.1}[grp] + (-0.01 if i % 2 == 0 else 0.01)
        lines.append(f"T{i + 1},{yi:.3f},{[0.2, 0.3, 0.25][i % 3]},{grp},{i % 10 + 1},")
    return _write(tmp_path / "in.csv", "\n".join(lines) + "\n")


def test_meta_regression_interval_guard_holm_count_and_omnibus_wording(tmp_path):
    need("metafor")
    run = _rscript(PAIRWISE / "12_meta_regression.R", [str(_mr_fixture(tmp_path)), "t"], tmp_path,
                   {"MA_MEASURE": "SMD", "MR_PERM": "0", "MR_COVARIATES": "region:categorical;dose:continuous;age:continuous;sex"})
    assert run.returncode == 0, run.stderr
    rows = {r["term"]: r for r in _rows(tmp_path / "tables" / "meta_regression_t.csv") if r["status"] == "fitted"}
    c = rows["C vs A"]
    # Hartung-Knapp alone: 0.39 to 0.41. Conventional: 0.19 to 0.61.
    assert float(c["lo"]) == pytest.approx(0.193, abs=0.01) and float(c["hi"]) == pytest.approx(0.610, abs=0.01)
    assert c["interval"].startswith("conventional")
    assert float(rows["B vs A"]["p"]) > 0.9
    results = (tmp_path / "manuscript_snippets" / "meta_regression_t_results.md").read_text()
    # the omnibus P value is not attached to the interval of one coefficient
    assert "-0.21 to 0.21, conventional interval) for B vs A" in results
    assert results.count("Holm-adjusted P") == 2 and "the test of the covariate as a whole gave Holm-adjusted P<0.001" in results
    methods = (tmp_path / "manuscript_snippets" / "meta_regression_t_methods.md").read_text()
    assert "for the 2 covariates analysed" in methods and "adjusted for the number of covariates" not in methods
    # MA_HK_ADHOC=none keeps the unmodified tests
    run = _rscript(PAIRWISE / "12_meta_regression.R", [str(tmp_path / "in.csv"), "n"], tmp_path,
                   {"MA_MEASURE": "SMD", "MR_PERM": "0", "MR_COVARIATES": "region:categorical", "MA_HK_ADHOC": "none"})
    assert run.returncode == 0, run.stderr
    raw = {r["term"]: r for r in _rows(tmp_path / "tables" / "meta_regression_n.csv")}
    assert float(raw["C vs A"]["hi"]) - float(raw["C vs A"]["lo"]) < 0.05


# --- 07_sensitivity.R -------------------------------------------------------------------

EXTRACTION_HEADER = "study_id,outcome_id,arm_label,n,mean,sd,events,total,outcome_type"
MODELS = f'source("{PAIRWISE}/02_effect_sizes.R"); source("{PAIRWISE}/03_models.R")'


def _pairwise_project(tmp_path: Path, trials: list[tuple]) -> Path:
    rows = []
    for study, e1, n1, e2, n2 in trials:
        rows += [f"{study},dth,Drug,,,,{e1},{n1},binary", f"{study},dth,Placebo,,,,{e2},{n2},binary"]
    _write(tmp_path / "05_extraction" / "extraction.csv", EXTRACTION_HEADER + "\n" + "\n".join(rows) + "\n")
    work = tmp_path / "06_analysis"
    work.mkdir()
    return work


def test_leave_one_out_is_written_to_tables(tmp_path):
    """The leave-one-out result stayed in the R session: no table, nothing for the manuscript to cite."""
    need("meta", "metafor", "dplyr", "readr")
    work = _pairwise_project(tmp_path, [("A", 12, 100, 20, 100), ("B", 5, 100, 10, 100), ("C", 8, 120, 15, 118), ("D", 30, 300, 36, 290)])
    res = _r(MODELS + f'; source("{PAIRWISE}/07_sensitivity.R")' + '''
      out <- read.csv("tables/leave_one_out_binary.csv")
      stopifnot(identical(as.character(out$omitted), c("A", "B", "C", "D", "none")), all(out$k == c(3, 3, 3, 3, 4)))
      # each row is the primary model refitted without that study; the last row is the primary model
      for (i in 1:4) {
        m <- update(bin_model, subset = -i)
        stopifnot(abs(out$estimate[i] - exp(m$TE.random)) < 1e-6, abs(out$lo[i] - exp(m$lower.random)) < 1e-6,
                  abs(out$hi[i] - exp(m$upper.random)) < 1e-6)
      }
      stopifnot(abs(out$estimate[5] - exp(bin_model$TE.random)) < 1e-9, abs(out$hi[5] - exp(bin_model$upper.random)) < 1e-9)
    ''', work)
    assert res.returncode == 0, res.stderr[-2500:]


def test_primary_model_labels_studies_by_name(tmp_path):
    """`bin_es$slab` is NULL (escalc keeps slab as an attribute), so every study was labelled 1, 2, 3 in
    the forest plot, the funnel plot and the leave-one-out output."""
    need("meta", "metafor", "dplyr", "readr")
    work = _pairwise_project(tmp_path, [("Smith 2020", 12, 100, 20, 100), ("Lee 2021", 5, 100, 10, 100), ("Zero 2022", 0, 50, 0, 60)])
    res = _r(MODELS + '; stopifnot(setequal(bin_model$studlab, c("Smith 2020", "Lee 2021")), bin_model$k == 2)', work)
    assert res.returncode == 0, res.stderr[-2500:]


# --- 01_setup.R -------------------------------------------------------------------------

def test_setup_writes_a_lockfile_with_the_analysis_packages_and_no_project_library(tmp_path):
    """renv::init(bare = TRUE) + snapshot() on every source: an empty project library, every package
    downloaded again, and a lockfile that held renv alone."""
    need("renv", "meta", "metafor", "dplyr", "readr", "tidyr", "ggplot2", "gtsummary", "gt", "stringr")
    env = {"RENV_PATHS_ROOT": str(tmp_path / "renv-root"), "RENV_CONFIG_SANDBOX_ENABLED": "FALSE"}
    work = tmp_path / "06_analysis"
    work.mkdir()
    res = _rscript(PAIRWISE / "01_setup.R", [], work, env)
    assert res.returncode == 0, res.stderr[-2000:]
    assert sorted(p.name for p in work.iterdir()) == ["renv.lock"]      # no renv/ library, no .Rprofile
    lock = json.loads((work / "renv.lock").read_text())["Packages"]
    assert {"meta", "metafor", "dplyr", "gt"} <= set(lock)
    before = (work / "renv.lock").read_text()
    assert _rscript(PAIRWISE / "01_setup.R", [], work, env).returncode == 0
    assert (work / "renv.lock").read_text() == before
    # another version on record: stop, do not overwrite the record
    doc = json.loads(before)
    doc["Packages"]["meta"]["Version"] = "1.0-0"
    (work / "renv.lock").write_text(json.dumps(doc))
    res = _rscript(PAIRWISE / "01_setup.R", [], work, env)
    assert res.returncode != 0 and "meta (lockfile 1.0-0" in res.stderr
    assert json.loads((work / "renv.lock").read_text())["Packages"]["meta"]["Version"] == "1.0-0"
