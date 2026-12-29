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
import importlib.util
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
    than netmeta's at the same tau^2 (B vs C 0.311 for 0.340)."""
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
    res = _r(code, tmp_path, env={"NMA_SKIP_FIG": "yes", "NMA_SMALL_VALUES": "undesirable", "NMA_METRIC": "OR", "NMA_REF_TREAT": "A"})
    assert res.returncode == 0, (res.stdout[-800:], res.stderr[-2500:])
    assert "3-arm trial entered as 2 contrasts vs A (exact shared-arm covariance)" in res.stdout


# --------------------------------------------------------------------------------------
# nmakit quality checks
# --------------------------------------------------------------------------------------

needs_nmakit = pytest.mark.skipif(not _has_r_pkgs("meta", "netmeta", "ggplot2"), reason="R with meta/netmeta/ggplot2 needed")

QUALITY = f'''
suppressMessages(source("{NMAKIT}"))
data(Senn2013, package = "netmeta")
senn <- Senn2013[, c("studlab", "treat1", "treat2", "TE", "seTE")]
# a triangle of six two-arm trials (mean differences)
tri <- data.frame(studlab = paste0("T", 1:6), treat1 = c("B", "B", "C", "C", "C", "C"), treat2 = c("A", "A", "A", "A", "B", "B"),
                  TE = c(-0.2, -0.3, -0.4, -0.5, -0.1, -0.3), seTE = c(0.2, 0.25, 0.2, 0.3, 0.25, 0.2), stringsAsFactors = FALSE)
cfg <- utils::modifyList(nma_defaults(), list(small_values = "desirable", sm = "MD", loo = FALSE, nsim = 5000))
quality <- function(d) {{
  prep <- nma_prepare(d, cfg); net <- nma_fit(prep, cfg); rk <- nma_rank(net, cfg)
  nma_quality(net, rk, prep, cfg)
}}
'''


@needs_nmakit
def test_nmakit_reads_rob2_labels_and_refuses_unknown_ones(tmp_path):
    """With every trial rated "High risk", within-study bias was "no concerns" for every
    comparison (45 of 45 on Senn2013): only the bare word "high" was understood, and an unread label scored nothing."""
    res = _r(QUALITY + '''
      prep <- nma_prepare(tri, cfg); net <- nma_fit(prep, cfg); rk <- nma_rank(net, cfg)
      wsb <- function(label) {   # the rating as nma_prepare stores it: one value per study
        prep$rob <- nma_prepare(transform(tri, rob = label), cfg)$rob
        unique(.cinema_table(net, rk, prep, NULL, cfg)$within_study_bias)
      }
      stopifnot(identical(wsb("High risk"), "major concerns"), identical(wsb("high"), "major concerns"),
                identical(wsb("Some concerns"), "some concerns"), identical(wsb("Low risk of bias"), "no concerns"))
      # a trial without a rating: the comparisons it contributes to are not assessed
      stopifnot(identical(wsb(c(NA, rep("Low risk", 5))), "not assessed"))
      msg <- tryCatch({ wsb(c("probably fine", rep("Low risk", 5))); "ran" }, error = function(e) conditionMessage(e))
      stopifnot(grepl("probably fine", msg), grepl("not understood", msg))
    ''', tmp_path)
    assert res.returncode == 0, (res.stdout[-800:], res.stderr[-2500:])


