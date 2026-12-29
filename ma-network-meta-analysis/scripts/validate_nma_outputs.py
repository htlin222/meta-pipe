#!/usr/bin/env python3
"""
NMA Output Validation Script
==============================

Validates completeness and consistency of Network Meta-Analysis outputs.

Three documented analysis routes write to different places; every check accepts the outputs of
the route(s) the project used (06_analysis/ unless stated):

- scripts nma_01 to nma_10: figures/network_graph.png, tables/league_table.csv, tables/sucra_rankings.csv
- arm-level Bayesian (nma_15, nma_16): tables/bayes_league_main.csv, tables/bayes_sucra_main.csv,
  tables/bayes_or_vs_ref_<tag>.csv per sensitivity run, tables/bayes_run_main.csv (run record)
- nmakit (nma_14): nmakit/figures/fig1_network.png, nmakit/tables/{league_table,ranking,netsplit}.csv

The treatment list is read from --input, or the first of 05_extraction/nma_input.csv (when the
arm-level route ran), 05_extraction/round-01/extraction.csv, 05_extraction/extraction.csv,
06_analysis/nma_prepared_data.csv and 05_extraction/nma_input.csv that holds treatment columns.

Checks:
1. Network graph exists
2. League table has all pairwise comparisons
3. Rankings cover every treatment
4. Inconsistency assessed (node-splitting), or not applicable by network design
5. CINeMA assessment for indirect comparisons
6. Bayesian convergence diagnostics (if a Bayesian model was fitted)
7. Sensitivity analysis
8. Journal-style publication figures + figure QC (nmakit, optional)

Usage:
    uv run validate_nma_outputs.py --root projects/ici-nsclc
    uv run validate_nma_outputs.py --root projects/ici-nsclc --out 09_qa/nma_validation.md
    uv run validate_nma_outputs.py --root projects/ici-nsclc --strict

Author: AI-assisted meta-analysis pipeline
"""

import argparse
import csv
import json
import math
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

TREATMENT_COLUMNS = ["intervention", "comparator", "treatment", "treat1", "treat2", "arm1", "arm2", "treatment_arm"]
NUMBERED_ARM = re.compile(r"^(treat|arm)\d+$")


def _treatment_columns(fieldnames) -> List[str]:
    """Columns that name a treatment arm: arm-level, contrast-level and wide (treat1..treatN)."""
    return [c for c in fieldnames or [] if c in TREATMENT_COLUMNS or NUMBERED_ARM.match(c)]


