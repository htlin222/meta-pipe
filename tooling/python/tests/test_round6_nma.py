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


# --------------------------------------------------------------------------------------
# nma_12: a meta-regression is "fitted" only when R-hat AND the effective sample size pass
# --------------------------------------------------------------------------------------

@pytest.mark.skipif(not _has_r_pkgs("gemtc", "rjags", "coda", "ggplot2", "yaml"), reason="R with gemtc/rjags (JAGS) needed")
def test_nma12_low_effective_sample_size_is_not_fitted_and_the_run_fails(tmp_path):
    """MR_ITER=400: after the one longer rerun R-hat was 1.04 and the effective sample size 193.
    The row said "fitted" with a slope and its interval, and the script exited 0."""
    import math

    def events(logit: float, n: int = 2000) -> int:
        return round(n / (1 + math.exp(-logit)))
    lines = ["study,treatment,event,n,x"]
    for i in range(12):
        x, drug, base = i * 5, ["Drug A", "Drug-B"][i % 2], -1 + 0.05 * (i % 3)
        for t, eff in (("Std care", 0.0), (drug, [0.2, -0.3][i % 2] + 0.05 * x)):
            lines.append(f"Trial {i},{t},{events(base + eff)},2000,{x}")
    (tmp_path / "d.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    r = subprocess.run([RSCRIPT, str(R_DIR / "nma_12_meta_regression.R"), "d.csv", "t"], cwd=tmp_path, capture_output=True, text=True,
                       timeout=300, env=_env({"NMA_REF_TREAT": "Std care", "MR_ITER": "400", "MR_COVARIATES": "x:continuous:10"}))
    row = _rows(tmp_path / "tables" / "meta_regression_t.csv")[0]
    assert row["status"] == "failed" and "effective sample size" in row["reason"], row
    assert row["estimate"] == "" and float(row["ess_min"]) < 400 and float(row["rhat_max"]) < 1.05   # R-hat alone passed
    assert r.returncode == 1 and "ACTION NEEDED" in r.stderr, r.stderr[-1500:]
    assert "planned but not possible" in (tmp_path / "manuscript_snippets" / "meta_regression_t_results.md").read_text(encoding="utf-8")

    # a two-level covariate with a real effect (+0.4 log OR at "yes" sites) is fitted and the run passes
    noise = [0.19, -0.11, 0.05, -0.2, 0.12, 0.02, -0.07, 0.16, -0.14, 0.08, -0.03, 0.1]
    lines = ["study,treatment,event,n,site"]
    for i in range(12):
        drug, base, site = ["Drug A", "Drug-B"][i % 2], -1 + 0.05 * (i % 3), i % 3 != 0
        for t, eff in (("Std care", 0.0), (drug, [0.2, -0.3][i % 2] + (0.4 if site else 0) + noise[i])):
            lines.append(f"Trial {i},{t},{events(base + eff, 300)},300,{'yes' if site else 'no'}")
    (tmp_path / "d2.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    r = subprocess.run([RSCRIPT, str(R_DIR / "nma_12_meta_regression.R"), "d2.csv", "c"], cwd=tmp_path, capture_output=True, text=True,
                       timeout=300, env=_env({"NMA_REF_TREAT": "Std care", "MR_ITER": "5000", "MR_COVARIATES": "site:categorical"}))
    row = _rows(tmp_path / "tables" / "meta_regression_c.csv")[0]
    assert r.returncode == 0 and row["status"] == "fitted" and row["term"] == "yes vs no", (row, r.stderr[-1500:])
    assert float(row["ess_min"]) >= 400 and float(row["rhat_max"]) < 1.05 and float(row["estimate"]) > 1


# --------------------------------------------------------------------------------------
# nma_15 figures: the trace panels show the R-hat of the diagnostics table
# --------------------------------------------------------------------------------------

