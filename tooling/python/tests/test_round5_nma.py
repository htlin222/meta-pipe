"""Regression tests for the fifth audit round of the network meta-analysis code.

Same bug type as the earlier rounds: the script ran to the end, exited 0 and its output looked
final, while the chains had not converged, the numbers described other data, the figure showed
the opposite direction, or the nodes belonged to another project. Each test reproduces one finding
on a network of a few trials with short chains. R tests are skipped when Rscript or a package is
missing.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
RSCRIPT = shutil.which("Rscript")
NMA = REPO / "ma-network-meta-analysis"
R_DIR = NMA / "assets" / "r"


def _has_r_pkgs(*pkgs: str) -> bool:
    if not RSCRIPT:
        return False
    expr = "q(status = as.integer(!all(sapply(c(%s), requireNamespace, quietly = TRUE))))" % ",".join(
        f'"{p}"' for p in pkgs
    )
    return subprocess.run([RSCRIPT, "-e", expr], capture_output=True).returncode == 0


needs_bayes = pytest.mark.skipif(not _has_r_pkgs("gemtc", "rjags", "coda", "dplyr", "readr", "ggplot2"),
                                 reason="R with gemtc/rjags (JAGS) needed")
needs_figures = pytest.mark.skipif(not _has_r_pkgs("gemtc", "rjags", "coda", "dplyr", "readr", "ggplot2", "patchwork"),
                                   reason="R with gemtc/rjags (JAGS) and patchwork needed")

# Four treatments, one closed loop, seven two-arm trials. Lower event rates are better in the tests
# that set NMA_SMALL_VALUES=desirable.
ARMS = """study,treatment,event,n
s1,Usual care,30,100
s1,Drug A,22,100
s2,Usual care,33,110
s2,Drug A,25,110
s3,Usual care,28,95
s3,Drug B,35,95
s4,Usual care,31,105
s4,Drug B,40,105
s5,Drug A,20,90
s5,Drug B,34,90
s6,Usual care,29,100
s6,Drug C,27,100
s7,Usual care,32,100
s7,Drug C,30,100
"""
# the same network without two trials: what a "low risk of bias only" sensitivity run is fitted to
ARMS_SUBSET = "".join(line for line in ARMS.splitlines(keepends=True) if not line.startswith(("s2,", "s7,")))

LONG = {"NMA_ADAPT": "1000", "NMA_ITER": "20000", "NMA_THIN": "5"}    # converges in a second or two
SHORT = {"NMA_ADAPT": "20", "NMA_ITER": "40", "NMA_THIN": "1"}        # cannot converge
CLEAN = ("NMA_REF_TREAT", "NMA_SMALL_VALUES", "NMA_ADAPT", "NMA_ITER", "NMA_THIN", "NMA_LABELS", "NMA_OUTCOME")


def _env(extra: dict) -> dict:
    return {**{k: v for k, v in os.environ.items() if k not in CLEAN}, "NMA_PARALLEL": "no", "NMA_TURNER": "no", **extra}


def _nma15(work: Path, data: str, tag: str, chains: dict, env: dict | None = None, figures: bool = False):
    work.mkdir(exist_ok=True)
    shutil.copy(R_DIR / "nma_15_bayes_armlevel.R", work)
    if figures:
        shutil.copy(R_DIR / "nma_15_bayes_figures.R", work)
    (work / f"arms_{tag}.csv").write_text(data, encoding="utf-8")
    return subprocess.run([RSCRIPT, "nma_15_bayes_armlevel.R", f"arms_{tag}.csv", tag], cwd=work, capture_output=True, text=True,
                          timeout=300, env=_env({"NMA_REF_TREAT": "Usual care", "NMA_NODESPLIT_ITER": "300", **chains, **(env or {})}))


def _rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _fields(path: Path) -> dict:
    return {row["field"]: row["value"] for row in _rows(path)}


RESULT_TABLES = ("bayes_or_vs_ref_main.csv", "bayes_sucra_main.csv", "bayes_league_main.csv")


# --------------------------------------------------------------------------------------
# nma_15: chains that have not converged are not results
# --------------------------------------------------------------------------------------

@needs_bayes
def test_nma15_run_that_did_not_converge_writes_no_result_table_and_fails(tmp_path):
    """With 40 iterations (R-hat about 1.3, effective sample size about 25) the script wrote the same
    tables as a converged run, printed 'done main' and exited 0; R-hat > 1.05 was a console warning."""
    work = tmp_path / "w"
    r = _nma15(work, ARMS, "main", LONG)
    assert r.returncode == 0, r.stderr[-2000:]
    assert _fields(work / "tables" / "bayes_run_main.csv")["convergence"] == "converged"
    assert "Convergence: converged" in (work / "bayes_summary_main.txt").read_text()
    assert all((work / "tables" / t).exists() for t in RESULT_TABLES)

    r = _nma15(work, ARMS, "main", SHORT)
    assert r.returncode != 0 and "did not converge" in r.stderr, r.stdout[-500:] + r.stderr[-1500:]
    assert "done main" not in r.stdout
    # nothing that reads as a result is left, not even the tables of the earlier, converged run
    assert not [t for t in RESULT_TABLES if (work / "tables" / t).exists()]
    # what is needed to see why stays
    record = _fields(work / "tables" / "bayes_run_main.csv")
    assert record["convergence"] == "NOT CONVERGED" and "R-hat" in record["convergence_detail"]
    assert record["nodesplit"] == "not_run"
    assert (work / "bayes_summary_main.txt").read_text().startswith("NOT CONVERGED")
    diag = _rows(work / "tables" / "bayes_diagnostics_main.csv")
    assert any(float(row["rhat"]) >= 1.05 or float(row["ess"]) < 400 for row in diag)
    assert (work / "bayes_fit_main.rds").exists()


@needs_figures
def test_no_figures_from_a_fit_that_did_not_converge(tmp_path):
    work = tmp_path / "w"
    r = _nma15(work, ARMS, "main", SHORT, figures=True)
    assert r.returncode != 0
    assert not list((work / "figures").glob("bayes_forest_main.*")) and not list((work / "figures").glob("bayes_rankogram_main.*"))
    assert (work / "figures" / "bayes_trace_main_NOT_CONVERGED.pdf").exists()
    r = subprocess.run([RSCRIPT, "nma_15_bayes_figures.R", "main"], cwd=work, capture_output=True, text=True, timeout=300, env=_env({}))
    assert r.returncode != 0 and "did not converge" in r.stderr, r.stderr[-1500:]