@needs_nmakit
def test_nmakit_checks_that_did_not_run_are_not_reported_as_no_concerns(tmp_path):
    """Eight trials: no funnel-asymmetry test is done below ten, yet the checklist said
    "small_study: no concerns". A star of single trials: no leave-one-out run is possible, yet it
    said "ranking: no concerns" and the draft "remained top-ranked in NaN% of ... analyses"."""
    res = _r(QUALITY + '''
      few <- senn[senn$studlab %in% unique(senn$studlab)[1:8], ]
      q <- quality(few)
      stopifnot(q$flags[["small_study"]] == "na", grepl("fewer than the 10", q$small_study$note))
      star <- data.frame(studlab = paste0("T", 1:4), treat1 = c("B", "C", "D", "E"), treat2 = "A",
                         TE = c(-0.2, -0.3, -0.4, -0.5), seTE = c(0.2, 0.25, 0.2, 0.3), stringsAsFactors = FALSE)
      r <- nma_run(star, small_values = "desirable", sm = "HR", outdir = "star", formats = "png", dpi = 72, verbose = FALSE,
                   qc_loop = FALSE, extras = character(0), figures = "forest", nsim = 2000, cache = FALSE)
      f <- unlist(r$summary$flags)
      stopifnot(f[["ranking"]] == "na", f[["small_study"]] == "na", f[["heterogeneity"]] == "na",
                all(is.na(r$fit$quality$ranking$loo_max_shift)))
      # where the checks can run they still give a verdict
      full <- utils::modifyList(cfg, list(loo = TRUE)); prep <- nma_prepare(senn, full); net <- nma_fit(prep, full)
      qa <- nma_quality(net, nma_rank(net, full), prep, full)
      stopifnot(qa$flags[["small_study"]] %in% c("ok", "some"), qa$flags[["ranking"]] %in% c("ok", "some"), qa$ranking$loo_n > 0)
    ''', tmp_path)
    assert res.returncode == 0, (res.stdout[-800:], res.stderr[-2500:])
    report = (tmp_path / "star" / "report.md").read_text(encoding="utf-8")
    assert "| ranking | not assessable |" in report and "| small_study | not assessable |" in report
    assert "NaN" not in report and "NA%" not in report and "-Inf" not in report
    assert "ranking stability could not be examined" in report and "Heterogeneity could not be estimated" in report


def test_nmakit_package_copy_has_the_same_quality_code():
    """packages/metapipe/R/nmakit.R mirrors the script: the functions changed in this round are identical."""
    script = NMAKIT.read_text(encoding="utf-8")
    package = (REPO / "packages" / "metapipe" / "R" / "nmakit.R").read_text(encoding="utf-8")
    for start in (".rob_score <- function", ".check_rob_labels <- function", "nma_quality <- function", ".cinema_table <- function"):
        a, b = script.index(start), package.index(start)
        end_a, end_b = script.index("\n}\n", a), package.index("\n}\n", b)
        assert script[a:end_a] == package[b:end_b], start


# --------------------------------------------------------------------------------------
# nma_03 / nma_07 / nma_10 on the smoking-cessation network
# --------------------------------------------------------------------------------------

# nma_01 / nma_02 / nma_04 replaced by the data and the frequentist fit only: these tests are
# about what the later scripts do with a fit, and need neither renv nor an MCMC run.
CHAIN_SETUP = '''
NMA_SM <- "OR"; NMA_REF_TREAT <- "A"; NMA_SMALL_VALUES <- Sys.getenv("SV", "undesirable")
FIG_WIDTH <- 8; FIG_HEIGHT <- 6; FIG_DPI <- 40; FIG_DIR <- "figures"; TBL_DIR <- "tables"
dir.create(FIG_DIR, showWarnings = FALSE); dir.create(TBL_DIR, showWarnings = FALSE)
suppressMessages({ library(netmeta); library(meta); library(ggplot2); library(readr); library(dplyr); library(tidyr) })
'''
CHAIN_DATA = 'source("nma_01_setup.R")\n' + SMOKING + '''
nma_data <- data.frame(studlab = full$study, full[c("treat1", "treat2", "TE", "seTE")], stringsAsFactors = FALSE)
'''
CHAIN_MODEL = '''
source("nma_02_data_prep.R")
net_re <- netmeta(TE, seTE, treat1, treat2, studlab, data = nma_data, sm = NMA_SM, random = TRUE, common = TRUE,
                  method.tau = "REML", reference.group = NMA_REF_TREAT)
'''


def _chain(tmp_path: Path) -> None:
    for f in R_DIR.glob("nma_*.R"):
        shutil.copy(f, tmp_path / f.name)
    (tmp_path / "nma_01_setup.R").write_text(CHAIN_SETUP, encoding="utf-8")
    (tmp_path / "nma_02_data_prep.R").write_text(CHAIN_DATA, encoding="utf-8")
    (tmp_path / "nma_04_models.R").write_text(CHAIN_MODEL, encoding="utf-8")


needs_tables = pytest.mark.skipif(not _has_r_pkgs("netmeta", "meta", "gt", "flextable", "readr", "dplyr", "tidyr", "ggplot2"),
                                  reason="R with netmeta/gt/flextable needed")