def test_trace_panel_rhat_is_the_one_in_the_diagnostics_table():
    """gelman.diag() drops the first half of each chain unless autoburnin = FALSE. On a converged fit
    (4,000 iterations) the panels read 1.02 / 1.01 / 1.01 / 1.03 where bayes_diagnostics_<tag>.csv,
    and the convergence check, had 1.01 / 1.00 / 1.01 / 1.02."""
    for path in (R_DIR / "nma_15_bayes_figures.R", PKG_R / "bayes_figures.R"):
        calls = [line for line in path.read_text(encoding="utf-8").splitlines() if "gelman.diag(" in line and not line.lstrip().startswith("#")]
        assert calls and all("autoburnin = FALSE" in line for line in calls), (path.name, calls)


# --------------------------------------------------------------------------------------
# nma_16: no prediction interval from a fixed-effect fit; the absolute effects say what they are
# --------------------------------------------------------------------------------------

@needs_bayes
def test_nma16_fixed_effect_fit_has_no_prediction_interval_and_absolute_effects_name_their_baseline(tmp_path):
    """Fixed-effect fit: PrI_lo / PrI_hi repeated the credible interval (0.461 to 0.982 twice).
    Absolute effects: an interval with nothing saying that the baseline risk (183/610) was a fixed number."""
    shutil.copy(R_DIR / "nma_15_bayes_armlevel.R", tmp_path)
    shutil.copy(R_DIR / "nma_16_bayes_robustness.R", tmp_path)
    (tmp_path / "arms.csv").write_text(ARMS, encoding="utf-8")
    env = _env({"NMA_REF_TREAT": "Usual care", **LONG})
    r = subprocess.run([RSCRIPT, "nma_15_bayes_armlevel.R", "arms.csv", "fx", "fixed"], cwd=tmp_path, capture_output=True, text=True, timeout=300, env=env)
    assert r.returncode == 0, r.stderr[-2000:]
    r = subprocess.run([RSCRIPT, "nma_16_bayes_robustness.R", "arms.csv", "fx"], cwd=tmp_path, capture_output=True, text=True, timeout=300, env=env)
    assert r.returncode == 0, r.stderr[-2000:]
    pred = _rows(tmp_path / "tables" / "bayes_prediction_fx.csv")
    assert len(pred) == 3 and all(row["PrI_lo"] in ("", "NA") and row["PrI_hi"] in ("", "NA") for row in pred), pred
    assert all(float(row["CrI_lo"]) < float(row["OR"]) < float(row["CrI_hi"]) for row in pred)
    assert "no prediction interval" in r.stderr
    absolute = _rows(tmp_path / "tables" / "bayes_absolute_fx.csv")
    assert {row["baseline_per_1000"] for row in absolute} == {"300"}
    note = absolute[0]["baseline_note"]
    assert "183 events in 610 participants" in note and "taken as fixed" in note and "relative effect only" in note


# --------------------------------------------------------------------------------------
# nma_18: the frequentist fallback reports the model's estimate and intervals, not simulated ones
# --------------------------------------------------------------------------------------

SMOKING_CSV = '''
suppressMessages(library(netmeta))
data(smokingcessation, package = "netmeta")
p <- pairwise(list(treat1, treat2, treat3), event = list(event1, event2, event3), n = list(n1, n2, n3),
              data = smokingcessation, sm = "OR")
write.csv(data.frame(study = paste0("S", p$studlab), treat1 = as.character(p$treat1), treat2 = as.character(p$treat2),
                     TE = p$TE, seTE = p$seTE), "full.csv", row.names = FALSE)
'''


