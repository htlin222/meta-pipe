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


# --------------------------------------------------------------------------------------
# nma_18: direction of benefit and scale are never assumed; no contrast is dropped silently
# --------------------------------------------------------------------------------------

NMA18 = R_DIR / "nma_18_decision_threshold.R"
# smoking cessation (odds ratio of abstinence: higher is better), all contrasts
SMOKING_CSV = '''
suppressMessages(library(netmeta))
data(smokingcessation, package = "netmeta")
p <- pairwise(list(treat1, treat2, treat3), event = list(event1, event2, event3), n = list(n1, n2, n3),
              data = smokingcessation, sm = "OR")
full <- data.frame(study = paste0("S", p$studlab), treat1 = as.character(p$treat1), treat2 = as.character(p$treat2),
                   TE = p$TE, seTE = p$seTE, stringsAsFactors = FALSE)
write.csv(full, "full.csv", row.names = FALSE)
gap <- full; gap$seTE[c(3, 7)] <- NA; write.csv(gap, "gap.csv", row.names = FALSE)
'''
needs_thresh = pytest.mark.skipif(not _has_r_pkgs("netmeta", "nmathresh", "dplyr", "readr"), reason="R with netmeta/nmathresh needed")


def _nma18(tmp_path: Path, csv_name: str, tag: str, **env: str) -> subprocess.CompletedProcess:
    clean = {k: v for k, v in os.environ.items() if not k.startswith("NMA_")}
    return subprocess.run([RSCRIPT, str(NMA18), csv_name, "none", tag], cwd=tmp_path, capture_output=True, text=True,
                          timeout=300, env={**clean, "NMA_SKIP_FIG": "yes", **env})


@needs_thresh
def test_nma18_stops_without_a_direction_or_a_scale_and_on_values_it_does_not_know(tmp_path):
    """Run as documented with no environment variable, smoking cessation was analysed as a hazard
    ratio with lower values better: "Optimal #1 treatment: A" (no contact, netmeta's last).
    NMA_SMALL_VALUES=higher meant "undesirable" and NMA_METRIC=OR meant "difference"."""
    assert _r(SMOKING_CSV, tmp_path).returncode == 0
    for env, needle in (
        ({}, "NMA_SMALL_VALUES must be set"),
        ({"NMA_SMALL_VALUES": "good", "NMA_METRIC": "ratio"}, "got 'good'"),
        ({"NMA_SMALL_VALUES": "undesirable"}, "NMA_METRIC must be set"),
        ({"NMA_SMALL_VALUES": "undesirable", "NMA_METRIC": "log"}, "got 'LOG'"),
    ):
        res = _nma18(tmp_path, "full.csv", "x", **env)
        assert res.returncode != 0 and needle in res.stderr, (env, res.stderr[-600:])
        assert not (tmp_path / "tables" / "nma_mid_pri_x.csv").exists()
    # a measure name is understood as its scale: OR is a ratio, and the estimates are odds ratios
    res = _nma18(tmp_path, "full.csv", "ok", NMA_SMALL_VALUES="undesirable", NMA_METRIC="OR", NMA_REF_TREAT="A")
    assert res.returncode == 0, res.stderr[-1500:]
    assert "higher values are better" in res.stdout and "TE is a log ratio" in res.stdout
    rows = {r["treatment"]: r for r in _rows(tmp_path / "tables" / "nma_mid_pri_ok.csv")}
    assert all(float(r["est"]) > 1 for r in rows.values())            # B, C, D all better than no contact
    assert 1.9 < float(rows["C"]["est"]) < 2.2                         # netmeta: OR 2.04
    assert "Optimal #1 treatment: A" not in res.stdout
    # the MID nobody chose is marked as a placeholder, in the table and on the console
    assert {r["mid_source"] for r in rows.values()} == {"placeholder"} and "NMA_MID is not set" in res.stderr
    res = _nma18(tmp_path, "full.csv", "mid", NMA_SMALL_VALUES="undesirable", NMA_METRIC="ratio", NMA_REF_TREAT="A", NMA_MID="1.25")
    assert res.returncode == 0 and "NMA_MID is not set" not in res.stderr
    assert {r["mid_source"] for r in _rows(tmp_path / "tables" / "nma_mid_pri_mid.csv")} == {"NMA_MID"}


@needs_thresh
def test_nma18_does_not_drop_a_contrast_with_a_missing_standard_error(tmp_path):
    """Two rows without seTE were filtered out and the analysis ran on 24 of 26 data points."""
    assert _r(SMOKING_CSV, tmp_path).returncode == 0
    res = _nma18(tmp_path, "gap.csv", "gap", NMA_SMALL_VALUES="undesirable", NMA_METRIC="ratio", NMA_REF_TREAT="A")
    assert res.returncode != 0 and "2 contrast row(s)" in res.stderr and "S1 (" in res.stderr, res.stderr[-800:]
    assert not (tmp_path / "tables" / "nma_threshold_gap.csv").exists()