@needs_tables
def test_nma10_summary_ranks_the_reference_with_the_other_treatments(tmp_path):
    """Lower is better and the reference (A) has the highest P-score, 0.96: the summary table
    left A out and printed "Rank 1" beside B (P-score 0.61)."""
    _chain(tmp_path)
    res = _r('''
      gtsave <- function(...) invisible(NULL); save_as_image <- function(...) invisible(NULL)   # no browser needed here
      source("nma_10_tables.R")
      ps <- netrank(net_re, small.values = "desirable")$Pscore.random
      stopifnot(nrow(summary_data) == 4, setequal(summary_data$Treatment, net_re$trts),
                summary_data$Treatment[summary_data$Rank == 1] == names(which.max(ps)),
                summary_data$Treatment[summary_data$Rank == 1] == "A",
                summary_data$Estimate[summary_data$Treatment == "A"] == "Reference",
                all(abs(summary_data$P_score - round(ps[summary_data$Treatment], 3)) < 1e-9),
                identical(summary_data$Rank, as.numeric(1:4)))
    ''', tmp_path, env={"SV": "desirable"})
    assert res.returncode == 0, (res.stdout[-800:], res.stderr[-2500:])
    rows = _rows(tmp_path / "tables" / "nma_summary.csv")
    assert [r["Treatment"] for r in rows] == ["A", "B", "C", "D"] and rows[0]["Rank"] == "1"


@needs_tables
def test_nma10_writes_the_csv_tables_when_the_png_export_fails(tmp_path):
    """gtsave() needs webshot2 and a browser. Without them nma_10 stopped before writing
    nma_summary.csv (its last line), and nma_07 ended with an error after its rankings."""
    _chain(tmp_path)
    res = _r('''
      gtsave <- function(...) stop("The package \\"webshot2\\" is required to save gt tables as images.")
      source("nma_10_tables.R")
      stopifnot(file.exists("tables/nma_summary.csv"), any(grepl("nma_summary.png", images_not_written)))
    ''', tmp_path)
    assert res.returncode == 0, (res.stdout[-800:], res.stderr[-2500:])
    assert "NOT WRITTEN: tables/nma_summary.png" in res.stderr
    assert "Table images NOT written: tables/nma_summary.png" in res.stdout
    assert len(_rows(tmp_path / "tables" / "nma_summary.csv")) == 4
    text = (R_DIR / "nma_07_ranking.R").read_text(encoding="utf-8")
    call = text.index("gtsave(rank_gt")
    assert "tryCatch({" in text[call - 60:call] and "NOT WRITTEN" in text[call:call + 400]


@pytest.mark.skipif(not _has_r_pkgs("netmeta", "meta", "readr", "dplyr", "tidyr", "ggplot2"), reason="R with netmeta/dplyr needed")
def test_nma03_counts_studies_not_contrast_rows(tmp_path):
    """Two three-arm trials: the node summary gave A 20 studies and C 21 (netmeta: 19 and 19),
    and a comparison written in both orders was listed as two edges."""
    _chain(tmp_path)
    data = (tmp_path / "nma_02_data_prep.R").read_text(encoding="utf-8")
    # write every second two-arm contrast the other way round: same data, same network
    data += '''
flip <- seq_len(nrow(nma_data)) %% 2 == 0 & !nma_data$studlab %in% c("S1", "S2")
nma_data[flip, c("treat1", "treat2")] <- nma_data[flip, c("treat2", "treat1")]; nma_data$TE[flip] <- -nma_data$TE[flip]
'''
    (tmp_path / "nma_02_data_prep.R").write_text(data, encoding="utf-8")
    res = _r('''
      source("nma_03_network_graph.R")
      net <- netmeta(TE, seTE, treat1, treat2, studlab, data = nma_data, sm = "OR")
      nodes <- setNames(node_counts$n_studies, node_counts$treatment)
      stopifnot(identical(as.numeric(nodes[net$trts]), as.numeric(net$k.trts[net$trts])), nodes[["A"]] == 19, nodes[["C"]] == 19)
      A <- net$A.matrix
      stopifnot(nrow(edge_counts) == sum(A[upper.tri(A)] > 0),
                all(mapply(function(a, b, n) A[a, b] == n, edge_counts$treat1, edge_counts$treat2, edge_counts$n_studies)))
    ''', tmp_path)
    assert res.returncode == 0, (res.stdout[-800:], res.stderr[-2500:])


