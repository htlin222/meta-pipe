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


@needs_nmakit
def test_nmakit_rejects_fractional_event_counts(tmp_path):
    """#89: 10.5 events of 40 gave a finite odds ratio and no issue. Counts are whole numbers."""
    frac = '''d <- data.frame(study = rep(c("one", "two"), each = 2), treatment = c("A", "B", "A", "C"),
                             event = c(10.5, 20, 11, 22), n = 40)\n'''
    r = _r(frac + PREP, tmp_path)
    assert r.returncode == 0, r.stderr[-2000:]
    assert "STOP" in r.stdout and "whole-number counts" in r.stdout and "one" in r.stdout, r.stdout
    frac_n = frac.replace("10.5", "10").replace("n = 40", "n = c(40.5, 40, 40, 40)")
    assert "STOP Column 'n'" in _r(frac_n + PREP, tmp_path).stdout
    # the wide layout goes through the same check
    wide = '''d <- data.frame(study = c("one", "two"), treat1 = "A", event1 = c(10.5, 11), n1 = 40,
                             treat2 = c("B", "C"), event2 = c(20, 22), n2 = 40)\n'''
    assert "whole-number counts" in _r(wide + PREP, tmp_path).stdout
    # events per person-time: the events are counts, the time is not
    rate = '''d <- data.frame(study = rep(c("one", "two"), each = 2), treatment = c("A", "B", "A", "C"),
                             event = c(10, 20, 11, 22), time = c(100.5, 98.2, 77.1, 80))\n'''
    assert "OK A|B|C" in _r(rate + PREP, tmp_path).stdout
    assert "whole-number counts" in _r(rate.replace("c(10, 20", "c(10.5, 20") + PREP, tmp_path).stdout
    # integer counts, continuous outcomes and contrasts are untouched
    ok = frac.replace("10.5", "10")
    cont = '''d <- data.frame(study = rep(c("one", "two"), each = 2), treatment = c("A", "B", "A", "C"),
                             mean = c(1.5, 2.25, 1.1, 2.9), sd = c(1.2, 1.3, 0.9, 1.1), n = 40)\n'''
    contrast = '''d <- data.frame(study = c("one", "two"), treat1 = c("B", "C"), treat2 = "A", TE = c(0.25, -0.35), seTE = c(0.11, 0.12))\n'''
    for code in (ok, cont, contrast):
        r = _r(code + PREP, tmp_path)
        assert "OK A|B|C" in r.stdout, r.stdout + r.stderr[-2000:]
