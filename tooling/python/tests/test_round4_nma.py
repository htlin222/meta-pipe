"""Regression tests for the fourth audit round of the network meta-analysis code.

Same bug type as the earlier rounds: the script ran to the end and the output looked normal, but a
rating was given for an assessment that was never made, a setting was assumed without a word, or a
failed step left no trace in the table. Each test reproduces one finding on a network of a few
trials or on netmeta's `smokingcessation` data. R tests are skipped when Rscript or a package is
missing.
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


needs_nmakit = pytest.mark.skipif(not _has_r_pkgs("meta", "netmeta", "ggplot2"), reason="R with meta/netmeta/ggplot2 needed")

# --------------------------------------------------------------------------------------
# nmakit: confidence in an estimate is not rated over domains that were not assessed
# --------------------------------------------------------------------------------------

# a star of six two-arm trials: no risk-of-bias column, no closed loop
STAR = f'''
suppressMessages(source("{NMAKIT}"))
star <- data.frame(studlab = paste0("T", 1:6), treat1 = c("B", "B", "C", "C", "D", "D"), treat2 = "A",
                   TE = c(-0.6, -0.7, -0.8, -0.9, -0.75, -0.65), seTE = 0.1, stringsAsFactors = FALSE)
cfg <- utils::modifyList(nma_defaults(), list(small_values = "desirable", sm = "MD", reference = "A", loo = FALSE, nsim = 2000))
'''


@needs_nmakit
def test_nmakit_gives_no_confidence_rating_when_a_cinema_domain_was_not_assessed(tmp_path):
    """Star network, no risk-of-bias data: within-study bias "not assessed", incoherence "not
    assessable", reporting bias and indirectness not even in the table, and three of the six
    comparisons were rated "High" (the other three "Moderate")."""
    res = _r(STAR + '''
      prep <- nma_prepare(star, cfg); net <- nma_fit(prep, cfg); rk <- nma_rank(net, cfg)
      cin <- nma_quality(net, rk, prep, cfg)$cinema
      stopifnot(nrow(cin) == 6,
                all(cin$within_study_bias == "not assessed"), all(cin$incoherence == "not assessable"),
                all(cin$reporting_bias == "not assessed"), all(cin$indirectness == "not assessed"),
                all(cin$domains_assessed == "2 of 6"),
                all(cin$confidence == "not rated"), !any(cin$confidence %in% c("High", "Moderate", "Low", "Very low")))
      # common-effect model: no prediction interval, so heterogeneity was not assessed either
      cfg_c <- utils::modifyList(cfg, list(model = "common"))
      cin_c <- nma_quality(net, nma_rank(net, cfg_c), prep, cfg_c)$cinema
      stopifnot(all(cin_c$heterogeneity == "not assessed"), all(cin_c$domains_assessed == "1 of 6"))
      # the summary rule itself: a rating only when all six domains have a judgement
      six <- c(within_study_bias = "ok", reporting_bias = "ok", indirectness = "ok", imprecision = "ok", heterogeneity = "ok", incoherence = "ok")
      stopifnot(.cinema_confidence(six) == "High",
                .cinema_confidence(replace(six, "imprecision", "some")) == "Moderate",
                .cinema_confidence(replace(six, c("imprecision", "incoherence"), c("some", "major"))) == "Very low",
                .cinema_confidence(replace(six, "indirectness", "not assessed")) == "not rated",
                .cinema_confidence(replace(six, "incoherence", "not assessable")) == "not rated",
                .cinema_confidence(six[c("imprecision", "heterogeneity")]) == "High")   # the caller passes all six
    ''', tmp_path)
    assert res.returncode == 0, (res.stdout[-800:], res.stderr[-2500:])


@needs_nmakit
def test_nmakit_bmj_forest_is_not_coloured_by_a_certainty_that_was_not_rated(tmp_path):
    """The BMJ-style forest coloured each marker by that rating ("High" purple) under the legend
    "Confidence in evidence". With nothing rated it is coloured by significance, and says so."""
    res = _r(STAR + '''
      r <- nma_run(star, small_values = "desirable", sm = "MD", reference = "A", style = "bmj", outdir = "out",
                   figures = "forest", formats = "png", dpi = 72, nsim = 2000, loo = FALSE, verbose = FALSE)
      cin <- read.csv("out/tables/cinema_preassessment.csv")
      stopifnot(all(cin$confidence == "not rated"), all(c("reporting_bias", "indirectness", "domains_assessed") %in% names(cin)))
    ''', tmp_path)
    assert res.returncode == 0, (res.stdout[-800:], res.stderr[-2500:])
    assert "markers are coloured by statistical significance, not by certainty" in res.stderr
    report = (tmp_path / "out" / "report.md").read_text(encoding="utf-8")
    assert "| not rated |" in report and "| High |" not in report and "| Moderate |" not in report
    assert "no overall confidence rating is given" in report
    assert "reporting bias, indirectness, incoherence were not assessed" in report


# --------------------------------------------------------------------------------------
# nmakit: the reference treatment is not guessed from a substring of a drug name
# --------------------------------------------------------------------------------------


@needs_nmakit
def test_nmakit_does_not_take_a_drug_for_the_control_because_of_a_substring(tmp_path):
    """"soc" was found in "Isocarboxazid", "control" in "Controlled-release oxycodone" and
    "standard" in "Pembrolizumab + standard chemo": each became the reference, with no message."""
    res = _r(f'''
      suppressMessages(source("{NMAKIT}"))
      net3 <- function(t) data.frame(studlab = paste0("S", 1:4), treat1 = c(t, t[2]), treat2 = c(t[-1], t[1], t[3]),
                                     TE = c(-0.2, -0.1, 0.3, -0.15), seTE = 0.2, stringsAsFactors = FALSE)
      ref <- function(t) .guess_reference(net3(t))
      # no control-named treatment: the treatment in the most studies (the second), announced
      stopifnot(ref(c("Isocarboxazid", "Sertraline", "Venlafaxine")) == "Sertraline",
                ref(c("Controlled-release oxycodone", "Morphine", "Tapentadol")) == "Morphine",
                ref(c("Pembrolizumab + standard chemo", "Standard chemo", "Zeta")) == "Standard chemo")
      # a treatment whose whole name is a control name is still found
      stopifnot(ref(c("Aspirin", "Non-placebo", "Placebo")) == "Placebo", ref(c("A", "No contact", "Self-help")) == "No contact",
                ref(c("Drug", "Standard_of-care", "Zeta")) == "Standard_of-care", ref(c("X", "Usual care", "Y")) == "Usual care")
      # two controls: not chosen between
      msg <- tryCatch({{ ref(c("Drug", "Placebo", "Usual care")); "ran" }}, error = function(e) conditionMessage(e))
      stopifnot(grepl("Placebo, Usual care", msg), grepl("set reference", msg))
      # end to end: the fitted reference, and the message that names it
      cfg <- utils::modifyList(nma_defaults(), list(small_values = "desirable", sm = "MD"))
      net <- nma_fit(nma_prepare(net3(c("Isocarboxazid", "Sertraline", "Venlafaxine")), cfg), cfg)
      stopifnot(net$reference.group == "Sertraline")
    ''', tmp_path)
    assert res.returncode == 0, (res.stdout[-800:], res.stderr[-2500:])
    assert "no treatment is named like a control: using 'Sertraline'" in res.stderr
    assert "reference not set: using 'Placebo' (named like a control)" in res.stderr


def test_nmakit_package_copy_is_in_step_with_the_script():
    """packages/metapipe/R/nmakit.R mirrors the script: the functions changed in this round are identical."""
    script = NMAKIT.read_text(encoding="utf-8")
    package = (REPO / "packages" / "metapipe" / "R" / "nmakit.R").read_text(encoding="utf-8")
    for start in (".cinema_table <- function", ".cinema_confidence <- function", ".guess_reference <- function", ".control_names <- "):
        a, b = script.index(start), package.index(start)
        end_a, end_b = script.index("\n}\n", a), package.index("\n}\n", b)
        assert script[a:end_a] == package[b:end_b], start
