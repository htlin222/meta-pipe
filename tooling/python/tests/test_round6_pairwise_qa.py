"""Sixth round, pairwise R templates, manuscript build and QA scripts: known leftovers of the audit rounds.

Each test reproduces one result that looked normal and was wrong, never computed, or a check
that did not block. R tests are skipped when R or a package is missing.
"""

from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
RSCRIPT = shutil.which("Rscript")
PAIRWISE = REPO / "ma-meta-analysis" / "assets" / "r"
PY = REPO / "tooling" / "python"


def _has_r_pkgs(*pkgs: str) -> bool:
    if not RSCRIPT:
        return False
    expr = "q(status = as.integer(!all(sapply(c(%s), requireNamespace, quietly = TRUE))))" % ",".join(
        f'"{p}"' for p in pkgs
    )
    return subprocess.run([RSCRIPT, "-e", expr], capture_output=True).returncode == 0


def need(*pkgs: str) -> None:
    if not _has_r_pkgs(*pkgs):
        pytest.skip("R or packages not available: " + ", ".join(pkgs))


def _rscript(script: Path, args: list[str], cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([RSCRIPT, str(script), *args], cwd=cwd, capture_output=True, text=True,
                          timeout=300, env={**os.environ, **(env or {})})


def _r(code: str, cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([RSCRIPT, "-e", code], cwd=cwd, capture_output=True, text=True,
                          timeout=300, env={**os.environ, **(env or {})})


def _py(script: Path, *args: str, cwd: Path | None = None, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *args], cwd=cwd, capture_output=True, text=True,
                          timeout=300, env={**os.environ, **(env or {})})


def _rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# --- 12_meta_regression.R ---------------------------------------------------------------

def _mr_fixture(tmp_path: Path) -> Path:
    """30 trials in three groups that agree far more closely than their standard errors predict."""
    lines = ["study,yi,sei,region,dose,age"]
    for i in range(30):
        grp = "ABC"[i // 10]
        yi = {"A": -0.5, "B": -0.5, "C": -0.1}[grp] + (-0.01 if i % 2 == 0 else 0.01)
        lines.append(f"T{i + 1},{yi:.3f},{[0.2, 0.3, 0.25][i % 3]},{grp},{i % 10 + 1},")
    return _write(tmp_path / "in.csv", "\n".join(lines) + "\n")


def test_meta_regression_interval_guard_holm_count_and_omnibus_wording(tmp_path):
    need("metafor")
    run = _rscript(PAIRWISE / "12_meta_regression.R", [str(_mr_fixture(tmp_path)), "t"], tmp_path,
                   {"MA_MEASURE": "SMD", "MR_PERM": "0", "MR_COVARIATES": "region:categorical;dose:continuous;age:continuous;sex"})
    assert run.returncode == 0, run.stderr
    rows = {r["term"]: r for r in _rows(tmp_path / "tables" / "meta_regression_t.csv") if r["status"] == "fitted"}
    c = rows["C vs A"]
    # Hartung-Knapp alone: 0.39 to 0.41. Conventional: 0.19 to 0.61.
    assert float(c["lo"]) == pytest.approx(0.193, abs=0.01) and float(c["hi"]) == pytest.approx(0.610, abs=0.01)
    assert c["interval"].startswith("conventional")
    assert float(rows["B vs A"]["p"]) > 0.9
    results = (tmp_path / "manuscript_snippets" / "meta_regression_t_results.md").read_text()
    # the omnibus P value is not attached to the interval of one coefficient
    assert "-0.21 to 0.21, conventional interval) for B vs A" in results
    assert results.count("Holm-adjusted P") == 2 and "the test of the covariate as a whole gave Holm-adjusted P<0.001" in results
    methods = (tmp_path / "manuscript_snippets" / "meta_regression_t_methods.md").read_text()
    assert "for the 2 covariates analysed" in methods and "adjusted for the number of covariates" not in methods
    # MA_HK_ADHOC=none keeps the unmodified tests
    run = _rscript(PAIRWISE / "12_meta_regression.R", [str(tmp_path / "in.csv"), "n"], tmp_path,
                   {"MA_MEASURE": "SMD", "MR_PERM": "0", "MR_COVARIATES": "region:categorical", "MA_HK_ADHOC": "none"})
    assert run.returncode == 0, run.stderr
    raw = {r["term"]: r for r in _rows(tmp_path / "tables" / "meta_regression_n.csv")}
    assert float(raw["C vs A"]["hi"]) - float(raw["C vs A"]["lo"]) < 0.05


# --- 07_sensitivity.R -------------------------------------------------------------------

EXTRACTION_HEADER = "study_id,outcome_id,arm_label,n,mean,sd,events,total,outcome_type"
MODELS = f'source("{PAIRWISE}/02_effect_sizes.R"); source("{PAIRWISE}/03_models.R")'


def _pairwise_project(tmp_path: Path, trials: list[tuple]) -> Path:
    rows = []
    for study, e1, n1, e2, n2 in trials:
        rows += [f"{study},dth,Drug,,,,{e1},{n1},binary", f"{study},dth,Placebo,,,,{e2},{n2},binary"]
    _write(tmp_path / "05_extraction" / "extraction.csv", EXTRACTION_HEADER + "\n" + "\n".join(rows) + "\n")
    work = tmp_path / "06_analysis"
    work.mkdir()
    return work


def test_leave_one_out_is_written_to_tables(tmp_path):
    """The leave-one-out result stayed in the R session: no table, nothing for the manuscript to cite."""
    need("meta", "metafor", "dplyr", "readr")
    work = _pairwise_project(tmp_path, [("A", 12, 100, 20, 100), ("B", 5, 100, 10, 100), ("C", 8, 120, 15, 118), ("D", 30, 300, 36, 290)])
    res = _r(MODELS + f'; source("{PAIRWISE}/07_sensitivity.R")' + '''
      out <- read.csv("tables/leave_one_out_binary.csv")
      stopifnot(identical(as.character(out$omitted), c("A", "B", "C", "D", "none")), all(out$k == c(3, 3, 3, 3, 4)))
      # each row is the primary model refitted without that study; the last row is the primary model
      for (i in 1:4) {
        m <- update(bin_model, subset = -i)
        stopifnot(abs(out$estimate[i] - exp(m$TE.random)) < 1e-6, abs(out$lo[i] - exp(m$lower.random)) < 1e-6,
                  abs(out$hi[i] - exp(m$upper.random)) < 1e-6)
      }
      stopifnot(abs(out$estimate[5] - exp(bin_model$TE.random)) < 1e-9, abs(out$hi[5] - exp(bin_model$upper.random)) < 1e-9)
    ''', work)
    assert res.returncode == 0, res.stderr[-2500:]


def test_primary_model_labels_studies_by_name(tmp_path):
    """`bin_es$slab` is NULL (escalc keeps slab as an attribute), so every study was labelled 1, 2, 3 in
    the forest plot, the funnel plot and the leave-one-out output."""
    need("meta", "metafor", "dplyr", "readr")
    work = _pairwise_project(tmp_path, [("Smith 2020", 12, 100, 20, 100), ("Lee 2021", 5, 100, 10, 100), ("Zero 2022", 0, 50, 0, 60)])
    res = _r(MODELS + '; stopifnot(setequal(bin_model$studlab, c("Smith 2020", "Lee 2021")), bin_model$k == 2)', work)
    assert res.returncode == 0, res.stderr[-2500:]


# --- 01_setup.R -------------------------------------------------------------------------

def test_setup_writes_a_lockfile_with_the_analysis_packages_and_no_project_library(tmp_path):
    """renv::init(bare = TRUE) + snapshot() on every source: an empty project library, every package
    downloaded again, and a lockfile that held renv alone."""
    need("renv", "meta", "metafor", "dplyr", "readr", "tidyr", "ggplot2", "gtsummary", "gt", "stringr")
    env = {"RENV_PATHS_ROOT": str(tmp_path / "renv-root"), "RENV_CONFIG_SANDBOX_ENABLED": "FALSE"}
    work = tmp_path / "06_analysis"
    work.mkdir()
    res = _rscript(PAIRWISE / "01_setup.R", [], work, env)
    assert res.returncode == 0, res.stderr[-2000:]
    assert sorted(p.name for p in work.iterdir()) == ["renv.lock"]      # no renv/ library, no .Rprofile
    lock = json.loads((work / "renv.lock").read_text())["Packages"]
    assert {"meta", "metafor", "dplyr", "gt"} <= set(lock)
    before = (work / "renv.lock").read_text()
    assert _rscript(PAIRWISE / "01_setup.R", [], work, env).returncode == 0
    assert (work / "renv.lock").read_text() == before
    # another version on record: stop, do not overwrite the record
    doc = json.loads(before)
    doc["Packages"]["meta"]["Version"] = "1.0-0"
    (work / "renv.lock").write_text(json.dumps(doc))
    res = _rscript(PAIRWISE / "01_setup.R", [], work, env)
    assert res.returncode != 0 and "meta (lockfile 1.0-0" in res.stderr
    assert json.loads((work / "renv.lock").read_text())["Packages"]["meta"]["Version"] == "1.0-0"


# --- 10_robustness.R --------------------------------------------------------------------

def _robust(tmp_path: Path, csv_text: str, env: dict) -> tuple[dict, str, str]:
    need("metafor", "ggplot2")
    infile = _write(tmp_path / "in.csv", csv_text)
    res = _rscript(PAIRWISE / "10_robustness.R", [str(infile), "t"], tmp_path, env)
    assert res.returncode == 0, res.stderr[-2500:]
    rows = {r["analysis"]: r for r in _rows(tmp_path / "tables" / "robustness_t.csv")}
    snip = tmp_path / "manuscript_snippets"
    return rows, (snip / "robustness_t_methods.md").read_text(), (snip / "robustness_t_results.md").read_text()


def test_pet_peese_interval_does_not_collapse_when_trials_agree(tmp_path):
    """Six SMDs of -0.49 to -0.51: PET-PEESE -0.50 (-0.51 to -0.49) beside a primary interval of -0.68 to -0.32."""
    data = "study,yi,sei\nA,-0.50,0.2\nB,-0.51,0.25\nC,-0.49,0.3\nD,-0.505,0.22\nE,-0.50,0.5\nF,-0.495,0.15\n"
    rows, _, _ = _robust(tmp_path, data, {"MA_MEASURE": "SMD"})
    (pp,) = [r for a, r in rows.items() if a.startswith("PET-PEESE")]
    prim = rows["Primary: REML + Hartung-Knapp"]
    assert float(pp["hi"]) - float(pp["lo"]) >= float(prim["hi"]) - float(prim["lo"])
    assert "dispersion below 1 was set to 1" in pp["note"]
    # heterogeneous trials: the dispersion is above 1 and the interval is the plain WLS one
    data = "study,yi,sei\nA,-0.9,0.2\nB,-0.1,0.25\nC,-0.5,0.3\nD,0.2,0.22\nE,-0.7,0.5\nF,-0.3,0.15\n"
    rows, _, _ = _robust(tmp_path, data, {"MA_MEASURE": "SMD"})
    (pp,) = [r for a, r in rows.items() if a.startswith("PET-PEESE")]
    assert "dispersion" not in pp["note"]


def test_methods_text_names_the_conventional_interval_when_nothing_else_ran(tmp_path):
    """Two trials, no Bayesian model: 'None of the planned sensitivity analyses ... could be run' beside a fitted row."""
    rows, methods, _ = _robust(tmp_path, "study,yi,sei\nA,-5,2\nB,-9,2.5\n", {"MA_MEASURE": "MD", "MA_TAU_SCALE": ""})
    assert rows["Sensitivity: REML, conventional (Wald) interval"]["status"] == "fitted"
    assert [a for a, r in rows.items() if r["status"] == "fitted"] == [
        "Primary: REML + Hartung-Knapp", "Sensitivity: REML, conventional (Wald) interval"]
    assert "we report the conventional (Wald) random-effects interval" in methods
    assert "None of the other planned sensitivity analyses" in methods
    assert "None of the planned" not in methods


TSA_TRIALS = ("study,year,eI,nI,eC,nC\nA,2010,10,100,30,100\nB,2011,150,1500,160,1500\nC,2012,8,120,25,120\n"
              "D,2013,200,2000,205,2000\nE,2014,12,150,30,150\n")


def test_tsa_uses_the_trials_and_the_model_of_the_primary_analysis(tmp_path):
    """A double-zero trial added its 800 participants to the accrued information (and a look) while every
    other analysis left it out, and the row's estimate was tsaskill's DerSimonian-Laird one (0.60 beside 0.57)."""
    need("tsaskill")
    (tmp_path / "a").mkdir(); (tmp_path / "b").mkdir()
    with_z, _, results = _robust(tmp_path / "a", TSA_TRIALS + "Z,2015,0,400,0,400\n", {"MA_MEASURE": "RR"})
    without, _, results0 = _robust(tmp_path / "b", TSA_TRIALS, {"MA_MEASURE": "RR"})
    tsa, tsa0 = with_z["TSA-adjusted CI"], without["TSA-adjusted CI"]
    assert tsa["status"] == "fitted"
    # the trial changes nothing but the note
    for col in ("est", "lo", "hi"):
        assert float(tsa[col]) == pytest.approx(float(tsa0[col]), rel=1e-9)
    assert tsa["note"].replace("; without Z (no estimable effect)", "") == tsa0["note"] and "without Z" in tsa["note"]
    assert "after the last of 5 trials" in results and "after the last of 5 trials" in results0
    # the estimate is the primary model's
    assert float(tsa["est"]) == pytest.approx(float(with_z["Primary: REML + Hartung-Knapp"]["est"]), rel=1e-4)


# --- docs that contradicted the templates -----------------------------------------------

def test_r_guides_show_the_hartung_knapp_settings_of_the_templates():
    """The guides showed `method.random.ci = "HK"` alone and advised dropping it for small subgroups,
    while 03_models.R sets adhoc.hakn.ci and common = FALSE."""
    refs = REPO / "ma-meta-analysis" / "references"
    for path in [refs / "r-figure-guide.md", *sorted((refs / "r-guides").glob("*.md"))]:
        lines = path.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            if 'method.random.ci = "HK"' in line and not line.lstrip().startswith(("**", "-")):
                nearby = " ".join(lines[i:i + 5])
                assert "adhoc.hakn.ci" in nearby, f"{path.name}:{i + 1} shows Hartung-Knapp without adhoc.hakn.ci"
    arch = (refs / "r-guides" / "10-script-architecture.md").read_text(encoding="utf-8")
    assert 'Omit `method.random.ci = "HK"`' not in arch and 'method.tau = "DL"' not in arch


# --- the "summary of findings" table ----------------------------------------------------

def test_grade_table_is_not_called_a_summary_of_findings(tmp_path):
    """The table has the GRADE domains and the rating, and no relative or absolute effect: it was written,
    and documented, as the summary of findings table. The guide also rendered it with a script that does not exist."""
    guide = (REPO / "ma-peer-review" / "references" / "grade-assessment-guide.md").read_text(encoding="utf-8")
    assert "render_sof_table.py" not in guide and not (REPO / "ma-peer-review" / "scripts" / "render_sof_table.py").exists()
    skill = (REPO / "ma-publication-quality" / "SKILL.md").read_text(encoding="utf-8")
    assert "Generate GRADE Summary of Findings table" not in skill
    assert "sof_table.csv" not in (REPO / "ma-agent-teams" / "prompts" / "qa-auditor.md").read_text(encoding="utf-8")
    need("readr", "dplyr")
    work = tmp_path / "06_analysis"
    work.mkdir()
    _write(tmp_path / "08_reviews" / "grade_summary.csv",
           "outcome_id,outcome_name,risk_of_bias,inconsistency,indirectness,imprecision,publication_bias,certainty,notes\n"
           "os,Overall survival,Not serious,Serious,Not serious,Not serious,Not assessed,Moderate,\n")
    res = _r(f'source("{REPO}/ma-publication-quality/assets/r/12_sof_table.R")', work)
    assert res.returncode == 0, res.stderr[-2000:]
    assert "not a complete summary of findings table" in res.stderr
    assert (work / "tables" / "grade_summary.csv").exists()


# --- build_manuscript.sh and length_lint.py ---------------------------------------------

MANUSCRIPT = REPO / "ma-manuscript-quarto" / "scripts"
BUILD_INDEX = '---\ntitle: "Fixture review"\nbibliography: references.bib\n---\n\n{{< include 01_introduction.qmd >}}\n'
BUILD_BIB = "@article{Page2021,\n  author = {Page, Matthew J.},\n  title = {The PRISMA 2020 statement},\n  journal = {BMJ},\n  year = {2021},\n  doi = {10.1136/bmj.n71}\n}\n"


def _build(tmp_path: Path, benchmark: str | None) -> subprocess.CompletedProcess:
    repo = tmp_path / "repo"
    repo.mkdir()
    for name in ("ma-manuscript-quarto", "ma-end-to-end", "ma-publication-quality", "tooling"):
        (repo / name).symlink_to(REPO / name, target_is_directory=True)
    manuscript = repo / "projects" / "fixture" / "07_manuscript"
    _write(manuscript / "index.qmd", BUILD_INDEX)
    _write(manuscript / "01_introduction.qmd", "# Introduction\n\nWe followed PRISMA 2020 [@Page2021].\n")
    _write(manuscript / "references.bib", BUILD_BIB)
    env = {**os.environ, "MA_PIPE_ROOT": str(repo)}
    env.pop("LENGTH_BENCHMARK", None)
    if benchmark is not None:
        env["LENGTH_BENCHMARK"] = benchmark
    return subprocess.run(["bash", str(repo / "ma-manuscript-quarto/scripts/build_manuscript.sh"), "--project", "fixture"],
                          capture_output=True, text=True, env=env, timeout=300)


def test_build_fails_when_the_length_benchmark_does_not_exist(tmp_path):
    """LENGTH_BENCHMARK with a typing error: a warning, no length check, ALL CHECKS PASSED."""
    bench = _write(tmp_path / "bench.json", '{"label": "fixture", "papers": [], "summary": {"main_text": [0, 100000]}}')
    (tmp_path / "good").mkdir(); (tmp_path / "bad").mkdir()
    good = _build(tmp_path / "good", str(bench))
    assert good.returncode == 0 and "ALL CHECKS PASSED" in good.stdout, good.stdout + good.stderr
    bad = _build(tmp_path / "bad", str(tmp_path / "bench.jsno"))
    assert bad.returncode != 0 and "ALL CHECKS PASSED" not in bad.stdout
    assert "Lengths: not checked, benchmark not found" in bad.stdout


def test_build_runs_the_length_linter_with_the_default_benchmark(tmp_path):
    """`uv run --locked length_lint.py`: uv asked for a lockfile of the script (it has inline metadata) and
    exited 2 before the linter started, so the step read "could not run" in every build."""
    res = _build(tmp_path, None)
    assert "Length lint against BMJ network meta-analyses" in res.stdout, res.stdout[-3000:]
    assert "could not run" not in res.stdout and "Unable to find lockfile" not in res.stdout
    assert res.returncode != 0 and "outside the published range" in res.stdout     # a one-sentence manuscript


LL_BENCH = {"label": "t", "papers": [], "summary": {"abstract": [8, 12], "main_text": [0, 1000]}}


def test_length_lint_reads_the_yaml_abstract_and_fails_when_there_is_none(tmp_path):
    """An abstract written as `abstract: |` in index.qmd was not counted, and with no abstract at all the
    Abstract row was simply missing: exit 0."""
    bench = _write(tmp_path / "bench.json", json.dumps(LL_BENCH))
    ms = tmp_path / "ms"
    _write(ms / "01_introduction.qmd", "# Introduction\n\nSome words of introduction here.\n")
    _write(ms / "index.qmd", '---\ntitle: "T"\n---\n\n{{< include 01_introduction.qmd >}}\n')
    out = tmp_path / "out.json"
    res = _py(MANUSCRIPT / "length_lint.py", "--dir", str(ms), "--benchmark", str(bench), "--json", str(out))
    assert res.returncode == 1, res.stdout + res.stderr
    (row,) = [r for r in json.loads(out.read_text())["rows"] if r["item"].startswith("Abstract")]
    assert row["status"] == "FAIL" and row["value"] == 0 and "no abstract found" in row["note"]
    _write(ms / "index.qmd", '---\ntitle: "T"\nabstract: |\n  **Background:** One two three four five.\n\n'
                             '  **Results:** Six seven eight nine ten.\nkeywords: [a]\n---\n\n{{< include 01_introduction.qmd >}}\n')
    res = _py(MANUSCRIPT / "length_lint.py", "--dir", str(ms), "--benchmark", str(bench), "--json", str(out))
    assert res.returncode == 0, res.stdout + res.stderr
    assert json.loads(out.read_text())["abstract"] == 10
    _write(ms / "index.qmd", '---\ntitle: "T"\nabstract: "One two three four five six seven eight nine."\n---\n')
    res = _py(MANUSCRIPT / "length_lint.py", "--dir", str(ms), "--benchmark", str(bench), "--json", str(out))
    assert res.returncode == 0 and json.loads(out.read_text())["abstract"] == 9


# --- prisma_flow.py ---------------------------------------------------------------------

def test_prisma_flow_does_not_take_the_pubmed_count_for_all_databases(tmp_path):
    """db_counts.csv with PubMed 8 and Scopus 7 and no `total` row: "Records identified (n=8)", the PubMed
    count of log.md, under --strict with "Counts reconcile"."""
    root = tmp_path
    _write(root / "02_search/round-01/db_counts.csv", "database,retrieved\npubmed,8\nscopus,7\n")
    _write(root / "02_search/round-01/log.md", "query: x\ncount: 8\n")
    _write(root / "02_search/round-01/dedupe.bib",
           "".join(f"@article{{r{i:02d},\n title={{T {i}}},\n year={{2020}}\n}}\n" for i in range(1, 9)))
    decisions = ["include", "include"] + ["exclude"] * 6
    _write(root / "03_screening/round-01/decisions.csv", "record_id,final_decision\n"
           + "".join(f"r{i:02d},{d}\n" for i, d in enumerate(decisions, 1)))
    _write(root / "04_fulltext/fulltext_decisions.csv", "record_id,FT_Final_Decision,FT_Exclusion_Code\nr01,include,\nr02,exclude,WRONG_DESIGN\n")
    _write(root / "05_extraction/study_map.csv", "record_id,study_id\nr01,S1\n")
    flow = MANUSCRIPT / "prisma_flow.py"
    args = ["--root", str(root), "--out", str(root / "flow.md")]
    done = _py(flow, *args)
    text = (root / "flow.md").read_text(encoding="utf-8")
    assert "Records identified (n=8)" not in text and "Records identified: 8" not in text
    assert "no usable `total` row" in text
    strict = _py(flow, *args, "--strict")
    assert strict.returncode != 0 and "total" in strict.stderr
    # with the total row the same project passes
    _write(root / "02_search/round-01/db_counts.csv", "database,retrieved\npubmed,8\nscopus,7\ntotal,15\n")
    strict = _py(flow, *args, "--strict")
    assert strict.returncode == 0, strict.stderr
    assert "Records identified (n=15)" in (root / "flow.md").read_text(encoding="utf-8")


# --- ai_disclosure.py -------------------------------------------------------------------

def test_ai_disclosure_counts_records_with_one_reviewer(tmp_path):
    """4 of 10 records had two decisions: "Records 4, kappa 1.00", and nothing about the other 6."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("ai_disclosure_r6", PY / "ai_disclosure.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    proj = tmp_path / "projects" / "p"
    rows = ["Reviewer1_Decision,Reviewer2_Decision,Final_Decision", "include,include,include", "exclude,exclude,exclude",
            "include,include,include", "exclude,exclude,exclude"] + ["exclude,,exclude"] * 5 + [",include,include"]
    _write(proj / "03_screening" / "round-01" / "decisions.csv", "\n".join(rows) + "\n")
    md, methods = mod.build(proj)
    assert "| 4 of 10 |" in md and "one reviewer only" in md and "6 of 10" in md
    assert "kappa 1.00 (the 4 of 10 records with two decisions)" in methods
    # all records dual-reviewed: nothing added
    _write(proj / "03_screening" / "round-01" / "decisions.csv", "\n".join(rows[:5]) + "\n")
    md, methods = mod.build(proj)
    assert "| 4 |" in md and "one reviewer only" not in md and "with two decisions" not in methods


# --- where the extraction sheet lives ---------------------------------------------------

def test_status_and_docs_use_the_extraction_path_the_gates_read(tmp_path):
    """Stage assertions, validate_extraction.py and the R templates read 05_extraction/extraction.csv;
    project_status.py and the agent-team prompts named 05_extraction/round-01/extraction.csv, so a
    project that passed the Stage 05 gate was shown with Stage 05 not done."""
    sys.path.insert(0, str(PY))
    import project_status
    _write(tmp_path / "05_extraction" / "extraction.csv", "study_id,outcome_id\nS1,os\n")
    assert project_status.check_stage_status(tmp_path, "05_extraction")["validated"] is True
    docs = [REPO / "ma-agent-teams" / "SKILL.md", *sorted((REPO / "ma-agent-teams" / "prompts").glob("*.md"))]
    for doc in docs:
        assert "round-01/extraction.csv" not in doc.read_text(encoding="utf-8"), doc.name


# --- check-stage.sh on a freshly initialised project ------------------------------------

def test_stage_06_gate_does_not_pass_on_the_empty_folders_of_a_new_project(tmp_path):
    """init_project.py creates 06_analysis/figures and tables empty; `make check-stage STAGE=06` on the new
    project exited 0 (every other stage failed, as it should)."""
    project = tmp_path / "p"
    for sub in ("figures", "tables"):
        (project / "06_analysis" / sub).mkdir(parents=True)
    link = REPO / "projects" / "zz-round6-empty-analysis-fixture"
    link.symlink_to(project, target_is_directory=True)
    try:
        gate = ["bash", str(REPO / "tooling/hooks/check-stage.sh"), "--project", link.name, "06"]
        empty = subprocess.run(gate, capture_output=True, text=True)
        assert empty.returncode == 2 and "06_analysis/figures not found or empty" in empty.stdout
        _write(project / "06_analysis/figures/forest.png", "x")
        half = subprocess.run(gate, capture_output=True, text=True)
        assert half.returncode == 2 and "06_analysis/tables not found or empty" in half.stdout
        _write(project / "06_analysis/tables/primary_interval.csv", "outcome\nbinary\n")
        assert subprocess.run(gate, capture_output=True, text=True).returncode == 0
    finally:
        link.unlink()


# --- ma-end-to-end/scripts --------------------------------------------------------------

END = REPO / "ma-end-to-end" / "scripts"


def test_only_one_init_project_and_it_writes_the_gate_version(tmp_path):
    """ma-end-to-end/scripts/init_project.py, the copy the end-to-end skill named, wrote no .ma_meta.json:
    a project made with it had no gate_version, so check-stage.sh printed its failed assertions as warnings."""
    assert not (END / "init_project.py").exists()
    assert "`scripts/init_project.py`" not in (REPO / "ma-end-to-end" / "SKILL.md").read_text(encoding="utf-8")
    root = tmp_path / "new"
    res = _py(PY / "init_project.py", "--name", "new", "--root", str(root), cwd=PY)
    assert res.returncode == 0, res.stderr
    assert json.loads((root / ".ma_meta.json").read_text())["gate_version"] >= 2


def test_validate_pipeline_reads_the_checklist_a_project_has(tmp_path):
    """It asked for a CHECKLIST.md in nine stage folders that nothing creates: nine "Missing checklist"
    lines and exit 2 for every project, while 09_qa/pipeline-checklist.md was read by nothing."""
    _write(tmp_path / ".ma_meta.json", '{"quality_mode": "strict", "gate_version": 3}')
    _write(tmp_path / "02_search/round-01/search_audit.json", "{}")
    checklist = _write(tmp_path / "09_qa/pipeline-checklist.md", "# Pipeline Checklist\n\n- [x] 01_protocol complete\n- [ ] 02_search complete\n")
    res = _py(END / "validate_pipeline.py", "--root", str(tmp_path), "--json")
    out = json.loads(res.stdout)
    assert res.returncode == 2 and out["issues"] == ["Unchecked: 09_qa/pipeline-checklist.md :: - [ ] 02_search complete"]
    checklist.write_text("# Pipeline Checklist\n\n- [x] 01_protocol complete\n- [x] 02_search complete\n")
    res = _py(END / "validate_pipeline.py", "--root", str(tmp_path), "--json")
    assert res.returncode == 0 and json.loads(res.stdout)["passed"] is True


def test_screening_quality_audit_flags_failed_ai_votes_and_refuses_a_file_it_cannot_read(tmp_path):
    """Every reviewer-2 vote "AI error: timeout": "No 'defaulting' or low-confidence reasons found", exit 0.
    The same line for a file without the reason columns, and exit 0 for a missing file."""
    sys.path.insert(0, str(END))
    import audit_screening_quality as audit
    header = "record_id,FT_Reviewer1_Decision,FT_Reviewer1_Reason,FT_Reviewer2_Decision,FT_Reviewer2_Reason\n"
    path = _write(tmp_path / "fulltext_decisions.csv", header + "r1,include,meets criteria,unclear,AI error: timeout\n"
                  "r2,unclear,Unable to determine from available full text,exclude,wrong design\nr3,include,ok,include,ok\n")
    issues = audit.audit_decisions(path)
    assert len(issues) == 2 and "(R2) for r1" in issues[0] and "(R1) for r2" in issues[1]
    with pytest.raises(SystemExit, match="nothing audited"):
        audit.audit_decisions(_write(tmp_path / "other.csv", "record_id,FT_Final_Decision\nr1,include\n"))
    with pytest.raises(SystemExit, match="nothing audited"):
        audit.audit_decisions(tmp_path / "absent.csv")


# --- session_log.py ---------------------------------------------------------------------

def test_session_log_does_not_lose_or_misreport_an_unfinished_session(tmp_path):
    """`update` with no session printed "Session updated" (exit 0) and stored nothing; `resume` after a
    session that was never ended said "This is a new project"; `start` then overwrote it."""
    log = PY / "session_log.py"
    project = tmp_path / "proj"
    project.mkdir()
    lost = _py(log, "--project", str(project), "update", "--task", "screened 200 records")
    assert lost.returncode != 0 and "Session updated" not in lost.stdout
    assert _py(log, "--project", str(project), "start").returncode == 0
    assert _py(log, "--project", str(project), "update", "--stage", "03_screening", "--task", "screened 200 records").returncode == 0
    resume = _py(log, "--project", str(project), "resume")
    assert "screened 200 records" in resume.stdout and "new project" not in resume.stdout and "not ended" in resume.stdout
    second = _py(log, "--project", str(project), "start")
    assert second.returncode == 0 and "archived as interrupted" in second.stdout
    history = [json.loads(line) for line in (project / "09_qa/sessions/session_history.jsonl").read_text().splitlines()]
    assert len(history) == 1 and history[0]["interrupted"] is True and history[0]["tasks"][0]["task"] == "screened 200 records"
    missing = _py(log, "--project", str(tmp_path / "no-such-project"), "resume")
    assert missing.returncode != 0


# --- checkpoint.py ----------------------------------------------------------------------

def test_checkpoint_restores_the_latest_and_does_not_nest_earlier_checkpoints(tmp_path):
    """`--restore --latest` took the last name in alphabetical order ("zeta", made before "alpha") and put
    back the older protocol; each checkpoint also contained every earlier checkpoint and the excluded
    renv library, because tar.add() of a folder is recursive."""
    import tarfile
    import time
    root = tmp_path / "p"
    pico = _write(root / "01_protocol/pico.yaml", "version: first\n")
    _write(root / "06_analysis/renv/library/pkg/DESCRIPTION", "x\n")
    script = END / "checkpoint.py"
    assert _py(script, "--root", str(root), "--create", "--name", "zeta").returncode == 0
    time.sleep(1.1)
    pico.write_text("version: second\n")
    assert _py(script, "--root", str(root), "--create", "--name", "alpha").returncode == 0
    with tarfile.open(root / "09_qa/checkpoints/alpha.tar.gz") as tar:
        names = tar.getnames()
    assert len(names) == len(set(names)) and "01_protocol/pico.yaml" in names
    assert not [n for n in names if n.endswith(".tar.gz") or "renv/library" in n]
    pico.write_text("version: third\n")
    assert _py(script, "--root", str(root), "--restore", "--latest", "--yes").returncode == 0
    assert pico.read_text() == "version: second\n"
    log = (root / "09_qa/checkpoint.log").read_text()
    assert "zeta" in log and "alpha" in log and log.count("\n") == 3