@needs_thresh
def test_nma18_frequentist_thresholds_start_from_the_estimate_not_from_simulated_draws(tmp_path):
    """Without a Bayesian fit the point estimates given to nma_thresh() were the means of 20,000
    simulated draws, not the REML estimates the draws were simulated around."""
    res = _r(SMOKING_CSV + f'''
      commandArgs <- function(trailingOnly = TRUE) c("full.csv", "none", "t")
      source("{NMA18}")
      stopifnot(identical(unname(d_hat), unname(as.numeric(nm$TE.random[trts_nonref, REF]))),
                max(abs(d_hat - as.numeric(H_mat %*% ext$TE))) < 1e-5)
    ''', tmp_path, env={"NMA_SKIP_FIG": "yes", "NMA_SMALL_VALUES": "undesirable", "NMA_METRIC": "ratio", "NMA_REF_TREAT": "A", "NMA_MID": "1.25"})
    assert res.returncode == 0, (res.stdout[-800:], res.stderr[-2500:])


# --------------------------------------------------------------------------------------
# nma_09: the leave-one-out table has a row for every study, fitted or not
# --------------------------------------------------------------------------------------

# nma_01 / nma_02 / nma_04 replaced by settings, data and the frequentist fit only (no renv, no MCMC).
# A triangle of six trials (A, B, C) plus: X1, the only trial that links E (and through it F) to
# the network; X2, X3 (F vs E); X4, the only trial of G. (A netmeta fit takes about 2 s, so the
# network is kept small.)
CHAIN_SETUP = '''
NMA_SM <- "MD"; NMA_REF_TREAT <- "A"; NMA_SMALL_VALUES <- "desirable"
FIG_WIDTH <- 8; FIG_HEIGHT <- 6; FIG_DPI <- 40; FIG_DIR <- "figures"; TBL_DIR <- "tables"
dir.create(FIG_DIR, showWarnings = FALSE); dir.create(TBL_DIR, showWarnings = FALSE)
suppressMessages({ library(netmeta); library(meta); library(ggplot2); library(readr); library(dplyr); library(tidyr) })
'''
CHAIN_DATA = '''source("nma_01_setup.R")
nma_data <- data.frame(
  studlab = c(paste0("T", 1:6), "X1", "X2", "X3", "X4"), treat1 = c("B", "B", "C", "C", "C", "C", "E", "F", "F", "G"),
  treat2 = c("A", "A", "A", "A", "B", "B", "C", "E", "E", "A"), TE = c(-0.2, -0.3, -0.4, -0.5, -0.1, -0.3, 0.3, 0.2, 0.1, 0.4),
  seTE = c(0.2, 0.25, 0.2, 0.3, 0.25, 0.2, 0.3, 0.3, 0.3, 0.3), stringsAsFactors = FALSE)
'''
CHAIN_MODEL = '''
source("nma_02_data_prep.R")
net_re <- netmeta(TE, seTE, treat1, treat2, studlab, data = nma_data, sm = NMA_SM, random = TRUE, common = TRUE,
                  method.tau = "REML", reference.group = NMA_REF_TREAT)
bayes_re <- net_re     # Section A only prints it
'''


def _chain(tmp_path: Path, data: str = CHAIN_DATA) -> None:
    for f in R_DIR.glob("nma_*.R"):
        shutil.copy(f, tmp_path / f.name)
    (tmp_path / "nma_01_setup.R").write_text(CHAIN_SETUP, encoding="utf-8")
    (tmp_path / "nma_02_data_prep.R").write_text(data, encoding="utf-8")
    (tmp_path / "nma_04_models.R").write_text(CHAIN_MODEL, encoding="utf-8")


needs_chain = pytest.mark.skipif(not _has_r_pkgs("netmeta", "meta", "readr", "dplyr", "tidyr", "ggplot2"), reason="R with netmeta/dplyr needed")


@needs_chain
def test_nma09_leave_one_out_records_every_study_it_could_not_refit(tmp_path):
    """10 studies, 8 rows: the study whose removal disconnects the network was a console line, the
    one whose refit failed (the error was turned into NULL) left nothing, and the removal that
    takes treatment G out of the network was reported like any other."""
    _chain(tmp_path)
    res = _r('''
      # the refit without study T5 fails
      netmeta <- function(...) {
        mc <- match.call(); d <- eval(mc$data, parent.frame())
        if (!is.null(d) && !"T5" %in% d$studlab) stop("simulated failure of the refit")
        mc[[1]] <- quote(netmeta::netmeta); eval(mc, parent.frame())
      }
      source("nma_09_sensitivity.R")
      stopifnot(nrow(loo_df) == length(unique(nma_data$studlab)), nrow(loo_df) == 10)
    ''', tmp_path)
    assert res.returncode == 0, (res.stdout[-800:], res.stderr[-2500:])
    rows = {r["Excluded"]: r for r in _rows(tmp_path / "tables" / "nma_leave_one_out.csv")}
    assert len(rows) == 10
    assert rows["X1"]["status"] == "not fitted: removal disconnects the network" and rows["X1"]["tau2"] in ("", "NA")
    assert rows["T5"]["status"] == "not fitted: simulated failure of the refit" and rows["T5"]["tau2"] in ("", "NA")
    assert rows["X4"]["status"] == "fitted without the lost treatment(s)" and rows["X4"]["treatments_lost"] == "G"
    assert rows["T3"]["status"] == "fitted" and float(rows["T3"]["tau2"]) >= 0 and rows["T3"]["treatments_lost"] in ("", "NA")
    assert "Leave-one-out: 8 of 10 studies could be removed and the network refitted" in res.stdout
    report = (tmp_path / "nma_sensitivity_report.txt").read_text(encoding="utf-8")
    assert "8 of 10 studies" in report and "simulated failure of the refit" in report
