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


# --------------------------------------------------------------------------------------
# Arm-level Bayesian NMA (nma_15) and its robustness script (nma_16)
# --------------------------------------------------------------------------------------

needs_bayes = pytest.mark.skipif(not _has_r_pkgs("gemtc", "rjags", "coda", "dplyr", "readr", "ggplot2"),
                                 reason="R with gemtc/rjags (JAGS) needed")
# Short chains, but long enough to converge: nma_15 and nma_16 stop on a run that has not
TINY = {"NMA_ADAPT": "1000", "NMA_ITER": "20000", "NMA_THIN": "5", "NMA_NODESPLIT_ITER": "20000", "NMA_PARALLEL": "no"}
# A star network whose reference ("Usual care") is not first in the alphabet
STAR = """study,treatment,event,n
s1,Usual care,10,50
s1,Intervention A,18,50
s2,Usual care,12,60
s2,Intervention A,22,60
s3,Usual care,9,45
s3,Zeta B,15,45
s4,Usual care,14,70
s4,Zeta B,20,70
"""
# The same with one closed loop of two-arm trials: three comparisons can be split
LOOP = STAR + "s5,Intervention A,17,55\ns5,Zeta B,16,55\n"


def _run_field(path: Path) -> dict:
    with path.open(newline="", encoding="utf-8") as f:
        return {row["field"]: row["value"] for row in csv.DictReader(f)}


def _nma15(work: Path, data: str, *args: str, env: dict | None = None, profile: str | None = None) -> subprocess.CompletedProcess:
    """Run nma_15 in work/ (figures script left out: the tables are what is tested)."""
    work.mkdir(exist_ok=True)
    shutil.copy(R_DIR / "nma_15_bayes_armlevel.R", work)
    (work / "arms.csv").write_text(data, encoding="utf-8")
    extra = {**TINY, "NMA_REF_TREAT": "Usual care", **(env or {})}
    if profile:   # code run before the script, in the global environment the script runs in
        (work / "profile.R").write_text(profile, encoding="utf-8")
        extra["R_PROFILE_USER"] = str(work / "profile.R")
    return subprocess.run([RSCRIPT, "nma_15_bayes_armlevel.R", "arms.csv", *args], cwd=work, capture_output=True,
                          text=True, timeout=300, env={**os.environ, **extra})


@needs_bayes
def test_nma15_stops_on_unknown_prior_model_or_direction(tmp_path):
    """#88: 'hn50' fitted U(0, 2) and the summary said 'hn50'; 'randm' fitted a random-effects model."""
    for args, env, word in ((("typo", "random", "hn50"), {}, "hn50"),
                            (("typo", "randm", "unif2"), {}, "randm"),
                            (("typo",), {"NMA_SMALL_VALUES": "desireable"}, "desireable")):
        r = _nma15(tmp_path / "bad", STAR, *args, env=env)
        assert r.returncode != 0 and "must be one of" in r.stderr and word in r.stderr, r.stderr[-1500:]
        assert not list((tmp_path / "bad").glob("bayes_*")), "nothing may be written for a run that was not understood"


@needs_bayes
def test_nma15_records_the_prior_that_was_fitted(tmp_path):
    """#88: the recorded distribution is read back from the fitted model."""
    work = tmp_path / "hn"
    r = _nma15(work, STAR, "hn05", "random", "hn05", env={"NMA_SMALL_VALUES": "desirable"})
    assert r.returncode == 0, r.stderr[-2000:]
    meta = _run_field(work / "tables" / "bayes_run_hn05.csv")
    assert meta["model"] == "random" and meta["prior"] == "hn05"
    assert meta["prior_distribution"].startswith("std.dev ~ dhnorm(0, 4)")
    assert meta["reference"] == "Usual care" and meta["small_values"] == "desirable"
    assert meta["nodesplit"] == "not_requested"          # node-splitting belongs to the main run
    summary = (work / "bayes_summary_hn05.txt").read_text()
    assert "Prior distribution: std.dev ~ dhnorm(0, 4)" in summary and "Small values: desirable" in summary
    fitted = _r('f <- readRDS("bayes_fit_hn05.rds"); h <- f$res$model$hy.prior; '
                'cat(h$distr, unlist(h$args), f$meta$prior_distribution, f$meta$reference, sep = "|")', work)
    assert fitted.stdout.startswith("dhnorm|0|4|std.dev ~ dhnorm(0, 4)") and fitted.stdout.endswith("|Usual care"), fitted.stdout + fitted.stderr