@pytest.mark.skipif(not _has_r_pkgs("netmeta", "nmathresh", "dplyr", "readr"), reason="R with netmeta/nmathresh needed")
def test_nma18_frequentist_table_is_the_reml_estimate_with_its_wald_and_prediction_intervals(tmp_path):
    """Without a Bayesian fit `est`, `cri_*` and `pri_*` were quantiles of 20,000 simulated normal
    draws: D vs A 2.371 (1.164 to 4.914), PrI 0.551 to 10.60, where the model gives 2.370
    (1.158 to 4.853) and 0.503 to 11.16. netmeta was told sm = "HR" for every ratio."""
    script = R_DIR / "nma_18_decision_threshold.R"
    res = _r(SMOKING_CSV + f'''
      commandArgs <- function(trailingOnly = TRUE) c("full.csv", "none", "t")
      source("{script}")
      m <- as.data.frame(mid_pri_df); rownames(m) <- m$treatment; tr <- m$treatment
      same <- function(a, b) max(abs(a - b)) < 1e-9
      stopifnot(nm$sm == "OR",
                same(m$est, exp(nm$TE.random[tr, "A"])), same(m$cri_lo, exp(nm$lower.random[tr, "A"])),
                same(m$cri_hi, exp(nm$upper.random[tr, "A"])), same(m$pri_lo, exp(nm$lower.predict[tr, "A"])),
                same(m$pri_hi, exp(nm$upper.predict[tr, "A"])),
                same(m$p_benefit, 1 - pnorm(0, nm$TE.random[tr, "A"], nm$seTE.random[tr, "A"])),
                all(grepl("confidence interval", m$interval)), all(m$pri_lo < m$cri_lo & m$pri_hi > m$cri_hi))
    ''', tmp_path, env={"NMA_SKIP_FIG": "yes", "NMA_SMALL_VALUES": "undesirable", "NMA_METRIC": "OR", "NMA_REF_TREAT": "A", "NMA_MID": "1.25"})
    assert res.returncode == 0, (res.stdout[-800:], res.stderr[-2500:])
    text = script.read_text(encoding="utf-8")
    assert 'sm = if (IS_RATIO) "HR"' not in text and "95%% CrI" not in text    # the figure names the interval it shows


# --------------------------------------------------------------------------------------
# nma_06 / nma_17: pairwise Hartung-Knapp intervals are never narrower than the conventional ones
# --------------------------------------------------------------------------------------

HK_SETUP = '''
NMA_SM <- "OR"; NMA_REF_TREAT <- "A"; NMA_SMALL_VALUES <- "desirable"
FIG_WIDTH <- 8; FIG_HEIGHT <- 6; FIG_DPI <- 40; FIG_DIR <- "figures"; TBL_DIR <- "tables"
dir.create(FIG_DIR, showWarnings = FALSE); dir.create(TBL_DIR, showWarnings = FALSE)
suppressMessages({ library(netmeta); library(meta) })
'''
# three trials of B vs A that agree closely, and one of C vs A
HK_DATA = '''source("nma_01_setup.R")
nma_data <- data.frame(studlab = c("T1", "T2", "T3", "T4"), treat1 = c("C", "B", "B", "B"), treat2 = "A",
                       TE = c(-0.2, -0.50, -0.51, -0.49), seTE = c(0.3, 0.2, 0.25, 0.22), stringsAsFactors = FALSE)
'''
HK_MODEL = '''
source("nma_02_data_prep.R")
net_re <- netmeta(TE, seTE, treat1, treat2, studlab, data = nma_data, sm = NMA_SM, random = TRUE, common = TRUE,
                  method.tau = "REML", reference.group = NMA_REF_TREAT)
bayes_re <- net_re
'''


