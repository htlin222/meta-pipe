"""Regression tests for the fifth audit round of the network meta-analysis code.

Same bug type as the earlier rounds: the script ran to the end, exited 0 and its output looked
final, while the chains had not converged, the numbers described other data, the figure showed
the opposite direction, or the nodes belonged to another project. Each test reproduces one finding
on a network of a few trials with short chains. R tests are skipped when Rscript or a package is
missing.
"""

from __future__ import annotations

import csv
import importlib.util
import json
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


def _has_r_pkgs(*pkgs: str) -> bool:
    if not RSCRIPT:
        return False
    expr = "q(status = as.integer(!all(sapply(c(%s), requireNamespace, quietly = TRUE))))" % ",".join(
        f'"{p}"' for p in pkgs
    )
    return subprocess.run([RSCRIPT, "-e", expr], capture_output=True).returncode == 0


needs_bayes = pytest.mark.skipif(not _has_r_pkgs("gemtc", "rjags", "coda", "dplyr", "readr", "ggplot2"),
                                 reason="R with gemtc/rjags (JAGS) needed")
needs_figures = pytest.mark.skipif(not _has_r_pkgs("gemtc", "rjags", "coda", "dplyr", "readr", "ggplot2", "patchwork"),
                                   reason="R with gemtc/rjags (JAGS) and patchwork needed")

# Four treatments, one closed loop, seven two-arm trials. Lower event rates are better in the tests
# that set NMA_SMALL_VALUES=desirable.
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
# the same network without two trials: what a "low risk of bias only" sensitivity run is fitted to
ARMS_SUBSET = "".join(line for line in ARMS.splitlines(keepends=True) if not line.startswith(("s2,", "s7,")))

LONG = {"NMA_ADAPT": "1000", "NMA_ITER": "20000", "NMA_THIN": "5"}    # converges in a second or two
SHORT = {"NMA_ADAPT": "20", "NMA_ITER": "40", "NMA_THIN": "1"}        # cannot converge
CLEAN = ("NMA_REF_TREAT", "NMA_SMALL_VALUES", "NMA_ADAPT", "NMA_ITER", "NMA_THIN", "NMA_LABELS", "NMA_OUTCOME")


def _env(extra: dict) -> dict:
    return {**{k: v for k, v in os.environ.items() if k not in CLEAN}, "NMA_PARALLEL": "no", "NMA_TURNER": "no", **extra}


def _nma15(work: Path, data: str, tag: str, chains: dict, env: dict | None = None, figures: bool = False):
    work.mkdir(exist_ok=True)
    shutil.copy(R_DIR / "nma_15_bayes_armlevel.R", work)
    if figures:
        shutil.copy(R_DIR / "nma_15_bayes_figures.R", work)
    (work / f"arms_{tag}.csv").write_text(data, encoding="utf-8")
    return subprocess.run([RSCRIPT, "nma_15_bayes_armlevel.R", f"arms_{tag}.csv", tag], cwd=work, capture_output=True, text=True,
                          timeout=300, env=_env({"NMA_REF_TREAT": "Usual care", "NMA_NODESPLIT_ITER": "20000", **chains, **(env or {})}))


def _nma16(work: Path, infile: str, tag: str, env: dict | None = None):
    shutil.copy(R_DIR / "nma_16_bayes_robustness.R", work)
    return subprocess.run([RSCRIPT, "nma_16_bayes_robustness.R", infile, tag], cwd=work, capture_output=True, text=True,
                          timeout=300, env=_env(env or {}))


def _rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _fields(path: Path) -> dict:
    return {row["field"]: row["value"] for row in _rows(path)}


RESULT_TABLES = ("bayes_or_vs_ref_main.csv", "bayes_sucra_main.csv", "bayes_league_main.csv")


# --------------------------------------------------------------------------------------
# nma_15: chains that have not converged are not results
# --------------------------------------------------------------------------------------