@needs_bayes
def test_nma15_node_splitting_not_applicable_done_and_failed_are_told_apart(tmp_path):
    """A failed node-splitting run used to leave the same trace as a star network: no file."""
    star = tmp_path / "star"
    r = _nma15(star, STAR, "main")
    assert r.returncode == 0, r.stderr[-2000:]
    assert _run_field(star / "tables" / "bayes_run_main.csv")["nodesplit"] == "not_applicable"
    assert not (star / "tables" / "bayes_nodesplit_main.txt").exists()

    loop = tmp_path / "loop"
    r = _nma15(loop, LOOP, "main")
    assert r.returncode == 0, r.stderr[-2000:]
    assert _run_field(loop / "tables" / "bayes_run_main.csv")["nodesplit"] == "done"
    assert (loop / "tables" / "bayes_nodesplit_main.txt").stat().st_size > 0

    broken = tmp_path / "broken"
    r = _nma15(broken, LOOP, "main", profile='mtc.nodesplit <- function(...) stop("forced failure for the test")\n')
    assert r.returncode != 0 and "node-splitting failed" in r.stderr, r.stdout[-500:] + r.stderr[-1500:]
    meta = _run_field(broken / "tables" / "bayes_run_main.csv")
    assert meta["nodesplit"] == "failed" and "forced failure" in meta["nodesplit_detail"]
    assert (broken / "tables" / "bayes_or_vs_ref_main.csv").exists() and (broken / "bayes_fit_main.rds").exists()
    assert not (broken / "tables" / "bayes_nodesplit_main.txt").exists()


def _nma16(work: Path, env: dict | None = None, profile: str | None = None) -> subprocess.CompletedProcess:
    shutil.copy(R_DIR / "nma_16_bayes_robustness.R", work)
    base = {k: v for k, v in os.environ.items() if k not in ("NMA_REF_TREAT", "NMA_SMALL_VALUES")}
    extra = {"NMA_TURNER": "no", "NMA_PARALLEL": "no", **(env or {})}
    if profile:
        (work / "profile16.R").write_text(profile, encoding="utf-8")
        extra["R_PROFILE_USER"] = str(work / "profile16.R")
    return subprocess.run([RSCRIPT, "nma_16_bayes_robustness.R", "arms.csv", "main"], cwd=work, capture_output=True,
                          text=True, timeout=300, env={**base, **extra})


def _rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@needs_bayes
def test_nma16_keeps_the_reference_and_direction_of_the_saved_fit(tmp_path):
    """#99: without NMA_REF_TREAT the robustness tables were written against the first treatment in
    the alphabet ('Intervention A'), not the primary reference ('Usual care'), and exit was 0."""
    work = tmp_path / "w"
    r = _nma15(work, STAR, "main", env={"NMA_SMALL_VALUES": "desirable"})
    assert r.returncode == 0, r.stderr[-2000:]

    r = _nma16(work)
    assert r.returncode == 0, r.stdout[-500:] + r.stderr[-2000:]
    pred = _rows(work / "tables" / "bayes_prediction_main.csv")
    assert {row["comparator"] for row in pred} == {"Usual care"}
    assert {row["contrast"] for row in pred} == {"Intervention A", "Zeta B"}
    absolute = {row["treatment"]: row for row in _rows(work / "tables" / "bayes_absolute_main.csv")}
    assert absolute["Usual care"]["diff_per_1000"] == "0"
    run = _run_field(work / "tables" / "bayes_robustness_run_main.csv")
    assert run["reference"] == "Usual care" and run["reference source"] == "saved fit"
    assert run["small_values"] == "desirable" and run["small_values source"] == "saved fit"
    assert run["ume model"] == "ok"
    # lower is better here: the arm with the fewest events ranks first, as in the primary analysis
    ranks = _rows(work / "tables" / "bayes_rank_ci_main.csv")
    assert ranks[0]["treatment"] == "Usual care", ranks

    # a deliberate override is used, announced and recorded next to the primary value
    r = _nma16(work, env={"NMA_REF_TREAT": "Zeta B"})
    assert r.returncode == 0, r.stderr[-2000:]
    assert "overrides the primary analysis" in r.stderr
    run = _run_field(work / "tables" / "bayes_robustness_run_main.csv")
    assert run["reference"] == "Zeta B" and run["reference source"].startswith("OVERRIDE")
    assert run["primary reference"] == "Usual care"
    assert {row["comparator"] for row in _rows(work / "tables" / "bayes_prediction_main.csv")} == {"Zeta B"}

    # a treatment that is not in the network is an error, not a silent fallback
    r = _nma16(work, env={"NMA_REF_TREAT": "Usual Care"})
    assert r.returncode != 0 and "is not one of" in r.stderr, r.stderr[-1500:]

    # a fit saved before the run record existed: the reference comes from its summary, and the
    # direction, which nothing recorded, has to be given
    old = '''f <- readRDS("bayes_fit_main.rds"); f$meta <- NULL; saveRDS(f, "bayes_fit_main.rds")
             s <- readLines("bayes_summary_main.txt"); writeLines(s[!grepl("^Small values:", s)], "bayes_summary_main.txt")'''
    assert _r(old, work).returncode == 0
    r = _nma16(work)
    assert r.returncode != 0 and "NMA_SMALL_VALUES" in r.stderr, r.stderr[-1500:]
    r = _nma16(work, env={"NMA_SMALL_VALUES": "desirable"})
    assert r.returncode == 0, r.stderr[-2000:]
    run = _run_field(work / "tables" / "bayes_robustness_run_main.csv")
    assert run["reference"] == "Usual care" and "not recorded" in run["small_values source"]