@pytest.mark.skipif(not _has_r_pkgs("netmeta", "meta", "readr", "dplyr", "ggplot2"), reason="R with netmeta/meta needed")
def test_direct_evidence_hartung_knapp_intervals_are_not_narrower_than_the_conventional_ones(tmp_path):
    """Three trials that agree closely (log OR -0.50, -0.51, -0.49): the direct-evidence interval
    was 0.593 to 0.621 where the conventional random-effects interval is 0.473 to 0.779."""
    chain = tmp_path / "chain"
    chain.mkdir()
    shutil.copy(R_DIR / "nma_06_forest_plots.R", chain)
    (chain / "nma_01_setup.R").write_text(HK_SETUP, encoding="utf-8")
    (chain / "nma_02_data_prep.R").write_text(HK_DATA, encoding="utf-8")
    (chain / "nma_04_models.R").write_text(HK_MODEL, encoding="utf-8")
    res = _r('''
      source("nma_06_forest_plots.R")
      stopifnot(pw$k == 3)                       # the last pair drawn: B vs A
      conv <- metagen(pw$TE, pw$seTE, sm = "OR", method.tau = "REML", common = FALSE)
      stopifnot(abs(exp(conv$lower.random) - 0.473) < 0.001, pw$method.random.ci == "HK",
                pw$lower.random <= conv$lower.random + 1e-12, pw$upper.random >= conv$upper.random - 1e-12)
    ''', chain)
    assert res.returncode == 0, (res.stdout[-800:], res.stderr[-2500:])

    # nma_17: the "direct evidence only" row of the model comparison
    lines = ["study,treatment,event,n"]
    for i, (a, b) in enumerate([(300, 200), (301, 201), (299, 199)], 1):
        lines += [f"AB{i},A,{a},1000", f"AB{i},B,{b},1000"]
    lines += ["AC1,A,30,100", "AC1,C,25,100", "AC2,A,28,100", "AC2,C,31,100"]
    (tmp_path / "arms.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    res = subprocess.run([RSCRIPT, str(R_DIR / "nma_17_exchangeability.R"), "arms.csv"], cwd=tmp_path, capture_output=True, text=True,
                         timeout=300, env={**os.environ, "NMA_EXCH_ARMBASED": "0", "NMA_REF_TREAT": "A"})
    assert res.returncode == 0, res.stderr[-2500:]
    direct = [r for r in _rows(tmp_path / "tables" / "exchangeability_model_comparison.csv")
              if r["method"].startswith("Direct evidence only") and r["treatment"] == "B"][0]
    conv = _r('''suppressMessages(library(meta)); d <- read.csv("arms.csv"); d <- d[grepl("^AB", d$study), ]
      m <- metabin(d$event[d$treatment == "B"], d$n[d$treatment == "B"], d$event[d$treatment == "A"], d$n[d$treatment == "A"],
                   sm = "OR", method = "Inverse", common = FALSE)
      cat(exp(m$lower.random), exp(m$upper.random))''', tmp_path)
    lo, hi = (float(x) for x in conv.stdout.split())
    assert float(direct["lo"]) <= lo + 1e-6 and float(direct["hi"]) >= hi - 1e-6, (direct, lo, hi)


# --------------------------------------------------------------------------------------
# nmakit: a tables-only run finishes, and its status does not say the figures passed
# --------------------------------------------------------------------------------------

@pytest.mark.skipif(not _has_r_pkgs("meta", "netmeta", "ggplot2", "ragg", "systemfonts", "jsonlite"), reason="R with nmakit's packages needed")
def test_nmakit_run_without_figures_writes_tables_and_report(tmp_path):
    """nma_run(figures = character(0), extras = character(0)) stopped in nma_report with
    "invalid 'times' argument" after the fit, before summary.json was written."""
    res = _r(f'''
      source("{NMAKIT}")
      d <- data.frame(study = c("s1", "s2", "s3", "s4"), treat1 = c("B", "B", "C", "C"), treat2 = c("A", "A", "A", "B"),
                      TE = c(.2, .3, .4, .1), seTE = .2)
      r <- nma_run(d, sm = "OR", small_values = "desirable", reference = "A", figures = character(0), extras = character(0),
                   outdir = "out", verbose = FALSE)
      stopifnot(r$summary$status == "no_figures", file.exists("out/summary.json"), file.exists("out/tables/ranking.csv"),
                any(grepl("No figure was produced", readLines("out/report.md"))))
    ''', tmp_path)
    assert res.returncode == 0, (res.stdout[-800:], res.stderr[-2500:])
    # the package copy has the same code
    for needle in ('"No figure was produced."', 'status = if (!length(figs$figures)) "no_figures"'):
        assert needle in NMAKIT.read_text(encoding="utf-8") and needle in (PKG_R / "nmakit.R").read_text(encoding="utf-8")


