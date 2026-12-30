"""Regression tests for the sixth round: figures and rendered layout (#92, #93, #96, #103, #104, #106, #107).

Each figure test draws the figure with R on a small network and reads the PNG that was written:
a label that is cut off, or drawn over its neighbour, in a figure whose QC says PASS is a check
that does not block. R tests are skipped when Rscript or a package is missing.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
RSCRIPT = shutil.which("Rscript")
NMAKIT = REPO / "ma-network-meta-analysis" / "assets" / "nmakit" / "nmakit.R"
NMA_17 = REPO / "ma-network-meta-analysis" / "assets" / "r" / "nma_17_exchangeability.R"


def _load(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _has_r_pkgs(*pkgs: str) -> bool:
    if not RSCRIPT:
        return False
    expr = "q(status = as.integer(!all(sapply(c(%s), requireNamespace, quietly = TRUE))))" % ",".join(
        f'"{p}"' for p in pkgs
    )
    return subprocess.run([RSCRIPT, "-e", expr], capture_output=True).returncode == 0


needs_nmakit = pytest.mark.skipif(
    not _has_r_pkgs("netmeta", "meta", "ggplot2", "ragg", "systemfonts", "png", "jsonlite", "gtable"),
    reason="R with netmeta, ggplot2, ragg, systemfonts and png needed")
needs_exch = pytest.mark.skipif(not _has_r_pkgs("netmeta", "meta", "ggplot2", "dplyr", "readr", "tidyr", "scales"),
                                reason="R with netmeta, ggplot2, dplyr, readr and tidyr needed")

LONG_A = "Group A, extended supervised intervention"
LONG_B = "Group B, standard intervention with scheduled follow-up"

# Star network round a common comparator with two long treatment names and one three-arm trial
# (the labels of #106 and #107).
LONG_ARMS = f"""study,treatment,event,n,followup,mean_age,year
S01,Usual care,30,100,12,54,2011
S01,"{LONG_A}",22,100,12,54,2011
S02,Usual care,41,120,6,61,2013
S02,"{LONG_A}",30,118,6,61,2013
S03,Usual care,18,80,12,48,2015
S03,"{LONG_B}",15,82,12,48,2015
S04,Usual care,55,150,24,66,2016
S04,"{LONG_B}",44,149,24,66,2016
S05,Usual care,25,90,12,58,2018
S05,Drug C,14,92,12,58,2018
S06,Usual care,33,110,6,63,2019
S06,Drug C,21,108,6,63,2019
S07,Usual care,29,95,12,52,2021
S07,Drug D,20,97,12,52,2021
S08,Usual care,47,130,18,70,2022
S08,Drug D,38,131,18,70,2022
S09,"{LONG_A}",19,85,12,57,2023
S09,"{LONG_B}",24,86,12,57,2023
S09,Usual care,31,84,12,57,2023
"""

THREE = """study,treatment,event,n
T1,Placebo,30,100
T1,Aspirin,22,100
T2,Placebo,41,120
T2,Aspirin,30,118
T3,Placebo,18,80
T3,Warfarin,15,82
T4,Placebo,55,150
T4,Warfarin,44,149
T5,Aspirin,25,90
T5,Warfarin,14,92
"""

# The highest trial risk level (S5) is chosen so that the axis ends on the -0.5 tick, and the
# largest dose so that its axis ends on the 1000 tick: the tick label then needs half its width
# beyond the panel (#92, #103).
TICK_ARMS = """study,treatment,event,n,dose
S1,Usual care,120,1000,100
S1,Drug A,100,1000,100
S2,Usual care,180,1000,300
S2,Drug A,150,1000,300
S3,Usual care,240,1000,500
S3,Drug B,205,1000,500
S4,Usual care,300,1000,700
S4,Drug B,262,1000,700
S5,Usual care,375,1000,958
S5,Drug A,345,1000,958
S6,Drug A,210,1000,400
S6,Drug B,222,1000,400
"""


def _raster_issues(png: Path) -> list[str]:
    """The manuscript raster rule (figure_qc.py) on one PNG."""
    figure_qc = _load(REPO / "ma-publication-quality" / "scripts" / "figure_qc.py")
    return figure_qc.check_png(png, 7.2, 300)["issues"]


def _nmakit(tmp_path: Path, csv_text: str, style: str = "lancet", extra: str = "") -> dict:
    data = tmp_path / "arms.csv"
    data.write_text(csv_text, encoding="utf-8")
    out = tmp_path / f"out_{style}"
    code = f"""
      source("{NMAKIT}")
      r <- nma_run("{data}", outdir = "{out}", style = "{style}", sm = "OR", nsim = 200, loo = FALSE,
                   cache = FALSE, extras = character(0), formats = "png", dpi = 300, verbose = FALSE)
      {extra}
    """
    proc = subprocess.run([RSCRIPT, "-e", code], capture_output=True, text=True, timeout=240)
    assert proc.returncode == 0, proc.stderr[-2000:]
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    return {"out": out, "summary": summary, "qc": {q["figure"]: q for q in summary["figure_qc"]},
            "stdout": proc.stdout}


@needs_nmakit
def test_nmakit_long_treatment_labels_fit_network_and_forest(tmp_path):
    """#106: the network graph lost the last lines of a five-line label and the forest plot printed
    the direct-studies count over a long treatment name; both figures passed QC."""
    extra = f"""
      fit <- r$fit; cfg <- r$cfg; font <- r$figures$font
      # the same network drawn with margins that cannot hold the labels must be reported as clipped
      sp <- fig_network(fit$net, cfg, font, scale = 0.25)
      chk <- nma_qc_figure(.render_preview(sp, cfg, font), cfg)
      cat("SMALL_MARGIN_CLIPPED", chk$clipped_edges, chk$pass, "\\n")
    """
    run = _nmakit(tmp_path, LONG_ARMS, extra=extra)
    qc = run["qc"]
    assert qc["fig1_network"]["pass"] and qc["fig3_forest"]["pass"]
    assert qc["fig1_network"]["clipped_edges"] == "" and qc["fig3_forest"]["clipped_edges"] == ""
    # a two-line name keeps the forest inside the journal width (it was 7.64 in with the overlap)
    assert qc["fig3_forest"]["width_in"] <= 7.25
    # five label lines of 12 pt need a taller canvas than the fixed 0.4 in margins gave (4.88 in)
    assert qc["fig1_network"]["height_in"] > 6
    for name in ("fig1_network", "fig3_forest"):
        assert _raster_issues(run["out"] / "figures" / f"{name}.png") == []
    small = next(line for line in run["stdout"].splitlines() if line.startswith("SMALL_MARGIN_CLIPPED")).split()
    assert len(small) == 3 and small[2] == "FALSE", f"content outside the canvas was not reported: {small}"


@needs_nmakit
def test_nmakit_league_legend_fits_three_treatment_table(tmp_path):
    """#93: under a three-treatment league table the legend ran off the canvas ("Direct estimate
    (row vs col") and nmakit reported PASS; the manuscript raster rule failed the same PNG."""
    run = _nmakit(tmp_path, THREE)
    league = run["qc"]["fig2_league"]
    assert league["pass"] and league["clipped_edges"] == ""
    assert league["iteration"] == 1, "the legend should fit without enlarging the canvas"
    assert _raster_issues(run["out"] / "figures" / "fig2_league.png") == []


@needs_nmakit
@pytest.mark.parametrize("style,numbers", [("lancet", False), ("bmj", False), ("heat", True)])
def test_nmakit_network_legend_names_only_what_is_drawn(tmp_path, style, numbers):
    """#104: the legend said "edge width and numbers" and "shaded areas mark multi-arm trials" in
    the Lancet and BMJ styles, which draw neither."""
    run = _nmakit(tmp_path, LONG_ARMS, style=style)
    report = (run["out"] / "report.md").read_text(encoding="utf-8")
    legend = next(line for line in report.splitlines() if line.startswith("**fig1_network**"))
    assert run["summary"]["geometry"]["n_multiarm"] == 1
    assert ("numbers" in legend) is numbers
    assert ("shaded areas mark multi-arm trials" in legend) is numbers
    assert "edge width" in legend


def _exchangeability(tmp_path: Path, csv_text: str) -> Path:
    data = tmp_path / "arms.csv"
    data.write_text(csv_text, encoding="utf-8")
    work = tmp_path / "06_analysis"
    work.mkdir()
    proc = subprocess.run([RSCRIPT, str(NMA_17), str(data)], cwd=work, capture_output=True, text=True, timeout=240,
                          env={**os.environ, "NMA_EXCH_ARMBASED": "0"})
    assert proc.returncode == 0, proc.stderr[-2000:]
    return work / "figures"


@needs_exch
def test_exchangeability_legends_hold_long_treatment_names(tmp_path):
    """#107: with two long treatment names the bottom legend of the L'Abbe panel and of the arms
    panel was wider than the 7.2 in canvas and was cut on both sides."""
    figures = _exchangeability(tmp_path, LONG_ARMS)
    for name in ("exchangeability_labbe.png", "exchangeability_arms.png", "exchangeability_baseline.png",
                 "exchangeability_models.png"):
        assert _raster_issues(figures / name) == [], name


@needs_exch
def test_exchangeability_baseline_right_edge_tick_is_not_cut(tmp_path):
    """#103: a tick at the right end of the baseline axis had its label cut by the canvas."""
    figures = _exchangeability(tmp_path, TICK_ARMS)
    assert _raster_issues(figures / "exchangeability_baseline.png") == []


@needs_exch
def test_exchangeability_arms_facet_ticks_are_not_cut(tmp_path):
    """#92: in the arms panel the last tick of the right-hand facet was cut by the canvas and the
    last tick of one facet ran into the first tick of the next."""
    figures = _exchangeability(tmp_path, TICK_ARMS)
    assert _raster_issues(figures / "exchangeability_arms.png") == []


def test_traceability_table_gives_the_source_column_room(tmp_path):
    """#96: four equal columns were narrower than `04_fulltext/fulltext_decisions.csv`, which then
    ran out of its cell and past the text block in the Typst PDF of a build that passed."""
    trace = _load(REPO / "ma-manuscript-quarto" / "scripts" / "insert_traceability_table.py")
    table, _ = trace.build_table(tmp_path, "round-01", "final_decision")
    rule = next(line for line in table.splitlines() if line.startswith("| ---"))
    dashes = [len(cell.strip()) for cell in rule.strip("|").split("|")]
    # Pandoc takes relative widths from the dashes only when a line is longer than 72 characters
    assert len(rule) > 72
    assert dashes[3] / sum(dashes) >= 0.4

    pandoc, typst = shutil.which("pandoc"), shutil.which("typst")
    if not (pandoc and typst):
        return
    md = tmp_path / "t.md"
    md.write_text("Body text. " * 40 + "\n\n" + table + "\n", encoding="utf-8")
    typ = tmp_path / "t.typ"
    subprocess.run([pandoc, str(md), "-t", "typst", "-s", "-o", str(typ)], check=True)
    if "%" not in typ.read_text(encoding="utf-8").split("#table(")[1][:200]:
        return  # this pandoc does not write column widths for Typst
    subprocess.run([typst, "compile", str(typ), str(tmp_path / "t.pdf")], check=True)
    audit = _load(REPO / "ma-publication-quality" / "scripts" / "pdf_layout_audit.py").audit(tmp_path / "t.pdf")
    assert audit["status"] == "PASS" and audit["warn"] == 0, audit["pages"]