@needs_bayes
def test_nma15_run_that_did_not_converge_writes_no_result_table_and_fails(tmp_path):
    """With 40 iterations (R-hat about 1.3, effective sample size about 25) the script wrote the same
    tables as a converged run, printed 'done main' and exited 0; R-hat > 1.05 was a console warning."""
    work = tmp_path / "w"
    r = _nma15(work, ARMS, "main", LONG)
    assert r.returncode == 0, r.stderr[-2000:]
    assert _fields(work / "tables" / "bayes_run_main.csv")["convergence"] == "converged"
    assert "Convergence: converged" in (work / "bayes_summary_main.txt").read_text()
    assert all((work / "tables" / t).exists() for t in RESULT_TABLES)

    r = _nma15(work, ARMS, "main", SHORT)
    assert r.returncode != 0 and "did not converge" in r.stderr, r.stdout[-500:] + r.stderr[-1500:]
    assert "done main" not in r.stdout
    # nothing that reads as a result is left, not even the tables of the earlier, converged run
    assert not [t for t in RESULT_TABLES if (work / "tables" / t).exists()]
    # what is needed to see why stays
    record = _fields(work / "tables" / "bayes_run_main.csv")
    assert record["convergence"] == "NOT CONVERGED" and "R-hat" in record["convergence_detail"]
    assert record["nodesplit"] == "not_run"
    assert (work / "bayes_summary_main.txt").read_text().startswith("NOT CONVERGED")
    diag = _rows(work / "tables" / "bayes_diagnostics_main.csv")
    assert any(float(row["rhat"]) >= 1.05 or float(row["ess"]) < 400 for row in diag)
    assert (work / "bayes_fit_main.rds").exists()


# --------------------------------------------------------------------------------------
# nma_16: summarises converged chains only, its own models included
# --------------------------------------------------------------------------------------

@needs_bayes
def test_nma16_refuses_a_saved_fit_that_did_not_converge(tmp_path):
    """The saved fit of the run above was turned into prediction intervals, ranks, absolute effects
    and GRADE categories, and the script printed 'robustness outputs written'."""
    work = tmp_path / "w"
    r = _nma15(work, ARMS, "main", SHORT)
    assert (work / "bayes_fit_main.rds").exists(), r.stderr[-1500:]
    r = _nma16(work, "arms_main.csv", "main", LONG)
    assert r.returncode != 0 and "did not converge" in r.stderr, r.stdout[-500:] + r.stderr[-1500:]
    written = sorted(p.name for p in (work / "tables").glob("bayes_*") if p.name.startswith(
        ("bayes_prediction", "bayes_rank_ci", "bayes_absolute", "bayes_grade", "bayes_ume")))
    assert not written, written


@needs_bayes
def test_nma16_holds_the_ume_and_prior_models_to_the_convergence_criteria(tmp_path):
    """The UME deviance and the empirical-prior tables were written whatever their chains looked like."""
    work = tmp_path / "w"
    assert _nma15(work, ARMS, "main", LONG).returncode == 0
    r = _nma16(work, "arms_main.csv", "main", {**SHORT, "NMA_TURNER": "yes"})
    assert r.returncode != 0 and "did not converge" in r.stderr, r.stdout[-500:] + r.stderr[-1500:]
    ume = {row["model"]: row for row in _rows(work / "tables" / "bayes_ume_main.csv")}
    assert ume["UME"]["status"].startswith("NOT CONVERGED") and ume["UME"]["DIC"] in ("", "NA")
    assert ume["consistency"]["status"] == "ok"
    run = _fields(work / "tables" / "bayes_robustness_run_main.csv")
    assert run["ume model"].startswith("NOT CONVERGED") and run["turner15 model"].startswith("NOT CONVERGED")
    assert not (work / "tables" / "bayes_or_vs_ref_turner15.csv").exists()
    assert (work / "tables" / "bayes_diagnostics_turner15.csv").exists()      # read by validate_nma_outputs.py

    r = _nma16(work, "arms_main.csv", "main", {**LONG, "NMA_TURNER": "yes"})
    assert r.returncode == 0, r.stdout[-500:] + r.stderr[-1500:]
    ume = {row["model"]: row for row in _rows(work / "tables" / "bayes_ume_main.csv")}
    assert ume["UME"]["status"] == "ok" and float(ume["UME"]["DIC"]) > 0
    assert (work / "tables" / "bayes_or_vs_ref_turner15.csv").exists()