# --------------------------------------------------------------------------------------
# evidence_profile.py: an empty restriction cell is "not recorded", not "not restricted"
# --------------------------------------------------------------------------------------

def test_evidence_profile_empty_restriction_value_is_not_unrestricted(tmp_path):
    """Drug B: three trials, one diabetes-only, two with the cell empty or "NA". The profile said
    "diabetes_only: 1/3", as if two trials were known to be unrestricted; with all three empty it
    said nothing at all."""
    spec = importlib.util.spec_from_file_location("evidence_profile_r6", NMA / "scripts" / "evidence_profile.py")
    ep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ep)
    vs_ref = tmp_path / "effects_vs_reference.csv"
    vs_ref.write_text("treatment,TE,lower,upper,k_direct,is_ref\nB,0.5,0.1,0.9,3,FALSE\nC,0.4,0.1,0.7,2,FALSE\nA,0,0,0,NA,TRUE\n", encoding="utf-8")
    data = tmp_path / "arms.csv"
    rows = ["study,treatment,diabetes_only"]
    for study, trt, flag in (("s1", "B", "yes"), ("s2", "B", ""), ("s3", "B", "NA"), ("s4", "C", "no"), ("s5", "C", "0")):
        rows += [f"{study},A,{flag}", f"{study},{trt},{flag}"]
    data.write_text("\n".join(rows) + "\n", encoding="utf-8")
    args = ["--vs-ref", str(vs_ref), "--reference", "A", "--sm", "OR", "--data", str(data), "--restriction", "diabetes_only"]
    assert ep.main([*args, "--out", str(tmp_path / "out")]) == 0
    got = {r["treatment"]: r for r in _rows(tmp_path / "out" / "evidence_profile.csv")}
    assert got["B"]["restricted_populations"] == "diabetes_only: 1/3 (2 not recorded)"
    assert "diabetes_only not recorded for 2 of 3 trials" in got["B"]["flags"] and "1 of 3 trials diabetes_only" in got["B"]["flags"]
    assert got["C"]["restricted_populations"] == "" and "diabetes_only" not in got["C"]["flags"]   # recorded as no: nothing to report
    # a value that is neither yes nor no is an input error, not "not restricted"
    data.write_text("\n".join(rows).replace("s1,B,yes", "s1,B,type 2 only") + "\n", encoding="utf-8")
    assert ep.main([*args, "--out", str(tmp_path / "out2")]) == 2


# --------------------------------------------------------------------------------------
# consolidate_extraction.py: registry arms keep a node, and never replace another outcome
# --------------------------------------------------------------------------------------

CTGOV_HEAD = ("nctid,trial_name,year,phase,country_region,allocation,arm_id,arm_label,arm_n_enrolled,pcr_pct,pcr_denom,pcr_events,"
              "pcr_derivation,pcr_definition,pcr_outcome_title,serious_ae_n,serious_ae_N,cardiac_term,cardiac_n,cardiac_N,"
              "grade3plus_ae_n,grade3plus_ae_N,source,source_tier")


