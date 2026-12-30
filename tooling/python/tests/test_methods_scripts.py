"""Tests for the methods additions: AI-use log + RAISE disclosure, snippet collector,
and smoke runs of the R analysis scripts on fixtures (skipped without R / packages).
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
FIX = Path(__file__).parent / "fixtures" / "methods"
sys.path.insert(0, str(REPO / "tooling" / "python"))


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------------------- AI-use log


def test_record_use_appends_jsonl(tmp_path, monkeypatch):
    import llm_backend

    monkeypatch.setenv("MA_LLM_BACKEND", "cmd")
    monkeypatch.setenv("MA_LLM_CMD", "cat")
    monkeypatch.setenv("MA_LLM_MODEL", "test-model")
    llm_backend.record_use(tmp_path, "title/abstract screening, reviewer 2", 10, "a.csv")
    llm_backend.record_use(tmp_path, "title/abstract screening, reviewer 2", 5, "a.csv")
    lines = (tmp_path / "00_overview" / "ai_use_log.jsonl").read_text().splitlines()
    assert len(lines) == 2
    e = json.loads(lines[0])
    assert e["backend"] == "cmd" and e["model"] == "test-model" and e["n_records"] == 10
    assert set(e) == {"timestamp", "step", "backend", "model", "n_records", "output", "note"}


def _write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def test_ai_disclosure_tables_and_kappa(tmp_path, monkeypatch):
    mod = _load(REPO / "tooling" / "python" / "ai_disclosure.py", "ai_disclosure")
    proj = tmp_path / "projects" / "p"
    (proj / "00_overview").mkdir(parents=True)
    (proj / "00_overview" / "ai_use_log.jsonl").write_text(
        json.dumps({"timestamp": "2026-01-02T00:00:00+00:00", "step": "title/abstract screening, reviewer 2",
                    "backend": "claude", "model": "haiku", "n_records": 4}) + "\n"
    )
    # R1 and R2 disagree on one of four; "maybe" counts as keep, matching final
    _write_csv(proj / "03_screening" / "round-01" / "decisions.csv", [
        {"Reviewer1_Decision": "include", "Reviewer2_Decision": "include", "Final_Decision": "include"},
        {"Reviewer1_Decision": "exclude", "Reviewer2_Decision": "exclude", "Final_Decision": "exclude"},
        {"Reviewer1_Decision": "maybe", "Reviewer2_Decision": "include", "Final_Decision": "include"},
        {"Reviewer1_Decision": "exclude", "Reviewer2_Decision": "include", "Final_Decision": "exclude"},
    ])
    md, methods = mod.build(proj)
    assert "| title/abstract screening, reviewer 2 | claude | haiku | 1 | 4 |" in md
    assert "75.0%" in md  # 3/4 agreement on keep/drop
    assert "kappa 0.50" in methods
    assert "RAISE" in md and "RAISE" in methods


def test_ai_disclosure_ai_only_oversight(tmp_path):
    mod = _load(REPO / "tooling" / "python" / "ai_disclosure.py", "ai_disclosure")
    proj = tmp_path / "projects" / "p"
    proj.mkdir(parents=True)
    md, methods = mod.build(proj, oversight="none")
    assert "no human reviewer verified" in methods and "human reviewer made or verified" not in methods
    assert "no human verified" in md


def test_ai_disclosure_without_sources(tmp_path):
    mod = _load(REPO / "tooling" / "python" / "ai_disclosure.py", "ai_disclosure")
    proj = tmp_path / "projects" / "empty"
    proj.mkdir(parents=True)
    md, methods = mod.build(proj)
    assert "No AI-use log was found" in md
    assert "No dual-review decision files" in md


# --------------------------------------------------------------------------- snippet collector


def test_collect_snippets(tmp_path, monkeypatch):
    mod = _load(REPO / "ma-manuscript-quarto" / "scripts" / "collect_snippets.py", "collect_snippets")
    proj = tmp_path / "projects" / "p"
    sn = proj / "06_analysis" / "manuscript_snippets"
    sn.mkdir(parents=True)
    (sn / "dta_main_methods.md").write_text("DTA methods.")
    (sn / "dta_nma_sim_results.md").write_text("DTA-NMA results.")
    (sn / "robustness_main_results.md").write_text("Robust results.")
    (sn / "unrelated_note.md").write_text("ignored")
    fig = proj / "06_analysis" / "figures"
    fig.mkdir()
    (fig / "robustness_main.png").write_bytes(b"png")
    (fig / "tsa_main.png").write_bytes(b"png")
    ms = proj / "07_manuscript"
    ms.mkdir()
    (ms / "02_methods.qmd").write_text("{{< include _generated/methods_snippets.md >}}")

    n, missing = mod.write_generated(proj)
    gen = ms / "_generated"
    methods = (gen / "methods_snippets.md").read_text()
    results = (gen / "results_snippets.md").read_text()
    supp = (gen / "supplement_snippets.md").read_text()
    assert "### Diagnostic accuracy\n\nDTA methods." in methods
    # dta_nma must not be mistaken for dta, and ordering follows ANALYSES
    assert results.index("Robustness") < results.index("Network meta-analysis of test accuracy (sim)")
    assert "Supplementary Figure S1" in supp and "Supplementary Figure S2" in supp
    assert "ignored" not in methods + results
    assert "no snippets yet" in (gen / "ai_use_disclosure.md").read_text()
    assert set(missing) == {"results_snippets.md", "supplement_snippets.md"}


# --------------------------------------------------------------------------- R scripts

RSCRIPT = shutil.which("Rscript")


def _has_r_pkgs(*pkgs: str) -> bool:
    if not RSCRIPT:
        return False
    expr = "q(status = as.integer(!all(sapply(c(%s), requireNamespace, quietly = TRUE))))" % ",".join(
        f'"{p}"' for p in pkgs
    )
    return subprocess.run([RSCRIPT, "-e", expr], capture_output=True).returncode == 0


R_CASES = [
    # (script, fixture, packages, env, expected outputs)
    ("ma-meta-analysis/assets/r/10_robustness.R", "robustness_binary.csv",
     ("metafor", "ggplot2"), {"MA_MEASURE": "RR"},
     ["tables/robustness_t.csv", "figures/robustness_t.png",
      "manuscript_snippets/robustness_t_methods.md", "manuscript_snippets/robustness_t_results.md"]),
    ("ma-meta-analysis/assets/r/11_dose_response.R", "dose_response.csv",
     ("dosresmeta", "ggplot2"), {"DR_DOSE_LABEL": "Alcohol (g/day)"},
     ["tables/dose_response_t.csv", "figures/dose_response_t.png",
      "manuscript_snippets/dose_response_t_results.md"]),
    ("ma-network-meta-analysis/assets/r/nma_17_exchangeability.R", "nma_arms.csv",
     ("netmeta", "meta", "ggplot2"), {"NMA_REF_TREAT": "Diuretic", "NMA_EXCH_ARMBASED": "no"},
     ["tables/exchangeability_model_comparison.csv", "figures/exchangeability_arms.png",
      "manuscript_snippets/exchangeability_methods.md", "manuscript_snippets/exchangeability_results.md"]),
    ("ma-diagnostic-accuracy/assets/r/dta_01_bivariate.R", "dta.csv",
     ("lme4", "ellipse", "ggplot2"), {},
     ["tables/dta_pooled_t.csv", "tables/dta_per1000_t.csv", "manuscript_snippets/dta_t_results.md"]),
    ("ma-diagnostic-accuracy/assets/r/dta_02_nma_bayes.R", "dta_nma.csv",
     ("rjags", "coda", "ggplot2"), {},  # default DTA_ITER: 2,000 does not converge (Rhat 1.11) and now fails
     ["tables/dta_nma_t.csv", "tables/dta_nma_relative_t.csv", "figures/dta_nma_t.png",
      "manuscript_snippets/dta_nma_t_results.md"]),
]


@pytest.mark.parametrize("script,fixture,pkgs,env,outputs", R_CASES, ids=[c[0].split("/")[-1] for c in R_CASES])
def test_r_script_smoke(tmp_path, script, fixture, pkgs, env, outputs):
    if not _has_r_pkgs(*pkgs):
        pytest.skip(f"Rscript or R packages {pkgs} not available")
    res = subprocess.run(
        # nma_17 takes an optional modifier CSV as its 2nd argument, not a tag
        [RSCRIPT, str(REPO / script), str(FIX / fixture)] + ([] if "nma_17" in script else ["t"]),
        cwd=tmp_path, capture_output=True, text=True, timeout=600,
        env={**os.environ, **env},
    )
    assert res.returncode == 0, res.stderr[-2000:]
    for o in outputs:
        assert (tmp_path / o).exists(), f"missing {o}\n{res.stdout[-1500:]}\n{res.stderr[-1500:]}"
    for snip in (tmp_path / "manuscript_snippets").glob("*.md"):
        text = snip.read_text()
        assert "NA (" not in text and "  " not in text.replace("\n", " ").strip(), f"odd text in {snip.name}"