@needs_bayes
def test_nma16_records_a_failed_ume_fit(tmp_path):
    """A UME model that did not run left a row of NA and exit 0, with the reason thrown away."""
    work = tmp_path / "w"
    assert _nma15(work, STAR, "main").returncode == 0
    profile = '''mtc.model <- function(..., type = "consistency") {
  if (identical(type, "ume")) stop("forced UME failure for the test")
  gemtc::mtc.model(..., type = type)
}
'''
    r = _nma16(work, profile=profile)
    assert r.returncode != 0 and "did not run" in r.stderr and "forced UME failure" in r.stderr, r.stdout[-500:] + r.stderr[-1500:]
    ume = {row["model"]: row for row in _rows(work / "tables" / "bayes_ume_main.csv")}
    assert ume["consistency"]["status"] == "ok"
    assert ume["UME"]["status"].startswith("FAILED: forced UME failure") and ume["UME"]["DIC"] in ("NA", "")
    assert _run_field(work / "tables" / "bayes_robustness_run_main.csv")["ume model"].startswith("FAILED")
    assert (work / "tables" / "bayes_prediction_main.csv").exists()      # the rest is still written


# --------------------------------------------------------------------------------------
# validate_nma_outputs.py
# --------------------------------------------------------------------------------------

VALIDATOR = NMA / "scripts" / "validate_nma_outputs.py"
ROUTE_CHECKS = ("Network graph", "League table", "SUCRA rankings", "Inconsistency assessment", "Sensitivity analysis")


def _validator():
    spec = importlib.util.spec_from_file_location("validate_nma_outputs_round2", VALIDATOR)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def _documented_project(root: Path, arms: str = STAR, nodesplit: str = "not_applicable") -> Path:
    """The files the arm-level Bayesian and nmakit routes write, in the layout their scripts document."""
    names = sorted({line.split(",")[1] for line in arms.strip().splitlines()[1:]})
    (root / "05_extraction").mkdir(parents=True)
    (root / "05_extraction" / "extraction.csv").write_text(arms, encoding="utf-8")
    tables = root / "06_analysis" / "tables"
    tables.mkdir(parents=True)
    (root / "06_analysis" / "bayes_fit_main.rds").write_bytes(b"")
    header = ",".join([""] + names)
    (tables / "bayes_league_main.csv").write_text(
        "\n".join([header] + [",".join([a] + [a if a == b else "1.00 (0.50 to 2.00)" for b in names]) for a in names]) + "\n",
        encoding="utf-8")
    (tables / "bayes_sucra_main.csv").write_text(
        "treatment,SUCRA,P_best\n" + "".join(f"{a},0.5,0.3\n" for a in names), encoding="utf-8")
    for tag in ("main", "fixed", "hn05"):
        (tables / f"bayes_or_vs_ref_{tag}.csv").write_text(
            "treatment,OR,OR_lo,OR_hi,SUCRA,P_best\n" + "".join(f"{a},1.2,0.8,1.9,0.5,0.3\n" for a in names[1:]), encoding="utf-8")
        (tables / f"bayes_diagnostics_{tag}.csv").write_text("parameter,rhat,ess\nd.x.y,1.001,5000\n", encoding="utf-8")
    (tables / "bayes_run_main.csv").write_text(
        f"field,value\nmodel,random\nprior,unif2\nreference,Usual care\nnodesplit,{nodesplit}\nnodesplit_detail,detail text\n",
        encoding="utf-8")
    kit = root / "06_analysis" / "nmakit"
    (kit / "figures").mkdir(parents=True)
    (kit / "tables").mkdir()
    (kit / "figures" / "fig1_network.png").write_bytes(b"\x89PNG")
    (kit / "tables" / "netsplit.csv").write_text("comparison,k,p\n", encoding="utf-8")       # no row: nothing to split
    (kit / "summary.json").write_text(
        '{"status": "ok", "flags": {}, "issues": [], "figure_qc": [{"figure": "fig1_network", "pass": true}], '
        '"geometry": {"n_treatments": %d}}' % len(names), encoding="utf-8")
    (kit / "tables" / "ranking.csv").write_text(
        "treatment,Pscore,rank_lower,rank_upper\n" + "".join(f"{a} (label),0.5,1,3\n" for a in names), encoding="utf-8")
    (root / "08_reviews").mkdir()
    (root / "08_reviews" / "cinema_assessment.csv").write_text(
        "comparison,intransitivity,incoherence\nA vs B,no concerns,not assessable\n", encoding="utf-8")
    return root