@needs_bayes
def test_nma16_stops_when_the_input_file_is_not_the_fitted_data(tmp_path):
    """Called with a sensitivity tag and the main input file (the default), the script reported the
    main file's 14 arms as the data points of a model fitted to 10 and took the baseline risk from
    trials that were not in the model."""
    work = tmp_path / "w"
    assert _nma15(work, ARMS_SUBSET, "lowrob", LONG).returncode == 0
    (work / "arms_main.csv").write_text(ARMS, encoding="utf-8")

    r = _nma16(work, "arms_main.csv", "lowrob", LONG)
    assert r.returncode != 0 and "is not the data" in r.stderr, r.stdout[-500:] + r.stderr[-1500:]
    assert not (work / "tables" / "bayes_absolute_lowrob.csv").exists()
    assert not (work / "tables" / "bayes_ume_lowrob.csv").exists()

    r = _nma16(work, "arms_lowrob.csv", "lowrob", LONG)
    assert r.returncode == 0, r.stdout[-500:] + r.stderr[-1500:]
    assert {row["data_points"] for row in _rows(work / "tables" / "bayes_ume_lowrob.csv")} == {"10"}
    # baseline: the Usual care arms of the fitted trials, (30 + 28 + 31 + 29) / 400 = 295 per 1000
    assert {row["baseline_per_1000"] for row in _rows(work / "tables" / "bayes_absolute_lowrob.csv")} == {"295"}


# --------------------------------------------------------------------------------------
# nma_15_bayes_figures: the direction of benefit is the saved fit's
# --------------------------------------------------------------------------------------

@needs_figures
def test_figures_redrawn_alone_keep_the_direction_of_the_analysis(tmp_path):
    """Re-run alone ('to restyle figures') without NMA_SMALL_VALUES after a lower-is-better analysis,
    the script drew the rank probabilities and the 'Favours' labels for higher-is-better under the
    SUCRA values of the lower-is-better tables."""
    work = tmp_path / "w"
    r = _nma15(work, ARMS, "main", LONG, env={"NMA_SMALL_VALUES": "desirable"}, figures=True)
    assert r.returncode == 0, r.stderr[-2000:]
    first = {n: (work / "figures" / n).read_bytes() for n in ("bayes_rankogram_main.png", "bayes_forest_main.png")}

    r = subprocess.run([RSCRIPT, "nma_15_bayes_figures.R", "main"], cwd=work, capture_output=True, text=True, timeout=300, env=_env({}))
    assert r.returncode == 0, r.stderr[-2000:]
    for name, before in first.items():
        assert (work / "figures" / name).read_bytes() == before, f"{name} changed when redrawn without NMA_SMALL_VALUES"

    r = subprocess.run([RSCRIPT, "nma_15_bayes_figures.R", "main"], cwd=work, capture_output=True, text=True, timeout=300,
                       env=_env({"NMA_SMALL_VALUES": "undesirable"}))
    assert r.returncode != 0 and "fitted and ranked with 'desirable'" in r.stderr, r.stderr[-1500:]


@needs_figures
def test_no_figures_from_a_fit_that_did_not_converge(tmp_path):
    work = tmp_path / "w"
    r = _nma15(work, ARMS, "main", SHORT, figures=True)
    assert r.returncode != 0
    assert not list((work / "figures").glob("bayes_forest_main.*")) and not list((work / "figures").glob("bayes_rankogram_main.*"))
    assert (work / "figures" / "bayes_trace_main_NOT_CONVERGED.pdf").exists()
    r = subprocess.run([RSCRIPT, "nma_15_bayes_figures.R", "main"], cwd=work, capture_output=True, text=True, timeout=300, env=_env({}))
    assert r.returncode != 0 and "did not converge" in r.stderr, r.stderr[-1500:]


# --------------------------------------------------------------------------------------
# map_network_nodes.py: the node vocabulary is the project's own
# --------------------------------------------------------------------------------------

DECISIONS = (
    "RecordID,Title,Abstract,Final_Decision\n"
    'r1,"R-CHOP (rituximab, cyclophosphamide, doxorubicin) versus Pola-R-CHP in DLBCL",abstract,include\n'
    'r2,"Lenalidomide plus R-CHOP chemotherapy in DLBCL",abstract,include\n'
    'r3,"Tafasitamab in DLBCL",abstract,include\n'
)


