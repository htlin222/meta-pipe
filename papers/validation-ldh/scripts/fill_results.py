# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Fill the manuscript's result tokens from results/summary.json.

Tokens:   {{arms.metapipe.recall.p|pct1}}   path into summary.json, then a format
Formats:  raw, int, f2, f3, pct0, pct1, ci_pct1 ([lo, hi] -> "93.1-97.0%"), ci2, frac (dict x/n -> "x/n")
Includes: {{include:table1.md}}   a file next to summary.json (tables from make_tables.py)
Blocks:   <<IF name>> ... <<ELSE>> ... <<END>>   name in CONDITIONS below (prespecified, protocol 6)

Unresolved tokens become [[pending: path]]. With --strict the script fails if any remain,
so a manuscript with missing numbers cannot be built for submission.

  uv run scripts/fill_results.py --summary results/summary.json \
      --src manuscript/index.qmd --out manuscript/build/index.qmd [--strict]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path

TOKEN = re.compile(r"\{\{\s*([\w.\[\]]+)\s*(?:\|\s*(\w+))?\s*\}\}")
INCLUDE = re.compile(r"\{\{\s*include:([\w./-]+)\s*\}\}")
BLOCK = re.compile(r"<<IF (\w+)>>(.*?)(?:<<ELSE>>(.*?))?<<END>>", re.S)  # blocks must not be nested


def lookup(d, path: str):
    cur = d
    for part in path.split("."):
        if isinstance(cur, list):
            cur = cur[int(part)]
        elif isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            raise KeyError(path)
    return cur


def fmt(v, f: str | None) -> str:
    f = f or "raw"
    if f == "raw":
        return str(v)
    if f == "int":
        return f"{int(round(v))}"
    if f in ("f2", "f3"):
        return f"{v:.{f[1]}f}"
    if f in ("pct0", "pct1"):
        return f"{100 * v:.{f[3]}f}%"
    if f == "ci_pct1":
        return f"{100 * v[0]:.1f}–{100 * v[1]:.1f}%"
    if f == "ci2":
        return f"{v[0]:.2f}–{v[1]:.2f}"
    if f == "frac":
        return f"{v['x']}/{v['n']}"
    raise ValueError(f"unknown format {f}")


def conditions(s: dict) -> dict[str, bool]:
    """Prespecified interpretation thresholds (protocol section 6)."""
    c: dict[str, bool] = {}
    try:
        mp = s["arms"]["metapipe"]
        c["recall_met"] = mp["recall"]["cluster_boot"][0] >= 0.85
        c["agreement_met"] = mp["within_10pct"]["x"] >= 0.8 * s["n_reviews"]
        c["primary_met"] = c["recall_met"] and c["agreement_met"]
        c["workflow_better_recall"] = s["comparison"]["bare"]["recall_difference"]["lo"] > 0
        c["enforcement_better_recall"] = s["comparison"]["unenforced"]["recall_difference"]["lo"] > 0
    except (KeyError, TypeError):
        pass
    try:  # wording rules for descriptive gate statements (protocol 6.7)
        g_mp, g_un = s["arms"]["metapipe"]["gates"], s["arms"]["unenforced"]["gates"]
        c["gates_caught_errors"] = g_un["true_errors_unresolved"] > g_mp["true_errors_unresolved"]
        c["agent_self_corrects"] = g_mp["gate_failures"] > 0 and g_mp["gate_resolved"] >= 0.5 * g_mp["gate_failures"]
    except (KeyError, TypeError):
        pass
    return c


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--summary", required=True)
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args()
    p = Path(a.summary)
    s = json.loads(p.read_text()) if p.exists() else {}
    cond = conditions(s)
    text = Path(a.src).read_text()
    pending: list[str] = []

    def block(m: re.Match) -> str:
        name, yes, no = m.group(1), m.group(2), m.group(3) or ""
        if "<<IF" in yes or "<<IF" in no:
            raise SystemExit(f"nested <<IF>> inside <<IF {name}>>: blocks must not be nested")
        if name not in cond:
            pending.append(f"IF {name}")
            return f"[[pending: {name} — choose after scoring]]\n{yes}\n[[or]]\n{no}"
        return yes if cond[name] else no

    def token(m: re.Match) -> str:
        try:
            return fmt(lookup(s, m.group(1)), m.group(2))
        except (KeyError, IndexError, ValueError, TypeError):
            pending.append(m.group(1))
            return f"[[pending: {m.group(1)}]]"

    def include(m: re.Match) -> str:
        # next to summary.json first, then relative to the study's own results/ folder (for ../data/...)
        for f in (p.parent / m.group(1), Path(__file__).resolve().parent.parent / "results" / m.group(1)):
            if f.exists():
                return f.read_text().rstrip("\n")
        pending.append(f"include:{m.group(1)}")
        return f"[[pending: {m.group(1)}]]"

    text = TOKEN.sub(token, BLOCK.sub(block, INCLUDE.sub(include, text)))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    src_dir = Path(a.src).parent
    for extra in ("references.bib", "vancouver.csl", "_quarto.yml"):
        if (src_dir / extra).exists():
            shutil.copy(src_dir / extra, out.parent / extra)
    if (p.parent / "figures").is_dir():
        shutil.copytree(p.parent / "figures", out.parent / "figures", dirs_exist_ok=True)
    print(f"{len(set(pending))} unresolved token(s) -> {out}")
    if pending and a.strict:
        raise SystemExit("strict: unresolved tokens: " + ", ".join(sorted(set(pending))))


if __name__ == "__main__":
    main()