# --------------------------------------------------------------------------------------
# evidence_profile.py
# --------------------------------------------------------------------------------------


def _evidence_profile():
    spec = importlib.util.spec_from_file_location("evidence_profile_r3", NMA / "scripts" / "evidence_profile.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_evidence_profile_does_not_call_an_unknown_share_100_percent_direct(tmp_path):
    """Without netsplit.csv every treatment with a direct trial was written as 100% direct, 0%
    indirect. For smoking cessation D vs A the share is 26% direct (netmeta), and the "mostly
    indirect" flag was never raised."""
    ep = _evidence_profile()
    vs_ref = tmp_path / "effects_vs_reference.csv"
    vs_ref.write_text(
        "treatment,TE,lower,upper,k_direct,is_ref\n"
        "D,0.8687,0.1395,1.5980,2,FALSE\nC,0.7090,0.3263,1.0917,15,FALSE\nE,0.5,0.1,0.9,0,FALSE\nA,0,0,0,NA,TRUE\n",
        encoding="utf-8",
    )
    out = tmp_path / "no_split"
    assert ep.main(["--vs-ref", str(vs_ref), "--reference", "A", "--sm", "OR", "--out", str(out)]) == 0
    rows = {r["treatment"]: r for r in _rows(out / "evidence_profile.csv")}
    assert rows["D"]["percent_direct"] == "" and rows["D"]["percent_indirect"] == ""
    assert "share of direct evidence unknown" in rows["D"]["flags"] and "share of direct evidence unknown" in rows["C"]["flags"]
    assert rows["E"]["percent_direct"] == "0" and "no direct trial" in rows["E"]["flags"]   # known without the table
    # with the table: the split comparison gets its share, an unsplit one with direct trials is all direct
    split = tmp_path / "netsplit.csv"
    split.write_text('comparison,k,prop_direct\n"D:A",2,0.255993\n', encoding="utf-8")
    out2 = tmp_path / "split"
    assert ep.main(["--vs-ref", str(vs_ref), "--netsplit", str(split), "--reference", "A", "--sm", "OR", "--out", str(out2)]) == 0
    rows = {r["treatment"]: r for r in _rows(out2 / "evidence_profile.csv")}
    assert rows["D"]["percent_direct"] == "26" and "mostly indirect (74%)" in rows["D"]["flags"]
    assert rows["C"]["percent_direct"] == "100" and rows["C"]["flags"] == ""
    # a netsplit file that was asked for and is not there is an input error
    assert ep.main(["--vs-ref", str(vs_ref), "--netsplit", str(tmp_path / "nope.csv"), "--reference", "A", "--out", str(out2)]) == 2


# --------------------------------------------------------------------------------------
# nma_17: the direct-only check covers only treatments compared with the reference
# --------------------------------------------------------------------------------------


@pytest.mark.skipif(not _has_r_pkgs("netmeta", "meta", "readr", "dplyr", "tidyr", "ggplot2"), reason="R with netmeta/dplyr needed")
def test_nma17_does_not_report_agreement_for_a_treatment_without_direct_evidence(tmp_path):
    """Line network A-B-C with reference A: no trial compares C with A, yet the results snippet
    said "Direct-only estimates agreed with the contrast-based model for all treatments"."""
    lines = ["study,treatment,event,n"]
    for i, (a, b) in enumerate([(20, 30), (25, 33), (18, 29), (30, 41)], 1):
        lines += [f"AB{i},A,{a},100", f"AB{i},B,{b},100"]
    for i, (b, c) in enumerate([(30, 45), (35, 50), (28, 39), (40, 55)], 1):
        lines += [f"BC{i},B,{b},100", f"BC{i},C,{c},100"]
    (tmp_path / "line.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    script = R_DIR / "nma_17_exchangeability.R"
    env = {**os.environ, "NMA_EXCH_ARMBASED": "0", "NMA_REF_TREAT": "A"}
    res = subprocess.run([RSCRIPT, str(script), "line.csv"], cwd=tmp_path, capture_output=True, text=True, timeout=300, env=env)
    assert res.returncode == 0, res.stderr[-2500:]
    snippet = (tmp_path / "manuscript_snippets" / "exchangeability_results.md").read_text(encoding="utf-8")
    assert "for all treatments" not in snippet
    assert "agreed with the contrast-based model for B; C had no direct comparison with A" in snippet
    report = (tmp_path / "exchangeability_report.md").read_text(encoding="utf-8")
    assert "| Direct-only vs network disagree | none (compared: B; no direct comparison with A: C) |" in report
    # with B as reference both other treatments have direct trials: the sentence may say "all"
    res = subprocess.run([RSCRIPT, str(script), "line.csv"], cwd=tmp_path, capture_output=True, text=True, timeout=300,
                         env={**env, "NMA_REF_TREAT": "B"})
    assert res.returncode == 0, res.stderr[-2500:]
    snippet = (tmp_path / "manuscript_snippets" / "exchangeability_results.md").read_text(encoding="utf-8")
    assert "Direct-only estimates agreed with the contrast-based model for all treatments" in snippet


# --------------------------------------------------------------------------------------
# nma_14: the direction of benefit and the effect measure are never assumed
# --------------------------------------------------------------------------------------

NMA14_SETUP = '''
stop("nma_14 must read the settings, not run nma_01_setup.R (renv, package installs)")
NMA_SM           <- "OR"
NMA_REF_TREAT    <- NULL
NMA_SMALL_VALUES <- "undesirable"   # abstinence: higher is better
'''


@pytest.mark.skipif(not _has_r_pkgs("meta", "netmeta", "ggplot2", "ragg", "systemfonts", "jsonlite"), reason="R with nmakit's packages needed")
def test_nma14_takes_measure_and_direction_from_nma01_and_never_assumes_them(tmp_path):
    """Run as documented (copied into 06_analysis, Rscript), nma_14 did not see nma_01's settings:
    smoking cessation (OR, higher is better) was analysed as "HR, lower is better" and the worst
    treatment, no contact, was ranked first (P-score 0.96), with status ok."""
    work = tmp_path / "06_analysis"
    work.mkdir()
    script = (R_DIR / "nma_14_publication_figures.R").read_text(encoding="utf-8")
    # test speed only: one small raster format
    script = script.replace('formats      = c("pdf", "png", "tiff")', 'formats      = "png"').replace("dpi          = 600", "dpi          = 72")
    assert 'formats      = "png"' in script
    (work / "nma_14_publication_figures.R").write_text(script, encoding="utf-8")
    res = _r(SMOKING + 'write.csv(data.frame(studlab = full$study, full[c("treat1", "treat2", "TE", "seTE")]), "nma_prepared_data.csv", row.names = FALSE)', work)
    assert res.returncode == 0, res.stderr[-1500:]
    env = {k: v for k, v in os.environ.items() if not k.startswith("NMA_")}
    env["NMAKIT_DIR"] = str(NMAKIT.parent)

    def run(extra=None):
        return subprocess.run([RSCRIPT, "nma_14_publication_figures.R"], cwd=work, capture_output=True, text=True,
                              timeout=300, env={**env, **(extra or {})})

    # nothing says which direction is better: stop, do not rank
    res = run()
    assert res.returncode != 0 and "NMA_SM is not set" in res.stderr
    res = run({"NMA_SM": "OR"})
    assert res.returncode != 0 and "NMA_SMALL_VALUES is not set" in res.stderr and "never assumed" in res.stderr
    assert not (work / "nmakit" / "tables" / "ranking.csv").exists()
    res = run({"NMA_SM": "OR", "NMA_SMALL_VALUES": "higher"})
    assert res.returncode != 0 and "must be 'desirable' or 'undesirable'" in res.stderr

    # nma_01_setup.R in the folder is read (not run)
    (work / "nma_01_setup.R").write_text(NMA14_SETUP, encoding="utf-8")
    res = run()
    assert res.returncode == 0, (res.stdout[-800:], res.stderr[-2500:])
    assert "NMA_SMALL_VALUES = undesirable (from nma_01_setup.R)" in res.stdout
    ranking = _rows(work / "nmakit" / "tables" / "ranking.csv")
    assert ranking[0]["treatment"] == "D" and ranking[-1]["treatment"] == "A"   # netmeta: D best, no contact worst
    summary = (work / "nmakit" / "summary.json").read_text(encoding="utf-8")
    assert '"small_values": "undesirable"' in summary and '"sm": "OR"' in summary
