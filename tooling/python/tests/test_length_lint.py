"""Tests for the manuscript length linter and the benchmark builder."""

from __future__ import annotations

import importlib.util
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[3] / "ma-manuscript-quarto" / "scripts"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ll = _load("length_lint")
blb = _load("build_length_benchmark")

ABSTRACT = """# Abstract {.unnumbered}

**Objective** One two three four five.

**Results** Six seven eight nine ten.[@a2020]

::: {.callout-note}

## What is already known on this topic

- Alpha beta gamma.

## What this study adds

- Delta epsilon zeta eta.
:::
"""

INTRO = """# Introduction

Word word word word word word word word word word.[@x2020; @y2021]

Second paragraph has five words (@fig-network).
"""

DISCUSSION = """# Discussion

## Principal findings

Ten words here in this principal findings paragraph of text.

## Conclusions

Short conclusion of six words.

# Statements {.unnumbered}

## Contributors

These contributor words must not be counted at all.
"""


@pytest.fixture
def manuscript(tmp_path: Path) -> Path:
    (tmp_path / "00_abstract.qmd").write_text(ABSTRACT)
    (tmp_path / "01_introduction.qmd").write_text(INTRO)
    (tmp_path / "04_discussion.qmd").write_text(DISCUSSION)
    (tmp_path / "index.qmd").write_text("# Should be skipped\n\nlots of words here that do not count\n")
    return tmp_path


def _files(d: Path) -> list[Path]:
    return sorted(p for p in d.glob("*.qmd") if p.name not in ll.SKIP_FILES)


def test_parse_counts_like_published(manuscript: Path) -> None:
    m = ll.parse(_files(manuscript))
    assert m["abstract"] == 10                       # bold run-in headings and citations removed
    assert m["box"] == 7                             # bullets only, headings excluded, closing ::: handled
    assert m["paragraphs"]["Introduction"] == [10, 7]  # citation group removed; @fig-x counts as "fig X"
    assert m["paragraphs"]["Discussion"] == [10, 5]    # back matter (Statements/Contributors) excluded


def _bench(**over) -> dict:
    sec = {"words": [10, 20], "paragraphs": [2, 3], "median_paragraph": [5, 10],
           "shortest_paragraph": 4, "longest_paragraph": 12}
    s = {"abstract": [8, 12], "box": [5, 9], "Introduction": dict(sec), "Discussion": dict(sec), "main_text": [20, 40]}
    s.update(over)
    return {"label": "test", "summary": s, "papers": [{"name": "A", "pmcid": "PMC1"}]}


def test_verdicts(manuscript: Path) -> None:
    rows = ll.lint(ll.parse(_files(manuscript)), _bench(), 0.10)
    st = {r["item"]: r["status"] for r in rows}
    assert st["Introduction words"] == "PASS"
    assert st["Main text words (Introduction to Discussion)"] == "PASS"   # 17 + 15 = 32, inside [20, 40]
    rows = ll.lint(ll.parse(_files(manuscript)), _bench(main_text=[100, 200]), 0.10)
    assert {r["item"]: r["status"] for r in rows}["Main text words (Introduction to Discussion)"] == "FAIL"


def test_tolerance_band_is_warn() -> None:
    assert ll.verdict(95, 100, 200, 0.10, hard=True) == "WARN"
    assert ll.verdict(85, 100, 200, 0.10, hard=True) == "FAIL"
    assert ll.verdict(85, 100, 200, 0.10, hard=False) == "WARN"
    assert ll.verdict(150, 100, 200, 0.10, hard=True) == "PASS"


def test_long_paragraph_flagged(tmp_path: Path) -> None:
    (tmp_path / "01_introduction.qmd").write_text("# Introduction\n\n" + "word " * 50 + "\n")
    rows = ll.lint(ll.parse(_files(tmp_path)), _bench(), 0.10)
    assert any("longer than any published" in r["note"] for r in rows)


def test_builder_counts_jats() -> None:
    xml = """<article><front><article-meta><abstract>
      <sec><title>Objective</title><p>One two three.</p></sec></abstract></article-meta></front>
      <body>
        <sec><title>Introduction</title><p>Alpha beta<xref ref-type="bibr">1</xref>,<xref ref-type="bibr">2</xref> gamma.</p></sec>
        <sec><title>Methods</title><sec><title>Search</title><p>Four words are here.</p></sec>
          <table-wrap><table><tr><td>not counted</td></tr></table></table-wrap></sec>
        <sec><title>Discussion</title><p>Five words in this paragraph.</p>
          <boxed-text><list><list-item><p>Box words two three.</p></list-item></list></boxed-text></sec>
      </body></article>"""
    c = blb.count_article(ET.fromstring(xml))
    assert c["abstract"] == 3
    assert c["paragraphs"]["Introduction"] == [3]       # citation markers and separators removed
    assert c["paragraphs"]["Methods"] == [4]            # nested sections, tables excluded
    assert c["paragraphs"]["Discussion"] == [5]         # box excluded from the section
    assert c["box"] == 4


def test_shipped_benchmark_is_consistent() -> None:
    b = json.loads((SCRIPTS.parent / "references" / "length-benchmarks" / "bmj_nma.json").read_text())
    s = b["summary"]
    totals = [sum(sum(v) for v in p["paragraphs"].values()) for p in b["papers"]]
    assert s["main_text"] == [min(totals), max(totals)]
    for sec in ("Introduction", "Methods", "Results", "Discussion"):
        assert s[sec]["words"][0] <= s[sec]["words"][1]