def _consolidate(root: Path, outcome: str, llm_labels: tuple[str, str]) -> subprocess.CompletedProcess:
    ex = root / "projects" / "demo" / "05_extraction"
    (ex / "llm_shards").mkdir(parents=True, exist_ok=True)
    arm = lambda aid, label, pct, ev: (f"NCT00000001,TRIAL-1,2020,PHASE3,EU,RANDOMIZED,{aid},{label},100,{pct},100,{ev},reported_count,"
                                       f"ypT0/is ypN0,Pathological Complete Response,5,100,,,,,,https://example.org,tier1_ctgov_results")
    (ex / "ctgov_arms.csv").write_text("\n".join([CTGOV_HEAD, arm("OG000", "Drug X + chemotherapy", 40, 40), arm("OG001", "Chemotherapy", 20, 20)]) + "\n",
                                       encoding="utf-8")
    shard = ["record_id,trial_name,nctid,arm_label,node,n_randomized,outcome,pcr_events,pcr_pct,source_tier"]
    shard += [f"R1,TRIAL-1,NCT00000001,{llm_labels[0]},N2,100,{outcome},70,70,tier4_abstract",
              f"R1,TRIAL-1,NCT00000001,{llm_labels[1]},N1,100,{outcome},50,50,tier4_abstract",
              f"R2,TRIAL-2,,Drug Y,N3,80,{outcome},30,,tier4_abstract"]
    (ex / "llm_shards" / "shard_0.csv").write_text("\n".join(shard) + "\n", encoding="utf-8")
    return subprocess.run([sys.executable, str(REPO / "tooling" / "python" / "consolidate_extraction.py"), "--project", "demo"],
                          capture_output=True, text=True, timeout=120, env={**os.environ, "MA_PIPE_ROOT": str(root)})


def test_consolidate_extraction_registry_arms_keep_their_node_and_do_not_replace_another_outcome(tmp_path):
    """The registry arms of a trial replaced its extracted arms and were written with node "": the
    trial's arms had no node in extraction.csv, with no message. In a project whose outcome is not
    pCR (objective response, 70 and 50 events) the registry's pCR counts (40 and 20) replaced the
    extracted ones under the same column names."""
    # same outcome, same arm labels (case and punctuation apart): the node is carried over
    res = _consolidate(tmp_path / "a", "pCR", ("drug X + Chemotherapy", "chemotherapy"))
    assert res.returncode == 0, res.stderr[-1500:]
    rows = _rows(tmp_path / "a" / "projects" / "demo" / "05_extraction" / "extraction.csv")
    t1 = {r["arm_label"]: r for r in rows if r["source_tier"] == "tier1_ctgov_results"}
    assert t1["Drug X + chemotherapy"]["node"] == "N2" and t1["Chemotherapy"]["node"] == "N1"
    assert t1["Chemotherapy"]["outcome"] == "Pathological Complete Response" and "ACTION NEEDED" not in res.stderr
    assert [r["outcome"] for r in rows if r["trial_id"] == "R2"] == ["pCR"]

    # labels that do not match: the node stays blank, and both the row and the run say so
    res = _consolidate(tmp_path / "b", "pCR", ("Arm A", "Arm B"))
    assert res.returncode == 0, res.stderr[-1500:]
    rows = _rows(tmp_path / "b" / "projects" / "demo" / "05_extraction" / "extraction.csv")
    t1 = [r for r in rows if r["source_tier"] == "tier1_ctgov_results"]
    assert all(r["node"] == "" and "NODE NOT ASSIGNED" in r["extraction_notes"] for r in t1)
    assert "ACTION NEEDED: 2 arm(s) have no treatment node (trials: NCT00000001)" in res.stderr

    # another outcome: nothing is merged
    res = _consolidate(tmp_path / "c", "Objective response", ("Drug X + chemotherapy", "Chemotherapy"))
    assert res.returncode != 0 and "Objective response" in res.stderr and "Nothing was written" in res.stderr
    assert not (tmp_path / "c" / "projects" / "demo" / "05_extraction" / "extraction.csv").exists()


# --------------------------------------------------------------------------------------
# Issues #76 and #91: the documented contrast path on an inconsistent triangle
# --------------------------------------------------------------------------------------