def _map_nodes(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(REPO / "tooling" / "python" / "map_network_nodes.py"), "--project", "lymph", *args],
                          capture_output=True, text=True, timeout=60, env={**os.environ, "MA_PIPE_ROOT": str(root)})


def test_map_network_nodes_has_no_default_vocabulary(tmp_path):
    """Every project was mapped to the ten HER2 regimen classes of one breast cancer network: a
    lymphoma review got two trials under 'N1 Chemotherapy alone' beside nine empty HER2 nodes,
    exit 0, in a node_triage.json that named no source for the nodes."""
    rnd = tmp_path / "projects" / "lymph" / "03_screening" / "round-01"
    rnd.mkdir(parents=True)
    (rnd / "decisions.csv").write_text(DECISIONS, encoding="utf-8")

    r = _map_nodes(tmp_path)
    assert r.returncode != 0 and "no node vocabulary" in r.stderr, r.stdout[-800:] + r.stderr[-800:]
    assert "Trastuzumab" not in r.stdout and not (rnd / "node_triage.json").exists()

    nodes = tmp_path / "nodes.tsv"
    nodes.write_text("# code, label, regex\nRCHOP\tR-CHOP\tr-chop\nPOLA\tPola-R-CHP\tpola\nLEN\tLenalidomide + R-CHOP\tlenalidomide\n", encoding="utf-8")
    r = _map_nodes(tmp_path, "--nodes-file", str(nodes))
    assert r.returncode == 0, r.stderr[-800:]
    out = json.loads((rnd / "node_triage.json").read_text())
    assert out["node_counts"] == {"RCHOP": 2, "POLA": 1, "LEN": 1}
    assert out["unmapped_record_ids"] == ["r3"] and out["multi_node_records"] == 2
    assert out["vocabulary"].startswith("--nodes-file") and out["node_labels"]["POLA"] == "Pola-R-CHP"

    # the built-in vocabulary still exists, by name
    r = _map_nodes(tmp_path, "--builtin", "her2-neoadjuvant")
    assert r.returncode == 0 and json.loads((rnd / "node_triage.json").read_text())["vocabulary"] == "--builtin her2-neoadjuvant"

    for bad in ("RCHOP\tR-CHOP\n", "A\tx\t(unclosed\n", "A\tx\ta\nA\ty\tb\n"):
        nodes.write_text(bad, encoding="utf-8")
        r = _map_nodes(tmp_path, "--nodes-file", str(nodes))
        assert r.returncode != 0 and "ERROR" in r.stderr, bad


# --------------------------------------------------------------------------------------
# validate_nma_outputs.py: a check that could not run is not "no quality flags raised"
# --------------------------------------------------------------------------------------

def _validator():
    spec = importlib.util.spec_from_file_location("validate_nma_outputs_r5", NMA / "scripts" / "validate_nma_outputs.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_validator_does_not_report_not_assessable_checks_as_no_flags(tmp_path):
    """nmakit writes 'na' for a check it could not run (no closed loop, fewer than 10 studies). With
    every check 'na' the validator said 'no quality flags raised'."""
    val = _validator()
    out = tmp_path / "06_analysis" / "nmakit"
    out.mkdir(parents=True)
    qc = [{"figure": "fig1_network", "pass": True}]

    def messages(flags):
        (out / "summary.json").write_text(json.dumps({"figure_qc": qc, "flags": flags}), encoding="utf-8")
        passed, issues = val.check_nmakit_outputs(tmp_path)
        assert passed
        return " ".join(issues)

    text = messages({"heterogeneity": "na", "inconsistency_global": "na", "small_study": "na", "ranking": "ok"})
    assert "no quality flags raised" not in text
    assert "not assessable: heterogeneity, inconsistency_global, small_study" in text
    assert "no quality flags raised" not in messages({})
    assert "no quality flags raised" in messages({"heterogeneity": "ok", "ranking": "ok"})
    assert "heterogeneity = some concerns" in messages({"heterogeneity": "some", "ranking": "ok"})
