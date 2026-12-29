"""Regression tests for the second round of "runs cleanly, result is wrong" fixes in the NMA code.

Each test reproduces one GitHub issue: the code finished without an error while two treatment
nodes had been pooled as one (#81), fractional counts had gone into a binomial model (#89), the
recorded prior was not the fitted prior (#88), the robustness tables used another reference
treatment than the primary analysis (#99), or the validator rejected the documented outputs (#78).
R tests are skipped when Rscript or the packages are missing; MCMC runs are a few hundred iterations.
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
NMAKIT = NMA / "assets" / "nmakit" / "nmakit.R"
R_DIR = NMA / "assets" / "r"
FIX = Path(__file__).parent / "fixtures" / "methods"


def _has_r_pkgs(*pkgs: str) -> bool:
    if not RSCRIPT:
        return False
    expr = "q(status = as.integer(!all(sapply(c(%s), requireNamespace, quietly = TRUE))))" % ",".join(
        f'"{p}"' for p in pkgs
    )
    return subprocess.run([RSCRIPT, "-e", expr], capture_output=True).returncode == 0


def _r(code: str, cwd: Path, env: dict | None = None, timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run([RSCRIPT, "-e", code], cwd=cwd, capture_output=True, text=True,
                          timeout=timeout, env={**os.environ, **(env or {})})


needs_nmakit = pytest.mark.skipif(not _has_r_pkgs("meta", "netmeta", "ggplot2"), reason="R with meta/netmeta/ggplot2 needed")

# --------------------------------------------------------------------------------------
# nmakit input checks
# --------------------------------------------------------------------------------------

PREP = f'''source("{NMAKIT}")
out <- tryCatch({{ p <- nma_prepare(d); cat("OK", paste(sort(unique(c(p$pairwise$treat1, p$pairwise$treat2))), collapse = "|"), "\\n") }},
                error = function(e) cat("STOP", conditionMessage(e), "\\n"))'''


@needs_nmakit
def test_nmakit_does_not_pool_two_nodes_that_differ_by_a_colon(tmp_path):
    """#81: 'A:B' and 'A-B' both became 'A-B' and were analysed as one treatment, with no message."""
    arms = '''d <- data.frame(study = rep(c("one", "two"), each = 2), treatment = c("Usual care", "A:B", "Usual care", "A-B"),
                             event = c(10, 20, 11, 22), n = 40)\n'''
    r = _r(arms + PREP, tmp_path)
    assert r.returncode == 0, r.stderr[-2000:]
    assert "STOP" in r.stdout and "'A:B'" in r.stdout and "'A-B'" in r.stdout, r.stdout
    # the same in contrast-level data, where the two labels can sit in different columns
    contrasts = '''d <- data.frame(study = c("one", "two"), treat1 = c("A:B", "Usual care"), treat2 = c("Usual care", "A-B"),
                                  TE = c(0.2, -0.3), seTE = c(0.1, 0.1))\n'''
    r = _r(contrasts + PREP, tmp_path)
    assert "STOP" in r.stdout and "'A:B'" in r.stdout, r.stdout + r.stderr[-2000:]
    # a colon that collides with nothing is still cleaned, and spacing alone is not a second node
    fine = '''d <- data.frame(study = rep(c("one", "two"), each = 2), treatment = c("Usual care", "A:B", "Usual  care", "C"),
                             event = c(10, 20, 11, 22), n = 40)\n'''
    r = _r(fine + PREP, tmp_path)
    assert "OK A-B|C|Usual care" in r.stdout, r.stdout + r.stderr[-2000:]