TRIANGLE_SETUP = '''
jags_ok <- TRUE; multinma_ok <- FALSE
MCMC_N_ADAPT <- 500; MCMC_N_ITER <- 2000; MCMC_THIN <- 1; MCMC_N_CHAINS <- 2
NMA_SM <- "OR"; NMA_REF_TREAT <- NULL; NMA_SMALL_VALUES <- "undesirable"
FIG_WIDTH <- 8; FIG_HEIGHT <- 6; FIG_DPI <- 40; FIG_DIR <- "figures"; TBL_DIR <- "tables"
dir.create(FIG_DIR, showWarnings = FALSE); dir.create(TBL_DIR, showWarnings = FALSE)
suppressMessages({ library(gemtc); library(coda); library(netmeta); library(meta); library(metafor)
                   library(ggplot2); library(readr); library(dplyr); library(tidyr) })
'''


@pytest.mark.skipif(not _has_r_pkgs("gemtc", "rjags", "netmeta", "meta", "metafor", "readr", "dplyr", "tidyr", "ggplot2"),
                    reason="R packages or JAGS not available")
def test_documented_contrast_path_on_an_inconsistent_triangle(tmp_path):
    """#76: nma_02's contrast mapping, as documented, into nma_04's gemtc fit (every comparator arm
    used to be dropped: "Removing 6 one-arm studies"). #91: B-A 0.2, C-B 0.3, C-A -0.4 (SE 0.1,
    two trials each): between-designs Q = 54 on 1 df, and the node-splitting table is exported."""
    work = tmp_path / "06_analysis"
    work.mkdir()
    (tmp_path / "05_extraction").mkdir()
    rows = ["study_id,treatment_1,treatment_2,effect_estimate,standard_error"]
    rows += [f"s{i},{a},{b},{te},0.1" for i, (a, b, te) in enumerate(
        [("B", "A", 0.2), ("B", "A", 0.2), ("C", "B", 0.3), ("C", "B", 0.3), ("C", "A", -0.4), ("C", "A", -0.4)], 1)]
    (tmp_path / "05_extraction" / "extraction.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    for name in ("nma_02_data_prep.R", "nma_04_models.R", "nma_05_inconsistency.R"):
        shutil.copy(R_DIR / name, work)
    (work / "nma_01_setup.R").write_text(TRIANGLE_SETUP, encoding="utf-8")
    # Option A of nma_02, uncommented as the template says
    prep = (work / "nma_02_data_prep.R").read_text(encoding="utf-8")
    start, end = prep.index("# nma_data <- extraction %>%"), prep.index("# Option B")
    option_a = "\n".join(line[2:] if line.startswith("# ") else line for line in prep[start:end].split("\n"))
    (work / "nma_02_data_prep.R").write_text(prep[:start] + option_a + prep[end:], encoding="utf-8")
    res = _r('''
      source("nma_05_inconsistency.R")
      base <- gemtc_data[is.na(gemtc_data$diff), ]
      stopifnot(nrow(gemtc_data) == 12, nrow(base) == 6, length(unique(gemtc_data$study)) == 6,   # a comparator row per trial
                all(is.finite(summary(bayes_re)$summaries$statistics[, "Mean"])),
                abs(qd["Between designs", "Q"] - 54) < 1e-6, qd["Between designs", "df"] == 1, p_between < 1e-4,
                abs(qd["Within designs", "pval"] - 1) < 1e-9,
                nrow(ns_df) == 3, all(ns_df$p.value < 0.10))
    ''', work)
    assert res.returncode == 0, (res.stdout[-800:], res.stderr[-2500:])
    assert "Removing" not in res.stdout + res.stderr
    assert "Significant between-designs inconsistency" in res.stderr
    assert len(_rows(work / "tables" / "nma_node_splitting.csv")) == 3
    # #77: the setup script asks rjags for the JAGS version with the function that exists
    setup = (R_DIR / "nma_01_setup.R").read_text(encoding="utf-8")
    assert "rjags::jags.version()" in setup and ".jags.version()" not in setup.replace("# rjags has no .jags.version()", "")


@pytest.mark.skipif(not _has_r_pkgs("meta", "netmeta", "ggplot2", "ragg", "systemfonts", "jsonlite"), reason="R with nmakit's packages needed")
def test_standalone_nma14_takes_the_binary_measure_from_the_environment(tmp_path):
    """#98: `NMA_SM=OR Rscript --vanilla nma_14_publication_figures.R` on arm-level binary data
    ignored the variable, fell back to HR and stopped in netmeta."""
    work = tmp_path / "06_analysis"
    work.mkdir()
    (tmp_path / "05_extraction").mkdir()
    (tmp_path / "05_extraction" / "extraction.csv").write_text(ARMS.replace(",event,", ",events,"), encoding="utf-8")
    script = (R_DIR / "nma_14_publication_figures.R").read_text(encoding="utf-8")
    script = script.replace('formats      = c("pdf", "png", "tiff")', 'formats      = "png"').replace("dpi          = 600", "dpi          = 72")
    (work / "nma_14_publication_figures.R").write_text(script, encoding="utf-8")       # test speed only: one small raster format
    env = {k: v for k, v in os.environ.items() if not k.startswith("NMA_")}
    res = subprocess.run([RSCRIPT, "--vanilla", "nma_14_publication_figures.R"], cwd=work, capture_output=True, text=True, timeout=300,
                         env={**env, "NMAKIT_DIR": str(NMAKIT.parent), "NMA_SM": "OR", "NMA_SMALL_VALUES": "desirable"})
    assert res.returncode == 0, (res.stdout[-800:], res.stderr[-2500:])
    assert "NMA_SM = OR (from environment variable)" in res.stdout
    summary = (work / "nmakit" / "summary.json").read_text(encoding="utf-8")
    assert '"sm": "OR"' in summary and '"small_values": "desirable"' in summary


@needs_bayes
def test_empirical_prior_fits_are_saved_and_stale_figures_do_not_survive(tmp_path):
    """nma_16 wrote the tables of the Turner-prior models and no fit, so a script that reads bayes_fit_<tag>.rds
    for every model stopped (tdxd key contrasts). nma_15 without its figure script left the figures of an
    earlier run next to the new tables."""
    shutil.copy(R_DIR / "nma_15_bayes_armlevel.R", tmp_path)
    shutil.copy(R_DIR / "nma_16_bayes_robustness.R", tmp_path)
    (tmp_path / "arms.csv").write_text(ARMS, encoding="utf-8")
    (tmp_path / "figures").mkdir()
    (tmp_path / "figures/bayes_forest_main.png").write_text("figure of an earlier run")
    env = _env({"NMA_REF_TREAT": "Usual care", "NMA_TURNER": "yes", **LONG})
    r = subprocess.run([RSCRIPT, "nma_15_bayes_armlevel.R", "arms.csv", "main"], cwd=tmp_path, capture_output=True, text=True, timeout=600, env=env)
    assert r.returncode == 0, r.stderr[-2000:]
    assert not (tmp_path / "figures/bayes_forest_main.png").exists() and "1 figure(s) of an earlier run were removed" in r.stderr
    r = subprocess.run([RSCRIPT, "nma_16_bayes_robustness.R", "arms.csv", "main"], cwd=tmp_path, capture_output=True, text=True, timeout=600, env=env)
    assert r.returncode == 0, r.stderr[-2000:]
    for tag in ("turner15", "turner12"):
        assert (tmp_path / f"tables/bayes_or_vs_ref_{tag}.csv").exists() and (tmp_path / f"bayes_fit_{tag}.rds").exists()
    r = subprocess.run([RSCRIPT, "-e", 'f <- readRDS("bayes_fit_turner15.rds"); stopifnot(inherits(f$res, "mtc.result"), f$meta$prior == "turner15", sum(names(f$meta) == "prior") == 1)'],
                       cwd=tmp_path, capture_output=True, text=True, timeout=120, env=env)
    assert r.returncode == 0, r.stderr[-800:]