def test_validator_accepts_the_documented_arm_level_and_nmakit_outputs(tmp_path):
    """#78: only 05_extraction/round-01/extraction.csv was read, and the graph, league table, rankings
    and sensitivity runs of the arm-level and nmakit routes were reported missing; a star network
    was required to have a node-splitting result."""
    val = _validator()
    root = _documented_project(tmp_path / "p")
    results = val.generate_validation_report(root)
    assert "error" not in results, results
    assert results["treatments"] == ["Intervention A", "Usual care", "Zeta B"]
    for name in ROUTE_CHECKS:
        assert results["checks"][name]["passed"], (name, results["checks"][name]["issues"])
    assert any("Not applicable by network design" in i for i in results["checks"]["Inconsistency assessment"]["issues"])
    assert results["valid"] is True, results["all_issues"]
    cli = subprocess.run([sys.executable, str(VALIDATOR), "--root", str(root), "--strict"], capture_output=True, text=True)
    assert cli.returncode == 0, cli.stdout[-2000:] + cli.stderr[-2000:]
    assert "arm-level Bayesian, nmakit" in cli.stdout

    # without a run record, a network with no closed loop is still recognised from the input
    (root / "06_analysis" / "tables" / "bayes_run_main.csv").unlink()
    check = val.generate_validation_report(root)["checks"]["Inconsistency assessment"]
    assert check["passed"] and any("no closed loop" in i for i in check["issues"]), check


