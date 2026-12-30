"""Regression tests for real-world NMA pipeline pitfalls caught in end-to-end runs.

Covers:
1. bib_subset_by_ids.py: TypeError crash on len(BibDatabase) and UTF-8 handling.
2. validate_nma_outputs.py: contrast-level treat1/treat2/comparator column detection.
3. metapipe::mp_bayes_nma() / nma_15_bayes_armlevel.R: combination treatment names
   containing '+', '-', '/', or spaces (gemtc ID sanitization + prefix parsing).
"""

from __future__ import annotations

import csv
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
BIB_SCRIPT = REPO / "ma-search-bibliography" / "scripts" / "bib_subset_by_ids.py"
VAL_SCRIPT = REPO / "ma-network-meta-analysis" / "scripts" / "validate_nma_outputs.py"
PKG = REPO / "packages" / "metapipe"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def test_bib_subset_by_ids_cli_and_utf8(tmp_path: Path):
    bib_in = tmp_path / "dedupe.bib"
    bib_in.write_text(
        "@article{Cheng2024,\n"
        "  author = {Cheng, Ying and Müller, Hans},\n"
        "  title = {ASTRUM-005 and ETER701 ≥ 3-year follow-up},\n"
        "  year = {2024}\n"
        "}\n\n"
        "@article{Excluded2023,\n"
        "  author = {Doe, Jane},\n"
        "  title = {Phase II trial},\n"
        "  year = {2023}\n"
        "}\n",
        encoding="utf-8",
    )
    csv_in = tmp_path / "decisions.csv"
    with csv_in.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["record_id", "final_decision"])
        w.writeheader()
        w.writerow({"record_id": "Cheng2024", "final_decision": "Include"})
        w.writerow({"record_id": "Excluded2023", "final_decision": "Exclude"})

    bib_out = tmp_path / "included.bib"
    res = subprocess.run(
        [
            sys.executable,
            str(BIB_SCRIPT),
            "--in-csv",
            str(csv_in),
            "--in-bib",
            str(bib_in),
            "--out-bib",
            str(bib_out),
            "--filter-column",
            "final_decision",
            "--filter-value",
            "Include",
        ],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    assert "Loaded 2 entries from BibTeX" in res.stdout
    assert "Matched 1 entries" in res.stdout
    out_text = bib_out.read_text(encoding="utf-8")
    assert "Cheng2024" in out_text
    assert "Excluded2023" not in out_text


def test_validate_nma_extracts_contrast_columns(tmp_path: Path):
    mod = _load_module("validate_nma_outputs", VAL_SCRIPT)
    ext = tmp_path / "extraction.csv"
    with ext.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["study_id", "treat1", "treat2", "TE", "seTE"])
        w.writeheader()
        w.writerow(
            {
                "study_id": "ASTRUM-005",
                "treat1": "Serplu+Chemo",
                "treat2": "Chemo",
                "TE": "-0.51",
                "seTE": "0.10",
            }
        )
        w.writerow(
            {
                "study_id": "CASPIAN",
                "treat1": "Durva+Chemo",
                "treat2": "Chemo",
                "TE": "-0.34",
                "seTE": "0.09",
            }
        )
    trts = mod.extract_treatments_from_extraction(ext)
    assert trts == {"Serplu+Chemo", "Durva+Chemo", "Chemo"}


def _has_r_pkgs(*pkgs: str) -> bool:
    if shutil.which("Rscript") is None:
        return False
    code = "q(status = !all(vapply(c(%s), requireNamespace, TRUE, quietly = TRUE)))" % ",".join(
        f'"{p}"' for p in pkgs
    )
    return subprocess.run(["Rscript", "-e", code], capture_output=True).returncode == 0


@pytest.mark.skipif(
    not _has_r_pkgs("gemtc", "rjags", "coda", "readr", "dplyr", "patchwork"),
    reason="R Bayesian NMA packages not installed",
)
def test_mp_bayes_nma_handles_plus_treatment_names(tmp_path: Path):
    rlib = tmp_path / "rlib"
    rlib.mkdir()
    inst = subprocess.run(
        ["R", "CMD", "INSTALL", "--no-test-load", "-l", str(rlib), str(PKG)],
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert inst.returncode == 0, inst.stdout[-1500:] + inst.stderr[-1500:]

    data_csv = tmp_path / "arms_plus.csv"
    with data_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["study", "treatment", "event", "n"])
        w.writeheader()
        for row in [
            ("T1", "Serplu+Chemo", 260, 389),
            ("T1", "Chemo", 110, 196),
            ("T2", "Durva+Chemo", 180, 268),
            ("T2", "Chemo", 155, 269),
            ("T3", "Benmel+Anlo+Chemo", 200, 246),
            ("T3", "Chemo", 145, 247),
        ]:
            w.writerow(dict(zip(["study", "treatment", "event", "n"], row)))

    code = f'''
    suppressMessages(library(metapipe, lib.loc = "{rlib}"))
    x <- mp_bayes_nma("{data_csv}", reference = "Chemo", n_adapt = 1000, n_iter = 20000,
                      thin = 5, nodesplit = FALSE, parallel = FALSE)
    stopifnot(setequal(x$or_vs_ref$treatment, c("Serplu+Chemo", "Durva+Chemo", "Benmel+Anlo+Chemo")))
    stopifnot(all(c("Serplu+Chemo", "Durva+Chemo", "Benmel+Anlo+Chemo", "Chemo") %in% x$sucra$treatment))
    mp_write(x, "{tmp_path}", "plus")
    figs <- mp_bayes_figures(x, "{tmp_path}", "plus")
    stopifnot(length(figs) >= 6)
    '''
    r = subprocess.run(["Rscript", "-e", code], capture_output=True, text=True, timeout=180)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
