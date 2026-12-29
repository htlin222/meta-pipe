"""Regression tests for the third audit round of the network meta-analysis code.

Same bug type as rounds 1 and 2: the script ran to the end and the output looked normal, but a
number was wrong, a check was reported as passed without having been run, or a statement was made
about treatments that had not been compared. Each test reproduces one finding on netmeta's
`smokingcessation` or `Senn2013` data or on a network of a few trials, and compares with netmeta
called directly where there is a number to compare. R tests are skipped when Rscript or a package
is missing.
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
NMA = REPO / "ma-network-meta-analysis"
NMAKIT = NMA / "assets" / "nmakit" / "nmakit.R"
R_DIR = NMA / "assets" / "r"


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


def _rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


# smoking cessation, 24 trials of 4 treatments, two of them three-arm: all contrasts, as netmeta wants them
SMOKING = '''
suppressMessages(library(netmeta))
data(smokingcessation, package = "netmeta")
p <- pairwise(list(treat1, treat2, treat3), event = list(event1, event2, event3), n = list(n1, n2, n3),
              data = smokingcessation, sm = "OR")
full <- data.frame(study = paste0("S", p$studlab), treat1 = as.character(p$treat1), treat2 = as.character(p$treat2),
                   TE = p$TE, seTE = p$seTE, stringsAsFactors = FALSE)
'''

# --------------------------------------------------------------------------------------
# nma_18: a three-arm trial is two correlated contrasts, not three independent ones
# --------------------------------------------------------------------------------------


@pytest.mark.skipif(not _has_r_pkgs("netmeta", "nmathresh", "dplyr", "readr"), reason="R with netmeta/nmathresh needed")
def test_nma18_threshold_analysis_counts_a_multiarm_trial_once(tmp_path):
    """Given all three contrasts of a three-arm trial (the format nma_02 writes), the threshold
    analysis used 28 data points for 26 independent contrasts: its standard errors were smaller
    than netmeta's at the same tau^2 (B vs A 0.311 for 0.340 with reference C)."""
    code = SMOKING + f'''
      write.csv(full, "full.csv", row.names = FALSE)
      third <- ave(seq_along(full$study), full$study, FUN = seq_along) == 3
      write.csv(full[!third, ], "shared_treat1.csv", row.names = FALSE)     # A vs C, A vs D: arm A in treat1
      commandArgs <- function(trailingOnly = TRUE) c("full.csv", "none", "t")
      source("{R_DIR / "nma_18_decision_threshold.R"}")
      stopifnot(n_con == 26, nrow(thr_tbl) == 26, sum(thr_tbl$study == "S1") == 2)
      nm0 <- netmeta(TE, seTE, treat1, treat2, study, data = full, reference.group = REF, sm = "OR",
                     method.tau = "REML", common = FALSE)
      stopifnot(abs(tau2_bar - nm0$tau2) < 1e-6)
      gls_d <- as.numeric(H_mat %*% ext$TE)
      stopifnot(max(abs(sqrt(diag(V_post_gls)) - nm0$seTE.random[trts_nonref, REF])) < 1e-5,
                max(abs(gls_d - nm0$TE.random[trts_nonref, REF])) < 1e-5)
      # two contrasts that share the arm in treat1 are correlated too
      commandArgs <- function(trailingOnly = TRUE) c("shared_treat1.csv", "none", "u")
      source("{R_DIR / "nma_18_decision_threshold.R"}")
      i <- which(ext$study == "S1")
      stopifnot(n_con == 26, length(i) == 2, V_lik[i[1], i[2]] > 0, V_re[i[1], i[2]] > V_lik[i[1], i[2]])
      # a trial whose rows are neither all comparisons nor k - 1 with a common arm is refused
      bad <- rbind(full, data.frame(study = "S3", treat1 = "B", treat2 = "D", TE = 0.1, seTE = 0.3))
      write.csv(bad, "bad.csv", row.names = FALSE)
      commandArgs <- function(trailingOnly = TRUE) c("bad.csv", "none", "v")
      msg <- tryCatch({{ source("{R_DIR / "nma_18_decision_threshold.R"}"); "ran" }}, error = function(e) conditionMessage(e))
      stopifnot(msg != "ran", grepl("S3", msg))
    '''
    res = _r(code, tmp_path, env={"NMA_SKIP_FIG": "yes", "NMA_SMALL_VALUES": "undesirable", "NMA_REF_TREAT": "A"})
    assert res.returncode == 0, (res.stdout[-800:], res.stderr[-2500:])
    assert "3-arm trial entered as 2 contrasts vs A (exact shared-arm covariance)" in res.stdout