def extract_treatments_from_extraction(extraction_csv: Path) -> Set[str]:
    """Extract unique treatment names from extraction.csv."""
    treatments = set()

    with open(extraction_csv, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        columns = _treatment_columns(reader.fieldnames)
        for row in reader:
            for col in columns:
                if row.get(col) and row[col].strip():
                    treatments.add(row[col].strip())

    return treatments


def _norm(name: str) -> str:
    """Treatment name as the analysis scripts hold it (nmakit collapses spacing and replaces ':')."""
    return re.sub(r"\s+", " ", str(name).strip()).replace(":", "-")


def _read_rows(path: Path) -> List[dict]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _analysis(project_root: Path) -> Path:
    return project_root / "06_analysis"


def detect_routes(project_root: Path) -> List[str]:
    """Which documented analysis routes left outputs in the project."""
    analysis = _analysis(project_root)
    routes = []
    if any((analysis / name).exists() for name in ("nma_04_models.R", "nma_03_network_graph.R", "nma_05_inconsistency.R")):
        routes.append("scripts")
    if list(analysis.glob("bayes_fit_*.rds")) or list((analysis / "tables").glob("bayes_or_vs_ref_*.csv")):
        routes.append("arm-level Bayesian")
    if (analysis / "nmakit" / "summary.json").is_file():
        routes.append("nmakit")
    return routes


def find_nma_input(project_root: Path, explicit: Optional[Path] = None) -> Tuple[Optional[Path], List[Path]]:
    """The file the treatments are read from, and the candidates that were looked at."""
    if explicit is not None:
        return (explicit if explicit.is_file() else None), [explicit]
    extraction = project_root / "05_extraction"
    candidates = [
        extraction / "round-01" / "extraction.csv",
        extraction / "extraction.csv",
        _analysis(project_root) / "nma_prepared_data.csv",
        extraction / "nma_input.csv",
    ]
    if "arm-level Bayesian" in detect_routes(project_root):   # the file nma_15 read
        candidates.insert(0, candidates.pop())
    for path in candidates:
        if path.is_file() and extract_treatments_from_extraction(path):
            return path, candidates
    return None, candidates


def network_has_closed_loop(input_csv: Path) -> Optional[bool]:
    """True when the trial graph has a cycle, False for a star or tree, None when it cannot be told.

    Without a cycle no comparison has both direct and indirect evidence, so node-splitting has
    nothing to split and its absence is by design, not an omission (van Valkenhoef 2016,
    PMID: 26461181). A cycle inside a single multi-arm trial counts as a cycle here; whether such
    a network can be split is decided by gemtc and read from the run record.
    """
    rows = _read_rows(input_csv)
    if not rows:
        return None
    study_col = next((c for c in ("study", "study_id", "studlab", "trial", "author") if c in rows[0]), None)
    columns = _treatment_columns(rows[0].keys())
    edges, nodes = set(), set()
    by_study: Dict[str, Set[str]] = {}
    for i, row in enumerate(rows):
        arms = {_norm(row[c]) for c in columns if row.get(c) and row[c].strip()}
        nodes |= arms
        if len(arms) >= 2:          # contrast or wide row: the arms of one row are compared
            edges |= {tuple(sorted((a, b))) for a in arms for b in arms if a < b}
        elif study_col is None:
            return None
        if study_col is not None:   # long rows: the arms of one study are compared
            by_study.setdefault(row[study_col].strip(), set()).update(arms)
    for arms in by_study.values():
        edges |= {tuple(sorted((a, b))) for a in arms for b in arms if a < b}
    if not edges:
        return None
    parent = {n: n for n in nodes}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in edges:
        ra, rb = find(a), find(b)
        if ra == rb:
            return True
        parent[ra] = rb
    return False


def read_run_record(project_root: Path, tag: str = "main") -> Dict[str, str]:
    """tables/bayes_run_<tag>.csv, written by nma_15 (model, prior, reference, node-splitting status)."""
    path = _analysis(project_root) / "tables" / f"bayes_run_{tag}.csv"
    if not path.is_file():
        return {}
    return {row.get("field", ""): row.get("value", "") for row in _read_rows(path)}


def check_network_graph(
    project_root: Path, expected_treatments: Set[str]
) -> Tuple[bool, List[str]]:
    """Check if network graph exists and includes all treatments."""
    issues = []
    figures = _analysis(project_root) / "figures"

    # Check for network graph file (nma_03, or nmakit's fig1_network)
    graph_paths = [
        figures / "network_graph.png",
        figures / "figure_network.png",
        figures / "nma_network.png",
        *sorted((_analysis(project_root) / "nmakit" / "figures").glob("fig1_network.*")),
    ]

    graph_exists = any(p.exists() for p in graph_paths)

    if not graph_exists:
        issues.append(
            "❌ Network graph not found - nma_03_network_graph.R writes figures/network_graph.png, "
            "nma_14_publication_figures.R (nmakit) writes nmakit/figures/fig1_network.png"
        )
        return False, issues

    # nmakit draws the graph from the fitted network; summary.json holds its size. nmakit input
    # may carry display labels, so treatments are counted, not matched by name.
    drawn = (_nmakit_summary(project_root).get("geometry") or {}).get("n_treatments")
    if isinstance(drawn, int) and drawn != len(expected_treatments) and not any(p.exists() for p in graph_paths[:3]):
        issues.append(
            f"❌ The nmakit network graph shows {drawn} treatments, the input has {len(expected_treatments)} "
            "(a subnetwork, or another data set): there is no graph of the analysed network"
        )
        return False, issues

    # Check R script for treatment completeness
    r_script = project_root / "06_analysis" / "nma_03_network_graph.R"
    if r_script.exists():
        content = r_script.read_text()

        # Look for network plot creation
        if "netgraph" not in content and "network.plot" not in content:
            issues.append("⚠️ R script missing network plot command")

        # Check if all treatments mentioned
        missing_treatments = []
        for treatment in expected_treatments:
            if treatment not in content:
                missing_treatments.append(treatment)

        if missing_treatments:
            issues.append(
                f"⚠️ Treatments not found in R script: {', '.join(missing_treatments[:3])}"
            )

    return True, issues


def _nmakit_summary(project_root: Path) -> dict:
    path = _analysis(project_root) / "nmakit" / "summary.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _matrix_rows(path: Path) -> int:
    """Data rows of a league table written as a square matrix with a header row."""
    with path.open(newline="", encoding="utf-8-sig") as f:
        return max(len([r for r in csv.reader(f) if any(c.strip() for c in r)]) - 1, 0)


def check_league_table(
    project_root: Path, expected_treatments: Set[str]
) -> Tuple[bool, List[str]]:
    """Check if league table has all pairwise comparisons."""
    issues = []
    tables = _analysis(project_root) / "tables"

    # Expected number of pairwise comparisons: n*(n-1)/2
    n = len(expected_treatments)
    expected_comparisons = n * (n - 1) // 2

    # League tables written as an n x n matrix: nma_10, nma_15 (main run), nmakit
    matrices = [
        tables / "league_table.csv",
        tables / "bayes_league_main.csv",
        _analysis(project_root) / "nmakit" / "tables" / "league_table.csv",
    ]
    images = [tables / "league_table.png", tables / "table_league.png"]
    found = [p for p in matrices if p.exists()]

    if not found and not any(p.exists() for p in images):
        issues.append(
            f"❌ League table not found - should have {expected_comparisons} comparisons "
            "(tables/league_table.csv, tables/bayes_league_main.csv or nmakit/tables/league_table.csv)"
        )
        return False, issues

    # A league table with fewer rows than treatments leaves comparisons out
    passed = True
    for path in found:
        rows = _matrix_rows(path)
        if rows != n:
            where = path.relative_to(_analysis(project_root))
            if path.name == "league_table.csv" and path.parent == tables:
                issues.append(f"⚠️ League table has {rows} rows, expected {n}")
            else:
                passed = False
                issues.append(f"❌ {where} has {rows} treatment rows, the input has {n} treatments")

    # Check for league table heatmap (nma_10 only)
    heatmap_path = tables / "league_table_heatmap.png"
    if (tables / "league_table.csv").exists() and not heatmap_path.exists():
        issues.append(
            "⚠️ League table heatmap not found - run nma_10_tables.R to generate"
        )

    return passed, issues


def check_sucra_rankings(
    project_root: Path, expected_treatments: Set[str]
) -> Tuple[bool, List[str]]:
    """Check SUCRA rankings completeness."""
    issues = []
    analysis = _analysis(project_root)
    tables = analysis / "tables"

    # Check for SUCRA table/figure
    sucra_paths = [
        tables / "sucra_rankings.csv",
        tables / "table_rankings.csv",
        analysis / "figures" / "rankograms.png",
        tables / "bayes_sucra_main.csv",
        analysis / "nmakit" / "tables" / "ranking.csv",
    ]

    sucra_exists = any(p.exists() for p in sucra_paths)

    if not sucra_exists:
        issues.append(
            "❌ Rankings not found - nma_07_ranking.R writes tables/sucra_rankings.csv, nma_15 writes "
            "tables/bayes_sucra_main.csv, nmakit writes nmakit/tables/ranking.csv"
        )
        return False, issues

    # If CSV exists, validate all treatments present
    csv_path = tables / "sucra_rankings.csv"
    if csv_path.exists():
        with open(csv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        found_treatments = set()
        for row in rows:
            if "treatment" in row:
                found_treatments.add(row["treatment"])

        missing = expected_treatments - found_treatments
        if missing:
            issues.append(f"⚠️ Missing SUCRA for treatments: {', '.join(missing)}")

        # Check for uncertainty intervals
        has_uncertainty = any(
            "lower" in row or "upper" in row or "ci" in row for row in rows
        )
        if not has_uncertainty:
            issues.append("⚠️ SUCRA rankings missing uncertainty intervals")

    # Arm-level Bayesian ranking (original treatment names): a treatment of the input with no row
    # was not ranked.
    passed = True
    bayes = tables / "bayes_sucra_main.csv"
    if bayes.exists():
        ranked = {_norm(r.get("treatment", "")) for r in _read_rows(bayes)}
        missing = sorted({_norm(t) for t in expected_treatments} - ranked)
        if missing:
            passed = False
            issues.append(f"❌ tables/bayes_sucra_main.csv has no row for: {', '.join(missing)}")
        if not (tables / "bayes_rank_ci_main.csv").exists():
            issues.append("⚠️ SUCRA without rank uncertainty: nma_16_bayes_robustness.R adds the median rank with 95% CrI")
    # nmakit ranking: its input may carry display labels, so rows are counted. A different count
    # fails when it is the only ranking; next to another ranking it may be a second analysis.
    kit = analysis / "nmakit" / "tables" / "ranking.csv"
    if kit.exists():
        n_ranked = len(_read_rows(kit))
        if n_ranked != len(expected_treatments):
            only = not any(p.exists() for p in sucra_paths[:4])
            passed = passed and not only
            issues.append(
                f"{'❌' if only else '⚠️'} nmakit/tables/ranking.csv ranks {n_ranked} treatments, "
                f"the input has {len(expected_treatments)}"
            )

    return passed, issues


def _classic_inconsistency(project_root: Path) -> List[str]:
    """Notes on the nma_05 script and its outputs (the check as it was for the nma_01-10 route)."""
    issues = []
    content = (_analysis(project_root) / "nma_05_inconsistency.R").read_text()

    # Check for node-splitting analysis
    if "nodesplit" not in content.lower() and "node.split" not in content.lower():
        issues.append("⚠️ Node-splitting analysis not found in script")

    # Check for design-by-treatment interaction
    if "netsplit" not in content.lower() and "design.effect" not in content.lower():
        issues.append("⚠️ Design-by-treatment interaction test not found")

    # Check for output files
    inconsistency_outputs = [
        project_root / "06_analysis" / "figures" / "nodesplit.png",
        project_root / "06_analysis" / "figures" / "inconsistency_plot.png",
        project_root / "06_analysis" / "figures" / "heat_plot.png",
    ]

    if not any(p.exists() for p in inconsistency_outputs):
        issues.append("⚠️ No inconsistency assessment outputs found")

    return issues


def check_inconsistency_assessment(project_root: Path, input_csv: Optional[Path] = None) -> Tuple[bool, List[str]]:
    """Check if inconsistency was assessed, or cannot be assessed in this network.

    Accepted: the nma_05 script, a node-splitting table of the arm-level Bayesian run, nmakit's
    netsplit table. A run record that says node-splitting failed fails the check. When nothing was
    produced, a network without a closed loop passes as "not applicable by design"; a network
    with one fails.
    """
    analysis = _analysis(project_root)
    tables = analysis / "tables"
    issues: List[str] = []
    assessed = False

    record = read_run_record(project_root)
    status = record.get("nodesplit", "")
    if status == "failed":
        return False, [
            f"❌ Node-splitting failed in nma_15 ({record.get('nodesplit_detail', 'no detail recorded')}): "
            "inconsistency has not been assessed"
        ]

    nodesplit_tables = [p for p in sorted(tables.glob("bayes_nodesplit_*.txt")) if p.stat().st_size > 0]
    if status == "done" and not nodesplit_tables:
        return False, ["❌ The run record says node-splitting was done, but tables/bayes_nodesplit_main.txt is missing or empty"]
    if nodesplit_tables:
        assessed = True
        issues.append(f"✅ Bayesian node-splitting: tables/{nodesplit_tables[0].name}")

    netsplit = analysis / "nmakit" / "tables" / "netsplit.csv"
    if netsplit.is_file() and _read_rows(netsplit):
        assessed = True
        issues.append("✅ Direct vs indirect evidence (netmeta netsplit): nmakit/tables/netsplit.csv")

    if (analysis / "nma_05_inconsistency.R").exists():
        assessed = True
        issues.extend(_classic_inconsistency(project_root))

    if assessed:
        return True, issues

    # Nothing was produced: is that the design of the network, or an omission?
    if status == "not_applicable":
        return True, [
            "ℹ️ Not applicable by network design: gemtc found no comparison with both direct and independent "
            "indirect evidence (tables/bayes_run_main.csv). Report that inconsistency could not be assessed."
        ]
    loop = network_has_closed_loop(input_csv) if input_csv is not None else None
    if loop is False:
        return True, [
            "ℹ️ Not applicable by network design: the network has no closed loop, so no comparison has both "
            "direct and indirect evidence. Report that inconsistency could not be assessed."
        ]
    routes = detect_routes(project_root)
    if not routes or routes == ["scripts"]:
        return False, ["❌ Inconsistency assessment script not found (nma_05_inconsistency.R)"]
    reason = "the network has a closed loop" if loop else "the network structure could not be read from the input"
    return False, [
        f"❌ No inconsistency assessment found and {reason}: expected tables/bayes_nodesplit_main.txt (nma_15, main "
        "random-effects run) or nmakit/tables/netsplit.csv with rows"
    ]


def check_cinema_assessment(project_root: Path) -> Tuple[bool, List[str]]:
    """Check CINeMA GRADE assessment for NMA."""
    issues = []

    # Check for CINeMA results
    cinema_paths = [
        project_root / "08_reviews" / "cinema_assessment.csv",
        project_root / "08_reviews" / "grade_nma.csv",
        project_root / "07_manuscript" / "supplementary" / "table_s10_cinema.csv",
    ]

    cinema_exists = any(p.exists() for p in cinema_paths)

    if not cinema_exists:
        issues.append("❌ CINeMA assessment not found - required for NMA publication")
        issues.append(
            "   → Use https://cinema.ispm.unibe.ch/ to assess indirect comparisons"
        )
        return False, issues

    # If exists, check for intransitivity and incoherence assessments
    for path in cinema_paths:
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()

            if "intransitivity" not in content.lower():
                issues.append("⚠️ CINeMA missing intransitivity assessment")

            if "incoherence" not in content.lower():
                issues.append("⚠️ CINeMA missing incoherence assessment")

            break

    return True, issues


def diagnostics_issues(path: Path) -> list[str]:
    if not path.is_file():
        return [f"Missing fitted-model diagnostics: {path.name}"]
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        return [f"No diagnostic parameters in {path.name}"]
    issues, seen = [], set()
    for row in rows:
        parameter = (row.get("parameter") or "").strip()
        if not parameter or parameter in seen:
            issues.append(f"{path.name}: missing or duplicate parameter {parameter!r}")
        seen.add(parameter)
        try:
            rhat, ess = float(row["rhat"]), float(row["ess"])
        except (KeyError, TypeError, ValueError):
            issues.append(f"{path.name}: invalid R-hat or ESS for {parameter}")
            continue
        if not (math.isfinite(rhat) and 0 < rhat < 1.05 and math.isfinite(ess) and ess >= 400):
            issues.append(f"{path.name}: {parameter} failed R-hat < 1.05 and ESS ≥ 400 (R-hat={rhat:g}, ESS={ess:g})")
    return issues


def check_bayesian_convergence(project_root: Path) -> Tuple[bool, List[str]]:
    """Verify diagnostics reported by fitted models."""
    analysis = project_root / "06_analysis"
    tables = analysis / "tables"
    diagnostics = set(tables.glob("bayes_diagnostics_*.csv"))
    fits = list(analysis.glob("bayes_fit_*.rds"))
    diagnostics.update(tables / (fit.stem.replace("bayes_fit_", "bayes_diagnostics_", 1) + ".csv") for fit in fits)
    if not diagnostics:
        # A Bayesian run whose diagnostics table is missing is not a frequentist workflow
        bayes_run = sorted(p.name for p in [*analysis.glob("bayes_summary_*.txt"), *tables.glob("bayes_or_vs_ref_*.csv")])
        if bayes_run:
            return False, [
                f"Bayesian arm-level outputs found ({bayes_run[0]}, ...) without tables/bayes_diagnostics_<tag>.csv: "
                "re-run nma_15_bayes_armlevel.R, which writes R-hat and ESS for every parameter."
            ]
        if (analysis / "nmakit" / "summary.json").is_file() and not (analysis / "nma_04_models.R").exists():
            return True, ["Bayesian diagnostics do not apply to the frequentist nmakit workflow."]
        return False, ["No fitted-model diagnostics found."]
    issues = [issue for path in sorted(diagnostics) for issue in diagnostics_issues(path)]
    return not issues, issues


def check_sensitivity_analysis(project_root: Path) -> Tuple[bool, List[str]]:
    """Check sensitivity analysis: nma_09, or the sensitivity runs of the arm-level Bayesian route."""
    issues = []
    analysis = _analysis(project_root)

    # Arm-level Bayesian route: one bayes_or_vs_ref_<tag>.csv per sensitivity run
    # (nma_15_run_sensitivity.sh: fixed, hn05, data restrictions; nma_16: turner15, turner12)
    runs = {}
    for path in sorted((analysis / "tables").glob("bayes_or_vs_ref_*.csv")):
        tag = path.stem.replace("bayes_or_vs_ref_", "", 1)
        if tag != "main":
            runs[tag] = path
    r_script = analysis / "nma_09_sensitivity.R"

    if runs:
        empty = [tag for tag, path in runs.items() if not _read_rows(path)]
        if empty:
            return False, [f"❌ Sensitivity run(s) with an empty result table: {', '.join(empty)}"]
        issues.append(f"✅ Bayesian sensitivity runs: {', '.join(runs)}")
        missing = [tag for tag in ("fixed", "hn05") if tag not in runs]
        if missing:
            issues.append(f"⚠️ Standard sensitivity set incomplete (nma_15_run_sensitivity.sh): no {', '.join(missing)} run")
        if (analysis / "nmakit" / "summary.json").is_file():
            issues.append("✅ Frequentist concordance: nmakit (netmeta) results in nmakit/")
        elif not r_script.exists():
            issues.append("⚠️ No frequentist concordance analysis (nma_14_publication_figures.R or nma_09_sensitivity.R)")
        if not r_script.exists():
            return True, issues

    if not r_script.exists():
        issues.append(
            "⚠️ Sensitivity analysis not found: nma_09_sensitivity.R, or sensitivity runs of the arm-level "
            "Bayesian route (tables/bayes_or_vs_ref_<tag>.csv from nma_15_run_sensitivity.sh)"
        )
        return False, issues

    content = r_script.read_text()

    # Check for frequentist comparison (netmeta)
    if "netmeta" not in content.lower():
        issues.append(
            "⚠️ Frequentist sensitivity analysis not found (should use netmeta)"
        )

    # Check for leave-one-out analysis
    if "leave" not in content.lower() and "loo" not in content.lower():
        issues.append("⚠️ Leave-one-out sensitivity analysis not found")

    return True, issues


def check_cnma_outputs(project_root: Path) -> Tuple[bool, List[str]]:
    """Check CNMA outputs (optional — only if CNMA was run)."""
    issues = []

    # Check if CNMA was run (indicated by cnma_report.txt)
    cnma_report = project_root / "06_analysis" / "cnma_report.txt"

    if not cnma_report.exists():
        # CNMA is optional — not an issue if not run
        return True, ["ℹ️ CNMA not run (no combination treatments or not applicable)"]

    # If CNMA was run, validate outputs
    # Check component forest plot
    component_plot = (
        project_root / "06_analysis" / "figures" / "cnma_components_additive.png"
    )
    if not component_plot.exists():
        issues.append("⚠️ CNMA component forest plot not found")

    # Check interaction test results
    interaction_csv = (
        project_root / "06_analysis" / "tables" / "cnma_interaction_test.csv"
    )
    if not interaction_csv.exists():
        issues.append(
            "⚠️ CNMA interaction test results not found "
            "(tables/cnma_interaction_test.csv)"
        )

    # Check model comparison table
    model_comparison_csv = (
        project_root / "06_analysis" / "tables" / "cnma_model_comparison.csv"
    )
    if not model_comparison_csv.exists():
        issues.append(
            "⚠️ CNMA model comparison table not found "
            "(tables/cnma_model_comparison.csv)"
        )

    if not issues:
        issues.append("✅ CNMA outputs complete (component effects + interaction test)")

    return True, issues


def check_meta_regression_outputs(project_root: Path) -> Tuple[bool, List[str]]:
    """Check NMA meta-regression outputs (the methods gate enforces the planned covariates)."""
    tables = project_root / "06_analysis" / "tables"
    results = [p for p in sorted(tables.glob("meta_regression_*.csv")) if not p.name.endswith("_effects.csv")]
    if not results:
        return True, ["⚠️ NMA meta-regression not run: nma_12_meta_regression.R, or state in the protocol why it does not apply"]
    issues = []
    for path in results:
        with path.open(newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                if row.get("status") in {"missing_column", "failed"}:
                    issues.append(f"⚠️ Meta-regression on {row.get('covariate')} did not run: {row.get('reason')}")
    return True, issues or ["✅ NMA meta-regression outputs present"]


def check_transitivity_tests(project_root: Path) -> Tuple[bool, List[str]]:
    """Check statistical transitivity assessment outputs (optional)."""
    issues = []

    transit_report = (
        project_root / "06_analysis" / "transitivity_assessment_report.txt"
    )

    if not transit_report.exists():
        return True, [
            "ℹ️ Statistical transitivity tests not run "
            "(ensure clinical assessment in nma-assumptions.md is done)"
        ]

    # Check traffic light table
    transit_csv = project_root / "06_analysis" / "tables" / "transitivity_tests.csv"
    if not transit_csv.exists():
        issues.append("⚠️ Transitivity test results CSV not found")

    if not issues:
        issues.append("✅ Statistical transitivity assessment complete")

    return True, issues


def check_nmakit_outputs(project_root: Path) -> Tuple[bool, List[str]]:
    """Check journal-style publication figures + QC from nmakit (optional).

    Produced by nma_14_publication_figures.R into 06_analysis/nmakit/.
    Fails only when the figure QC loop left a figure flagged.
    """
    summary_path = project_root / "06_analysis" / "nmakit" / "summary.json"
    if not summary_path.exists():
        return True, [
            "ℹ️ Journal-style figures not generated "
            "(optional: run nma_14_publication_figures.R)"
        ]

    try:
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return False, [f"❌ nmakit summary.json unreadable: {exc}"]

    issues: List[str] = []
    passed = True
    qc = summary.get("figure_qc") or []
    if isinstance(qc, dict):  # column-oriented JSON from R
        keys = list(qc.keys())
        qc = [dict(zip(keys, vals)) for vals in zip(*[qc[k] for k in keys])]
    failed = [row.get("figure", "?") for row in qc if not row.get("pass", False)]
    if failed:
        passed = False
        issues.append(f"❌ Figure QC failed: {', '.join(failed)} (see nmakit/figures/contact_sheet.png)")

    flags = summary.get("flags") or {}
    concerns = {k: v for k, v in flags.items() if v in ("some", "major")}
    for name, level in concerns.items():
        issues.append(f"⚠️ nmakit quality flag: {name} = {level} concerns (report it in the results)")
    # A check nmakit could not run is "na" (not assessable): a star network has no inconsistency
    # test, fewer than 10 studies no funnel test. That is not "no concerns", and a summary with no
    # flags at all is not a set of passed checks. Before, both were reported as
    # "no quality flags raised".
    known = {"ok", "some", "major"}
    not_assessed = sorted(k for k, v in flags.items() if v not in known)
    if not_assessed:
        issues.append(
            f"⚠️ nmakit checks not assessable: {', '.join(not_assessed)} "
            "(report each as not assessed, not as free of concerns)"
        )
    for note in summary.get("issues") or []:
        issues.append(f"⚠️ nmakit data issue: {note}")

    if passed and not flags:
        issues.append(f"✅ {len(qc)} journal-style figures passed QC; ⚠️ summary.json holds no quality flags")
    elif passed and not concerns and not not_assessed:
        issues.append(f"✅ {len(qc)} journal-style figures passed QC; no quality flags raised")
    elif passed:
        issues.append(f"✅ {len(qc)} journal-style figures passed QC")
    return passed, issues


def generate_validation_report(project_root: Path, strict: bool = False, input_csv: Optional[Path] = None) -> Dict:
    """Generate comprehensive NMA validation report."""

    # Extract expected treatments from the input the analysis used
    extraction_csv, looked_at = find_nma_input(project_root, input_csv)

    if extraction_csv is None:
        return {
            "valid": False,
            "error": "No NMA input with treatment columns found. Looked at: "
            + ", ".join(str(p) for p in looked_at)
            + ". Pass --input <csv> if the data are elsewhere.",
        }

    expected_treatments = extract_treatments_from_extraction(extraction_csv)

    if len(expected_treatments) < 3:
        return {
            "valid": False,
            "error": f"Only {len(expected_treatments)} treatments found - NMA requires ≥3",
        }

    # Run all checks
    checks = [
        ("Network graph", check_network_graph, [project_root, expected_treatments]),
        ("League table", check_league_table, [project_root, expected_treatments]),
        ("SUCRA rankings", check_sucra_rankings, [project_root, expected_treatments]),
        ("Inconsistency assessment", check_inconsistency_assessment, [project_root, extraction_csv]),
        ("CINeMA GRADE", check_cinema_assessment, [project_root]),
        ("Bayesian convergence", check_bayesian_convergence, [project_root]),
        ("Sensitivity analysis", check_sensitivity_analysis, [project_root]),
        ("CNMA (component NMA)", check_cnma_outputs, [project_root]),
        ("NMA meta-regression", check_meta_regression_outputs, [project_root]),
        ("Transitivity tests", check_transitivity_tests, [project_root]),
        ("Publication figures (nmakit)", check_nmakit_outputs, [project_root]),
    ]

    results = {
        "input": str(extraction_csv),
        "routes": detect_routes(project_root),
        "n_treatments": len(expected_treatments),
        "treatments": sorted(expected_treatments),
        "checks": {},
        "all_issues": [],
        "valid": True,
    }

    for name, check_func, args in checks:
        passed, issues = check_func(*args)
        results["checks"][name] = {"passed": passed, "issues": issues}
        results["all_issues"].extend(issues)

        # A failed check makes the outputs not valid, with or without --strict.
        # --strict only decides the exit code. Before this, a run without --strict
        # printed "NMA outputs valid for publication" above a list of failed checks.
        if not passed:
            results["valid"] = False

    return results


def format_validation_report(results: Dict) -> str:
    """Format validation results as markdown."""

    if "error" in results:
        return f"# NMA Validation Report\n\n❌ **Error**: {results['error']}\n"

    lines = [
        "# NMA Output Validation Report",
        "",
        f"**Input**: {results.get('input', 'n/a')}",
        f"**Analysis route(s)**: {', '.join(results.get('routes') or []) or 'none detected'}",
        f"**Treatments**: {results['n_treatments']} ({', '.join(results['treatments'])})",
        f"**Expected Comparisons**: {results['n_treatments'] * (results['n_treatments'] - 1) // 2}",
        "",
        "---",
        "",
        "## Validation Checks",
        "",
    ]

    for check_name, check_data in results["checks"].items():
        status = "✅" if check_data["passed"] else "❌"
        lines.append(f"### {status} {check_name}")

        if check_data["issues"]:
            lines.append("")
            for issue in check_data["issues"]:
                lines.append(f"- {issue}")
        else:
            lines.append("")
            lines.append("✅ All checks passed")

        lines.append("")

    # Summary
    lines.extend(["---", "", "## Summary", ""])

    passed_count = sum(1 for c in results["checks"].values() if c["passed"])
    total_count = len(results["checks"])

    lines.append(f"**Passed**: {passed_count}/{total_count} checks")
    lines.append("")

    if results["valid"]:
        lines.append("✅ **NMA outputs valid for publication**")
    else:
        lines.append(
            f"❌ **{total_count - passed_count} of {total_count} checks failed - address before submission**"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## Required NMA Outputs for Publication",
            "",
            "Per PRISMA-NMA checklist:",
            "",
            "- [ ] Network graph (geometry)",
            "- [ ] League table (all pairwise comparisons)",
            "- [ ] Treatment rankings (SUCRA/P-scores with uncertainty)",
            "- [ ] Inconsistency assessment (node-splitting + design-by-treatment), or a statement that the network has no closed loop",
            "- [ ] CINeMA GRADE assessment (intransitivity + incoherence)",
            "- [ ] Bayesian convergence diagnostics (if gemtc used)",
            "- [ ] Sensitivity analysis (frequentist concordance)",
            "",
        ]
    )

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Validate NMA outputs for publication readiness",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  uv run validate_nma_outputs.py --root projects/ici-nsclc
  uv run validate_nma_outputs.py --root projects/ici-nsclc --out 09_qa/nma_validation.md
  uv run validate_nma_outputs.py --root projects/ici-nsclc --strict
        """,
    )

    parser.add_argument("--root", required=True, help="Project root directory")
    parser.add_argument(
        "--input",
        help="CSV the treatments are read from (default: the first of 05_extraction/round-01/extraction.csv, "
        "05_extraction/extraction.csv, 06_analysis/nma_prepared_data.csv, 05_extraction/nma_input.csv "
        "with treatment columns; nma_input.csv first when the arm-level Bayesian route ran)",
    )
    parser.add_argument("--out", help="Output markdown file (default: stdout)")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail validation if any check fails (exit code 1)",
    )

    args = parser.parse_args()

    project_root = Path(args.root)
    if not project_root.exists():
        print(f"Error: Project root not found: {project_root}", file=sys.stderr)
        sys.exit(1)

    # Generate validation report
    results = generate_validation_report(project_root, args.strict, Path(args.input) if args.input else None)

    # Format report
    report = format_validation_report(results)

    # Output
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report)
        print(f"✅ NMA validation report written to: {out_path}")
    else:
        print(report)

    # Exit code
    if args.strict and not results.get("valid", False):
        sys.exit(1)


if __name__ == "__main__":
    main()
