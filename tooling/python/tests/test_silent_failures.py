"""Regression tests for the 2026-12 audit of "runs cleanly, result is wrong" bugs.

Each test reproduces one finding from the audit: a script that finished without an
error while its result was wrong, was never computed, or a check that did not block.
The methods sources are in each module's references/methods.bib (see methods-audit.md).
R tests are skipped when Rscript or the packages are missing.
"""

from __future__ import annotations

import csv
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
RSCRIPT = shutil.which("Rscript")
PAIRWISE = REPO / "ma-meta-analysis" / "assets" / "r"
NMA = REPO / "ma-network-meta-analysis" / "assets" / "r"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _has_r_pkgs(*pkgs: str) -> bool:
    if not RSCRIPT:
        return False
    expr = "q(status = as.integer(!all(sapply(c(%s), requireNamespace, quietly = TRUE))))" % ",".join(
        f'"{p}"' for p in pkgs
    )
    return subprocess.run([RSCRIPT, "-e", expr], capture_output=True).returncode == 0


def _r(code: str, cwd: Path, env: dict | None = None, timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run([RSCRIPT, "-e", code], cwd=cwd, capture_output=True, text=True,
                          timeout=timeout, env={**os.environ, **(env or {})})


# --------------------------------------------------------------------------------------
# GRADE suggestions (ma-peer-review)
# --------------------------------------------------------------------------------------

grade = _load("auto_grade_suggestion", REPO / "ma-peer-review" / "scripts" / "auto_grade_suggestion.py")


@pytest.mark.parametrize("text,expected", [
    ("Not serious", 0), ("not serious", 0), ("No serious limitations", 0), ("None", 0),
    ("Undetected", 0), ("Low", 0), ("Serious", -1), ("Very serious", -2), ("High", -1), ("", 0),
])
def test_grade_not_serious_is_not_a_downgrade(text, expected):
    assert grade.parse_level(text) == expected


@pytest.mark.parametrize("design,expected", [
    ("Randomised controlled trial", 4), ("RCT", 4), ("Non-randomised study", 2),
    ("nonrandomized cohort", 2), ("quasi-randomised", 2), ("single-arm trial", 2),
])
def test_grade_non_randomised_starts_low(design, expected):
    assert grade.start_level({"design": design}, "moderate") == expected


def test_grade_prediction_interval_null_follows_the_measure():
    smd = {"i_squared": 60.0, "pi_lower": -0.4, "pi_upper": 0.6, "effect_measure": "SMD"}
    assert grade._suggest_inconsistency(smd).downgrade == -1          # spans 0
    rr = {"i_squared": 60.0, "pi_lower": 1.1, "pi_upper": 1.9, "effect_measure": "RR"}
    assert grade._suggest_inconsistency(rr).downgrade == 0            # excludes 1
    unknown = {"i_squared": 60.0, "pi_lower": -0.4, "pi_upper": 0.6}
    assert grade._suggest_inconsistency(unknown).downgrade == 0       # null unknown: PI not used


def test_grade_asymmetry_test_not_used_below_ten_studies():
    few = grade._suggest_publication_bias({"egger_p": 0.01, "k_studies": 5})
    assert few.downgrade == 0 and "NOT ASSESSED" in few.rationale
    assert grade._suggest_publication_bias({"egger_p": 0.01, "k_studies": 12}).downgrade == -1


def test_grade_ci_excluding_null_is_not_called_adequate_without_events():
    s = grade._suggest_imprecision({"ci_lower": 1.2, "ci_upper": 1.9, "effect_measure": "RR"})
    assert "NOT checked" in s.rationale
    assert "NOT ASSESSED" in grade._suggest_imprecision({"ci_lower": 1.2, "ci_upper": 1.9}).rationale


def test_grade_outcome_match_is_whole_name_only():
    stats = {"Event-free survival": {"k_studies": 5}, "pCR": {"k_studies": 7}}
    assert grade.match_outcome("os", "Overall survival", stats) is None
    assert grade.match_outcome("PCR", "", stats) == {"k_studies": 7}
    assert grade.match_outcome("efs", "event free survival", stats) == {"k_studies": 5}


def _run_grade(tmp_path: Path, stats: str | None):
    g = tmp_path / "grade_summary.csv"
    g.write_text("outcome_id,outcome_name,design\nos,Overall survival,RCT\n", encoding="utf-8")
    args = [sys.executable, str(REPO / "ma-peer-review" / "scripts" / "auto_grade_suggestion.py"),
            "--grade", str(g), "--out-csv", str(tmp_path / "o.csv"), "--out-md", str(tmp_path / "o.md")]
    if stats is not None:
        args += ["--stats", stats]
    return subprocess.run(args, capture_output=True, text=True)


def test_grade_no_statistics_is_not_rated_high(tmp_path):
    stats = tmp_path / "analysis_stats.json"
    stats.write_text('{"outcomes": {"pCR": {"i_squared": 0}}, "rob2_summary": {}}', encoding="utf-8")
    assert _run_grade(tmp_path, str(stats)).returncode == 0
    row = next(csv.DictReader((tmp_path / "o.csv").open(encoding="utf-8")))
    assert row["suggested_certainty"] == "Not assessed"


def test_grade_missing_stats_file_stops(tmp_path):
    res = _run_grade(tmp_path, str(tmp_path / "nope.json"))
    assert res.returncode != 0 and "not found" in res.stderr


# --------------------------------------------------------------------------------------
# Methods bibliographies
# --------------------------------------------------------------------------------------

methods_bib = _load("methods_bib", REPO / "tooling" / "python" / "methods_bib.py")
BIBS = sorted(REPO.glob("ma-*/references/methods.bib"))


def test_every_pmid_cited_in_module_code_is_in_its_methods_bib():
    assert methods_bib.cited_problems() == []


@pytest.mark.parametrize("bib", BIBS, ids=[b.parts[-3] for b in BIBS])
def test_methods_bib_entries_are_complete_and_audit_keys_exist(bib):
    entries = methods_bib.parse(bib)
    assert entries
    for key, fields in entries.items():
        assert fields.get("title") and fields.get("year") and fields.get("doi"), key
        assert fields.get("pmid") or "not in PubMed" in fields.get("note", ""), key
    audit = bib.with_name("methods-audit.md")
    assert audit.exists(), f"{audit} missing"
    cited = set(re.findall(r"\[@([A-Za-z0-9]+)\]|@([A-Za-z0-9]+)[;\]]", audit.read_text(encoding="utf-8")))
    keys = {a or b for a, b in cited}
    assert keys and keys <= set(entries), sorted(keys - set(entries))


def test_code_comment_citation_keys_exist_in_the_module_bib():
    for module in ("ma-meta-analysis", "ma-network-meta-analysis"):
        entries = methods_bib.parse(REPO / module / "references" / "methods.bib")
        for script in (REPO / module / "assets" / "r").glob("*.R"):
            for group in re.findall(r"\[([a-z]+\d{4}[a-z0-9]*(?:; ?[a-z]+\d{4}[a-z0-9]*)*)\]", script.read_text(encoding="utf-8")):
                for key in re.split(r"; ?", group):
                    assert key in entries, f"{script.name}: [{key}] not in {module}/references/methods.bib"


# --------------------------------------------------------------------------------------
# Deduplication (ma-search-bibliography)
# --------------------------------------------------------------------------------------

def test_dedupe_joins_copies_that_share_either_identifier(tmp_path):
    pytest.importorskip("bibtexparser")
    title = "Durvalumab plus chemotherapy in early breast cancer a randomised trial"
    (tmp_path / "a.bib").write_text(
        f"@article{{scopus1, title={{{title}}}, year={{2022}}, doi={{https://dx.doi.org/10.1000/ABC.1}}}}\n"
        f"@article{{pubmed1, title={{{title}}}, year={{2022}}, doi={{10.1000/abc.1}}, pmid={{12345}}}}\n"
        f"@article{{embase1, title={{{title}}}, year={{2022}}, pmid={{PMID: 12345}}}}\n"
        # one database gave only the DOI, the other only the PMID
        "@article{s2, title={Pembrolizumab for early triple negative breast cancer final analysis}, year={2021}, doi={10.1000/x.2}}\n"
        "@article{p2, title={Pembrolizumab for early triple-negative breast cancer: final analysis}, year={2021}, pmid={222}}\n"
        # same title, different papers: both carry a DOI and the DOIs differ
        "@article{c1, title={Correction to a randomised trial of something in breast cancer}, year={2020}, doi={10.1000/c.1}}\n"
        "@article{c2, title={Correction to a randomised trial of something in breast cancer}, year={2020}, doi={10.1000/c.2}}\n",
        encoding="utf-8")
    res = subprocess.run(
        [sys.executable, str(REPO / "ma-search-bibliography" / "scripts" / "multi_db_dedupe.py"),
         "--in-bib", str(tmp_path / "a.bib"), "--out-bib", str(tmp_path / "o.bib"), "--out-log", str(tmp_path / "o.log")],
        capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    import bibtexparser
    out = bibtexparser.loads((tmp_path / "o.bib").read_text(encoding="utf-8")).entries
    assert len(out) == 4, [e["ID"] for e in out]
    pembro = next(e for e in out if e["ID"] in {"s2", "p2"})
    assert pembro.get("doi") and pembro.get("pmid")            # the kept copy carries both identifiers
    assert {"c1", "c2"} <= {e["ID"] for e in out}


# --------------------------------------------------------------------------------------
# NMA output validator
# --------------------------------------------------------------------------------------

def test_nma_validator_is_not_valid_when_checks_fail(tmp_path):
    val = _load("validate_nma_outputs", REPO / "ma-network-meta-analysis" / "scripts" / "validate_nma_outputs.py")
    ext = tmp_path / "05_extraction" / "round-01"
    ext.mkdir(parents=True)
    (ext / "extraction.csv").write_text("study_id,treatment\ns1,A\ns1,B\ns2,B\ns2,C\n", encoding="utf-8")
    results = val.generate_validation_report(tmp_path, strict=False)
    assert any(not c["passed"] for c in results["checks"].values())
    assert results["valid"] is False
    assert "valid for publication" not in val.format_validation_report(results)


# --------------------------------------------------------------------------------------
# Pairwise R templates
# --------------------------------------------------------------------------------------

EXTRACTION_HEADER = "study_id,outcome_id,arm_label,n,mean,sd,events,total,outcome_type\n"


def _pairwise_project(tmp_path: Path, rows: list[str]) -> Path:
    (tmp_path / "05_extraction").mkdir()
    work = tmp_path / "06_analysis"
    for d in ("figures", "tables"):
        (work / d).mkdir(parents=True)
    (tmp_path / "05_extraction" / "extraction.csv").write_text(EXTRACTION_HEADER + "\n".join(rows) + "\n", encoding="utf-8")
    return work


def _twelve_studies() -> list[str]:
    rows = []
    for i in range(12):
        n = 60 + 20 * i
        placebo = f"S{i:02d},resp,Placebo,,,,{int(n * 0.30)},{n},binary"
        drug = f"S{i:02d},resp,Drug X,,,,{int(n * 0.45)},{n},binary"
        rows += [placebo, drug] if i % 2 else [drug, placebo]        # row order alternates
        rows += [f"S{i:02d},qol,Drug X,{n},{5 + 0.1 * i},10,,,continuous",
                 f"S{i:02d},qol,Placebo,{n},{2 + 0.05 * i},10,,,continuous"]
    return rows


@pytest.mark.skipif(not _has_r_pkgs("meta", "metafor", "dplyr", "readr"), reason="R packages not available")
def test_pairwise_direction_does_not_depend_on_row_order_and_bias_tests_run(tmp_path):
    work = _pairwise_project(tmp_path, _twelve_studies())
    res = _r(f'''
      suppressMessages({{ source("{PAIRWISE}/02_effect_sizes.R"); source("{PAIRWISE}/03_models.R") }})
      stopifnot(all(bin_es$yi > 0), all(cont_es$yi > 0))            # drug vs placebo in every study
      stopifnot(bin_model$method.random.ci == "HK")
      source("{PAIRWISE}/08_bias.R")
      stopifnot(grepl("Peters' test: t = ", sub_text), cont_label == "Pustejovsky-Rodgers test", !is.null(cont_bias$pval))
      suppressMessages(source("{PAIRWISE}/05_plots.R"))
      source("{REPO}/ma-publication-quality/assets/r/10_hakn_prediction.R")
      p <- read.csv("tables/prediction_intervals.csv")
      stopifnot(nrow(p) == 2, all(is.finite(p$pi_low)), all(p$pi_low < p$ci_low), all(p$pi_high > p$ci_high))
    ''', work)
    assert res.returncode == 0, res.stderr[-2500:]
    assert (work / "figures" / "funnel_binary_bias.png").exists()


@pytest.mark.skipif(not _has_r_pkgs("meta", "metafor", "dplyr", "readr"), reason="R packages not available")
def test_pairwise_stops_on_mixed_outcomes_and_unknown_comparator(tmp_path):
    rows = ["S1,resp,Placebo,,,,10,100,binary", "S1,resp,Drug,,,,20,100,binary",
            "S1,death,Drug,,,,5,100,binary", "S1,death,Placebo,,,,9,100,binary",
            "S2,resp,Drug,,,,30,100,binary", "S2,resp,Placebo,,,,15,100,binary",
            "S2,death,Drug,,,,4,100,binary", "S2,death,Placebo,,,,8,100,binary"]
    work = _pairwise_project(tmp_path, rows)
    res = _r(f'suppressMessages(source("{PAIRWISE}/02_effect_sizes.R"))', work)
    assert res.returncode != 0 and "MA_OUTCOME_ID" in res.stderr
    res = _r(f'suppressMessages(source("{PAIRWISE}/02_effect_sizes.R")); stopifnot(nrow(bin_es) == 2, all(bin_es$yi > 0))',
             work, {"MA_OUTCOME_ID": "resp"})
    assert res.returncode == 0, res.stderr[-1500:]
    # two active arms: nothing says which one is the comparator
    (tmp_path / "05_extraction" / "extraction.csv").write_text(
        EXTRACTION_HEADER + "S1,resp,Drug A,,,,10,100,binary\nS1,resp,Drug B,,,,20,100,binary\n", encoding="utf-8")
    res = _r(f'suppressMessages(source("{PAIRWISE}/02_effect_sizes.R"))', work)
    assert res.returncode != 0 and "comparator" in res.stderr
    res = _r(f'suppressMessages(source("{PAIRWISE}/02_effect_sizes.R")); stopifnot(bin_es$yi < 0)',
             work, {"MA_CONTROL_ARM": "drug b"})
    assert res.returncode == 0, res.stderr[-1500:]


def _robustness(tmp_path: Path, env: dict) -> dict:
    data = tmp_path / "in.csv"
    lines = ["study,eI,nI,eC,nC"]
    for i in range(8):
        n = 80 + 40 * i
        lines.append(f"S{i},{int(n * (0.42 + 0.02 * (i % 3)))},{n},{int(n * 0.30)},{n}")
    data.write_text("\n".join(lines) + "\n", encoding="utf-8")
    out = tmp_path / env["TAG_DIR"]
    out.mkdir()
    res = subprocess.run([RSCRIPT, str(PAIRWISE / "10_robustness.R"), str(data), "t"], cwd=out,
                         capture_output=True, text=True, timeout=600,
                         env={**os.environ, "MA_MEASURE": "RR", **env})
    assert res.returncode == 0, res.stderr[-2500:]
    return {r["analysis"]: r for r in csv.DictReader((out / "tables" / "robustness_t.csv").open(encoding="utf-8"))}


@pytest.mark.skipif(not _has_r_pkgs("metafor", "bayesmeta", "ggplot2"), reason="R packages not available")
def test_robustness_mid_follows_the_direction_of_benefit(tmp_path):
    """Benefit is RR > 1 here. P(benefit beyond MID) must be below P(benefit), and the
    MID may be typed as 0.90 or 1.11."""
    def probs(row):
        note = row["note"]
        return (float(re.search(r"P\(benefit\) ([\d.]+)%", note).group(1)),
                float(re.search(r"P\(benefit beyond MID ([\d.]+)\) ([\d.]+)%", note).group(2)),
                float(re.search(r"P\(benefit beyond MID ([\d.]+)\)", note).group(1)))
    key = "Bayesian RE, tau ~ half-normal(0.5)"
    a = probs(_robustness(tmp_path, {"MA_LOWER_IS_BETTER": "false", "MA_MID": "0.90", "TAG_DIR": "a"})[key])
    b = probs(_robustness(tmp_path, {"MA_LOWER_IS_BETTER": "false", "MA_MID": "1.11", "TAG_DIR": "b"})[key])
    assert a[1] <= a[0] and a[2] > 1                  # threshold shown on the benefit side
    assert abs(a[1] - b[1]) < 1.0


@pytest.mark.skipif(not _has_r_pkgs("metafor", "ggplot2"), reason="R packages not available")
def test_pet_peese_interval_is_the_wls_interval(tmp_path):
    rows = _robustness(tmp_path, {"MA_LOWER_IS_BETTER": "false", "TAG_DIR": "c"})
    pet = next(r for name, r in rows.items() if name.startswith("PET-PEESE"))
    res = _r(f'''
      suppressMessages(library(metafor))
      d <- read.csv("{tmp_path / "in.csv"}"); es <- escalc("RR", ai = eI, n1i = nI, ci = eC, n2i = nC, data = d)
      es$sei <- sqrt(es$vi); f <- if (grepl("PEESE selected", "{pet["analysis"]}")) yi ~ vi else yi ~ sei
      fit <- lm(f, data = es, weights = 1 / vi); sig <- summary(fit)$sigma; b <- coef(fit)[1]
      # round 6: a residual dispersion below 1 is set to 1 (the interval is never narrower than the
      # one the trials' own standard errors give); above 1 this is the plain WLS interval
      ci <- exp(b + c(-1, 1) * qt(0.975, fit$df.residual) * summary(fit)$coefficients[1, 2] / min(sig, 1))
      stopifnot(abs(ci[1] - {pet["lo"]}) < 1e-6, abs(ci[2] - {pet["hi"]}) < 1e-6)
    ''', tmp_path)
    assert res.returncode == 0, res.stderr[-1500:]


# --------------------------------------------------------------------------------------
# NMA R templates
# --------------------------------------------------------------------------------------

NMA_SETUP_STUB = '''
jags_ok <- TRUE; multinma_ok <- FALSE
MCMC_N_ADAPT <- 500; MCMC_N_ITER <- 2000; MCMC_THIN <- 1; MCMC_N_CHAINS <- 2
NMA_SM <- "OR"; NMA_REF_TREAT <- NULL; NMA_SMALL_VALUES <- "%s"
FIG_WIDTH <- 8; FIG_HEIGHT <- 6; FIG_DPI <- 40; FIG_DIR <- "figures"; TBL_DIR <- "tables"
dir.create(FIG_DIR, showWarnings = FALSE); dir.create(TBL_DIR, showWarnings = FALSE)
suppressMessages({ library(gemtc); library(coda); library(netmeta); library(meta); library(metafor)
                   library(ggplot2); library(readr); library(dplyr); library(tidyr) })
'''
NMA_DATA_STUB = '''
source("nma_01_setup.R")
data(smokingcessation, package = "netmeta")
p <- pairwise(list(treat1, treat2, treat3), event = list(event1, event2, event3), n = list(n1, n2, n3),
              data = smokingcessation, sm = "OR")
nma_data <- data.frame(studlab = p$studlab, treat1 = as.character(p$treat1), treat2 = as.character(p$treat2),
                       TE = p$TE, seTE = p$seTE, stringsAsFactors = FALSE)
'''


@pytest.mark.skipif(not _has_r_pkgs("gemtc", "rjags", "netmeta", "meta", "readr", "dplyr", "tidyr", "ggplot2"),
                    reason="R packages or JAGS not available")
def test_nma_templates_run_and_read_the_right_numbers(tmp_path):
    """nma_04 to nma_08 and nma_13 on netmeta's smoking-cessation network (4 treatments,
    two three-arm trials). Before the audit nma_04 stopped at the gemtc network, so none
    of the scripts that source it had ever run to the end."""
    for f in NMA.glob("nma_*.R"):
        shutil.copy(f, tmp_path / f.name)
    (tmp_path / "nma_01_setup.R").write_text(NMA_SETUP_STUB % "undesirable", encoding="utf-8")
    (tmp_path / "nma_02_data_prep.R").write_text(NMA_DATA_STUB, encoding="utf-8")
    # nma_05 runs nma_04 once; the later scripts reuse that workspace instead of refitting
    for name in ("nma_06_forest_plots.R", "nma_08_funnel.R", "nma_13_transitivity_tests.R"):
        path = tmp_path / name
        path.write_text(path.read_text(encoding="utf-8").replace('source("nma_04_models.R")', ""), encoding="utf-8")
    res = _r('''
      options(warn = 1)
      source("nma_05_inconsistency.R")
      stopifnot(NMA_REF_TREAT == "A", length(dic_re) == 1, is.finite(dic_re), min(ess) > 0)
      # baseline rows: one per study, with a standard error only in the three-arm trials
      base <- gemtc_data[is.na(gemtc_data$diff), ]
      stopifnot(nrow(base) == length(unique(nma_data$studlab)), sum(!is.na(base$std.err)) == 2)
      # the between-designs row is the inconsistency test (Q = 15.2 on 7 df for these data)
      dd0 <- decomp.design(net_re)$Q.decomp
      stopifnot(abs(p_between - dd0["Between designs", "pval"]) < 1e-12, p_between > 0.01)
      stopifnot(nrow(ns_df) == 6, all(c("TE.direct", "TE.indirect", "p.value") %in% names(ns_df)))
      source("nma_06_forest_plots.R")
      stopifnot(FAVOURS_RIGHT == "Favours treatment")
      direct <- list.files("figures", pattern = "^nma_forest_direct_")
      stopifnot(length(direct) == 6, length(unique(tools::md5sum(file.path("figures", direct)))) == 6)
      source("nma_08_funnel.R")
      stopifnot(setequal(funnel_order, net_re$trts), file.exists("figures/nma_funnel.png"))
      source("nma_13_transitivity_tests.R")
      stopifnot(n_total == 6)
    ''', tmp_path)
    assert res.returncode == 0, (res.stdout[-1500:], res.stderr[-2500:])
    assert "does not establish transitivity" in res.stdout
    assert "supports transitivity" not in res.stdout and "appears supported" not in res.stdout
    with (tmp_path / "tables" / "nma_node_splitting.csv").open(encoding="utf-8") as handle:
        assert len(list(csv.DictReader(handle))) == 6


@pytest.mark.skipif(not _has_r_pkgs("netmeta"), reason="netmeta not available")
def test_nma_forest_labels_follow_small_values(tmp_path):
    text = (NMA / "nma_06_forest_plots.R").read_text(encoding="utf-8")
    block = text[text.index("if (!NMA_SMALL_VALUES"):text.index("# --- 2. Forest plot: all treatments vs reference ---")]
    res = _r(f'''
      ref_treat <- "placebo"; NMA_SMALL_VALUES <- "desirable"
      {block}
      stopifnot(FAVOURS_LEFT == "Favours treatment", FAVOURS_RIGHT == "Favours placebo")
    ''', tmp_path)
    assert res.returncode == 0, res.stderr[-1500:]


@pytest.mark.skipif(not _has_r_pkgs("netmeta"), reason="netmeta not available")
def test_netmeta_api_the_templates_rely_on(tmp_path):
    """The calls the old templates made fail in netmeta 3; the ones the fixed templates
    make exist. If netmeta changes again this test says so before a user finds out."""
    res = _r('''
      suppressMessages(library(netmeta)); data(Senn2013)
      net <- netmeta(TE, seTE, treat1, treat2, studlab, data = Senn2013, sm = "MD")
      stopifnot(identical(rownames(decomp.design(net)$Q.decomp), c("Total", "Within designs", "Between designs")))
      ns <- netsplit(net)
      stopifnot(inherits(try(as.data.frame(ns), silent = TRUE), "try-error"),
                all(c("TE", "p") %in% names(ns$compare.random)), !is.null(ns$direct.random$TE))
      rk <- netrank(net, small.values = "desirable")
      stopifnot(!is.null(rk$ranking.random), setequal(names(rk$ranking.random), net$trts))
      pdf(NULL)
      stopifnot(inherits(try(funnel(net, order = rk$ranking.random), silent = TRUE), "try-error"))
      funnel(net, order = names(sort(rk$ranking.random, decreasing = TRUE)))
      stopifnot(!exists(".jags.version"))
    ''', tmp_path)
    assert res.returncode == 0, res.stderr[-2500:]


@pytest.mark.skipif(not _has_r_pkgs("netmeta", "readr"), reason="netmeta not available")
def test_cnma_interaction_model_is_fitted_or_named_as_not_estimable(tmp_path):
    text = (NMA / "nma_11_cnma.R").read_text(encoding="utf-8")
    # an active drug is never promoted to "inactive", and the fields read exist in netmeta 3
    assert "single_counts$trt[1]" not in text and "$tau2" not in text.replace("net_re$tau2", "")
    block = text[text.index("C_add <- as.matrix(cnma_add$C.matrix)"):text.index("# SECTION D: BAYESIAN CNMA")]
    res = _r(f'''
      suppressMessages({{ library(netmeta); library(readr) }}); TBL_DIR <- "."
      NMA_SM <- "OR"; inactive_treatment <- "plac"
      # A, B, A+B and placebo, every pair compared: the A*B interaction is estimable
      nma_data <- data.frame(
        studlab = paste0("s", 1:12),
        treat1 = rep(c("A", "B", "A+B", "A+B", "A+B", "A"), 2),
        treat2 = rep(c("plac", "plac", "plac", "A", "B", "B"), 2),
        TE = rep(c(0.3, 0.4, 1.2, 0.9, 0.8, -0.1), 2) + rep(c(0.05, -0.05), each = 6),
        seTE = 0.15, stringsAsFactors = FALSE)
      cnma_add <- discomb(TE, seTE, treat1, treat2, studlab, data = nma_data, sm = NMA_SM,
                          random = TRUE, common = TRUE, inactive = inactive_treatment)
      stopifnot(is.finite(cnma_add$Q.additive), is.null(cnma_add$Q))
      {block}
      stopifnot(identical(interaction_terms, "A*B"), !is.null(cnma_int), df_diff == 1,
                p_interaction < 0.05, file.exists("cnma_interaction_test.csv"))
    ''', tmp_path)
    assert res.returncode == 0, (res.stdout[-1200:], res.stderr[-2500:])


def test_turner_prior_labels_match_the_published_table(tmp_path):
    """The gemtc prior call takes the type first, and the values carry the right label."""
    text = (NMA / "nma_04_models.R").read_text(encoding="utf-8")
    assert 'mtc.hy.prior("dlnorm"' not in text
    for doc in ("nma-r-guide.md", "nma-package-comparison.md"):
        assert 'mtc.hy.prior("dlnorm"' not in (REPO / "ma-network-meta-analysis" / "references" / doc).read_text(encoding="utf-8")
    if not _has_r_pkgs("bayesmeta"):
        pytest.skip("bayesmeta not available")
    res = _r('''
      suppressMessages(library(bayesmeta))
      chk <- function(o, a, b, mu, s) { p <- TurnerEtAlPrior(o, a, b)$parameters["tau^2", ]
        stopifnot(abs(p["mu"] - mu) < 0.006, abs(p["sigma"] - s) < 0.006) }
      chk("all-cause mortality", "pharmacological", "placebo / control", -3.95, 1.34)
      chk("subjective outcomes (various)", "pharmacological", "placebo / control", -2.70, 1.52)
      chk("signs / symptoms reflecting continuation / end of condition", "pharmacological", "pharmacological", -2.29, 1.58)
    ''', tmp_path)
    assert res.returncode == 0, res.stderr[-1500:]
