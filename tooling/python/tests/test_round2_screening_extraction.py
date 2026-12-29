"""Round 2 fail-open fixes in screening and extraction.

Each test reproduces a run that finished and looked normal while the result was
wrong, not computed, or a gate did not block: issues #73, #87, #90, #101, #105.
No live LLM: the `cmd` backend runs a stub command.
"""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
PY = REPO / "tooling/python"
EXTRACTION = REPO / "ma-data-extraction/scripts"


def put(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def run(script: Path, *args, env=None, cwd=None):
    return subprocess.run(
        [sys.executable, str(script), *map(str, args)],
        capture_output=True, text=True, env={**os.environ, **(env or {})}, cwd=cwd,
    )


def bib(ids) -> str:
    return "".join(f"@article{{{r},\n  title = {{Report {r}}}\n}}\n" for r in ids)


# --- #73: the conflict resolver reads the corpus of the round it resolves ---------

DECISIONS = (
    "RecordID,Reviewer1_Decision,Reviewer2_Decision,Final_Decision,Final_Reason\n"
    "r1,include,include,,\n"
    "r2,exclude,exclude,,\n"
)


def resolver_project(tmp_path: Path) -> Path:
    proj = tmp_path / "projects" / "p"
    put(proj / "02_search/round-01/dedupe.bib", bib(["r1", "r2"]))
    put(proj / "03_screening/round-01/decisions.csv", DECISIONS)
    return proj


def resolve(tmp_path: Path, *args):
    return run(PY / "resolve_screening_conflicts.py", "--project", "p", *args,
               env={"MA_PIPE_ROOT": str(tmp_path)})


def test_resolver_uses_the_selected_rounds_corpus(tmp_path):
    proj = resolver_project(tmp_path)
    # A later round with a different corpus must not be picked up for round-01.
    put(proj / "02_search/round-03/dedupe.bib", bib(["other"]))
    done = resolve(tmp_path, "--round", "round-01")
    assert done.returncode == 0, done.stdout + done.stderr
    included = (proj / "03_screening/round-01/included.bib").read_text()
    assert "r1" in included and "other" not in included and "r2" not in included


def test_resolver_checks_the_corpus_before_rewriting_decisions(tmp_path):
    proj = resolver_project(tmp_path)
    (proj / "02_search/round-01/dedupe.bib").unlink()
    done = resolve(tmp_path, "--round", "round-01")
    assert done.returncode != 0
    assert "round-01" in done.stderr and "dedupe.bib" in done.stderr
    assert (proj / "03_screening/round-01/decisions.csv").read_text() == DECISIONS
