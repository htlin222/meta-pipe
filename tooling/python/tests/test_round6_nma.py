"""Regression tests for round six of the network meta-analysis code: the open issues and the
leftovers of the earlier rounds. Each test reproduces one finding on a network of a few trials.
R tests are skipped when Rscript or a package is missing.
"""

from __future__ import annotations

import csv
import importlib.util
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
NMAKIT = NMA / "assets" / "nmakit" / "nmakit.R"
PKG_R = REPO / "packages" / "metapipe" / "R"


def _has_r_pkgs(*pkgs: str) -> bool:
    if not RSCRIPT:
        return False
    expr = "q(status = as.integer(!all(sapply(c(%s), requireNamespace, quietly = TRUE))))" % ",".join(
        f'"{p}"' for p in pkgs
    )
    return subprocess.run([RSCRIPT, "-e", expr], capture_output=True).returncode == 0


def _r(code: str, cwd: Path, env: dict | None = None, timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run([RSCRIPT, "-e", code], cwd=cwd, capture_output=True, text=True, timeout=timeout,
                          env={**os.environ, **(env or {})})


def _rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _fields(path: Path) -> dict:
    return {row["field"]: row["value"] for row in _rows(path)}


needs_bayes = pytest.mark.skipif(not _has_r_pkgs("gemtc", "rjags", "coda", "dplyr", "readr", "ggplot2"),
                                 reason="R with gemtc/rjags (JAGS) needed")

# Four treatments, one closed loop, seven two-arm trials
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
LONG = {"NMA_ADAPT": "1000", "NMA_ITER": "20000", "NMA_THIN": "5"}    # converges in a second or two
CLEAN = ("NMA_REF_TREAT", "NMA_SMALL_VALUES", "NMA_ADAPT", "NMA_ITER", "NMA_THIN", "NMA_LABELS", "NMA_OUTCOME",
         "NMA_SM", "NMA_METRIC", "NMA_MID", "NMA_NODESPLIT_ITER")


def _env(extra: dict) -> dict:
    return {**{k: v for k, v in os.environ.items() if k not in CLEAN}, "NMA_PARALLEL": "no", "NMA_TURNER": "no", **extra}


def _nma15(work: Path, env: dict):
    work.mkdir(exist_ok=True)
    shutil.copy(R_DIR / "nma_15_bayes_armlevel.R", work)
    (work / "arms_main.csv").write_text(ARMS, encoding="utf-8")
    return subprocess.run([RSCRIPT, "nma_15_bayes_armlevel.R", "arms_main.csv", "main"], cwd=work, capture_output=True, text=True,
                          timeout=300, env=_env({"NMA_REF_TREAT": "Usual care", **LONG, **env}))


# --------------------------------------------------------------------------------------
# nma_15: node-splitting models are held to the convergence criteria of the main model
# --------------------------------------------------------------------------------------

@needs_bayes
def test_nma15_node_splitting_that_did_not_converge_is_not_done(tmp_path):
    """Main model converged, node-split chains of 40 iterations (R-hat 2.6, effective sample size 23):
    the run record said "done" and the P values for inconsistency were written."""
    r = _nma15(tmp_path, {"NMA_NODESPLIT_ITER": "20000"})
    assert r.returncode == 0, r.stderr[-2000:]
    assert _fields(tmp_path / "tables" / "bayes_run_main.csv")["nodesplit"] == "done"
    assert (tmp_path / "tables" / "bayes_nodesplit_main.txt").exists()

    r = _nma15(tmp_path, {"NMA_NODESPLIT_ITER": "40"})
    assert r.returncode != 0 and "did not converge" in r.stderr, r.stderr[-2000:]
    meta = _fields(tmp_path / "tables" / "bayes_run_main.csv")
    assert meta["nodesplit"] == "failed" and "NMA_NODESPLIT_ITER" in meta["nodesplit_detail"]
    assert meta["convergence"] == "converged"                       # the main model did
    # the node-splitting results of the earlier run are gone; the main tables are there
    assert not (tmp_path / "tables" / "bayes_nodesplit_main.txt").exists()
    assert not (tmp_path / "bayes_nodesplit_main_summary.rds").exists()
    assert (tmp_path / "tables" / "bayes_or_vs_ref_main.csv").exists()
    # the package copy applies the same check
    assert "node-splitting model(s) did not converge" in (PKG_R / "bayes.R").read_text(encoding="utf-8")