def test_validator_still_blocks_what_is_missing_or_failed(tmp_path):
    """Accepting more layouts must not turn the gate into one that passes everything."""
    val = _validator()

    def check(root, name):
        return val.generate_validation_report(root)["checks"][name]

    # node-splitting that failed is not "nothing to split"
    failed = _documented_project(tmp_path / "failed", LOOP, nodesplit="failed")
    c = check(failed, "Inconsistency assessment")
    assert not c["passed"] and "failed" in c["issues"][0], c
    # a closed loop with no node-splitting result and no record
    loop = _documented_project(tmp_path / "loop", LOOP)
    (loop / "06_analysis" / "tables" / "bayes_run_main.csv").unlink()
    c = check(loop, "Inconsistency assessment")
    assert not c["passed"] and "closed loop" in c["issues"][0], c
    assert val.generate_validation_report(loop)["valid"] is False
    # ... which passes once the node-splitting table is there
    (loop / "06_analysis" / "tables" / "bayes_nodesplit_main.txt").write_text("Node-splitting analysis of inconsistency\n", encoding="utf-8")
    assert check(loop, "Inconsistency assessment")["passed"]
    # a record that says "done" without the table
    done = _documented_project(tmp_path / "done", LOOP, nodesplit="done")
    assert not check(done, "Inconsistency assessment")["passed"]

    # a treatment of the input that was not ranked, a league table that leaves one out
    short = _documented_project(tmp_path / "short")
    tables = short / "06_analysis" / "tables"
    (tables / "bayes_sucra_main.csv").write_text("treatment,SUCRA,P_best\nUsual care,0.2,0.1\nZeta B,0.8,0.9\n", encoding="utf-8")
    c = check(short, "SUCRA rankings")
    assert not c["passed"] and "Intervention A" in c["issues"][0], c
    (tables / "bayes_league_main.csv").write_text(",Usual care,Zeta B\nUsual care,Usual care,1\nZeta B,1,Zeta B\n", encoding="utf-8")
    assert not check(short, "League table")["passed"]

    # only the primary run: no sensitivity analysis; no graph from either route
    bare = _documented_project(tmp_path / "bare")
    for tag in ("fixed", "hn05"):
        (bare / "06_analysis" / "tables" / f"bayes_or_vs_ref_{tag}.csv").unlink()
    assert not check(bare, "Sensitivity analysis")["passed"]
    (bare / "06_analysis" / "nmakit" / "figures" / "fig1_network.png").unlink()
    assert not check(bare, "Network graph")["passed"]

    # a Bayesian run without its diagnostics table is not "a frequentist workflow"
    nodiag = _documented_project(tmp_path / "nodiag")
    for f in [*(nodiag / "06_analysis" / "tables").glob("bayes_diagnostics_*.csv"), nodiag / "06_analysis" / "bayes_fit_main.rds"]:
        f.unlink()
    assert not check(nodiag, "Bayesian convergence")["passed"]

    # nmakit alone, fitted to fewer treatments than the input holds (a subnetwork)
    kit_only = _documented_project(tmp_path / "kit_only")
    shutil.rmtree(kit_only / "06_analysis" / "tables")
    (kit_only / "06_analysis" / "bayes_fit_main.rds").unlink()
    kit = kit_only / "06_analysis" / "nmakit"
    (kit / "tables" / "league_table.csv").write_text(",A,B,C\nA,A,1,1\nB,1,B,1\nC,1,1,C\n", encoding="utf-8")
    assert all(check(kit_only, name)["passed"] for name in ("Network graph", "League table", "SUCRA rankings", "Bayesian convergence"))
    (kit / "tables" / "ranking.csv").write_text("treatment,Pscore\nA,0.9\nB,0.1\n", encoding="utf-8")
    (kit / "summary.json").write_text('{"status": "ok", "geometry": {"n_treatments": 2}}', encoding="utf-8")
    assert not check(kit_only, "SUCRA rankings")["passed"] and not check(kit_only, "Network graph")["passed"]

    # no input anywhere: an error that says where it looked
    empty = tmp_path / "empty"
    (empty / "06_analysis").mkdir(parents=True)
    report = val.generate_validation_report(empty)
    assert report["valid"] is False and "nma_input.csv" in report["error"] and "extraction.csv" in report["error"]


def test_validator_tells_a_star_from_a_loop(tmp_path):
    val = _validator()
    for name, text, expected in (
        ("star", STAR, False), ("loop", LOOP, True),
        ("contrast_tree", "study,treat1,treat2,TE,seTE\ns1,A,B,0.1,0.2\ns2,B,C,0.1,0.2\ns3,B,A,0.2,0.2\n", False),
        ("contrast_loop", "study,treat1,treat2,TE,seTE\ns1,A,B,0.1,0.2\ns2,B,C,0.1,0.2\ns3,C,A,0.2,0.2\n", True),
        ("wide", "study,treat1,event1,n1,treat2,event2,n2\ns1,A,1,9,B,2,9\ns2,A,1,9,C,2,9\n", False),
        ("no_study", "treatment,event,n\nA,1,9\nB,2,9\n", None),
    ):
        path = tmp_path / f"{name}.csv"
        path.write_text(text, encoding="utf-8")
        assert val.network_has_closed_loop(path) is expected, name


@needs_bayes
@needs_nmakit
def test_validator_on_real_arm_level_and_nmakit_runs(tmp_path):
    """#78 end to end: the files nma_15 (main, fixed, hn05) and nmakit write for a star network."""
    val = _validator()
    root = tmp_path / "p"
    (root / "05_extraction").mkdir(parents=True)
    (root / "05_extraction" / "extraction.csv").write_text(STAR, encoding="utf-8")
    work = root / "06_analysis"
    for args in (("main",), ("fixed", "fixed"), ("hn05", "random", "hn05")):
        r = _nma15(work, STAR, *args)
        assert r.returncode == 0, r.stderr[-2000:]
    r = _r(f'source("{NMAKIT}"); invisible(nma_run("arms.csv", sm = "OR", reference = "Usual care", small_values = "undesirable", '
           'outdir = "nmakit", formats = "png", dpi = 100, nsim = 300, verbose = FALSE))', work)
    assert r.returncode == 0, r.stderr[-2000:]
    results = val.generate_validation_report(root)
    assert results["routes"] == ["arm-level Bayesian", "nmakit"]
    for name in ROUTE_CHECKS:
        assert results["checks"][name]["passed"], (name, results["checks"][name]["issues"])
