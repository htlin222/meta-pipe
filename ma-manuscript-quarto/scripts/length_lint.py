# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Length linter: compare a Quarto manuscript with published articles, section by section and paragraph by paragraph.

Counts words exactly as `build_length_benchmark.py` counts the published articles
(whitespace tokens; citations, headings, tables, figures and back matter removed;
summary box separate) and checks, against the benchmark ranges:

- section totals (Abstract, Introduction, Methods, Results, Discussion) and the main text
- number of paragraphs per section, median paragraph length per section
- single paragraphs longer than the longest, or shorter than the shortest, published paragraph
- the summary box ("What is already known / What this study adds")

Verdicts: PASS (inside the published range), WARN (outside the range but within
--tolerance, default 10%, or a paragraph-shape issue), FAIL (section or main-text
total beyond the tolerance). Exit code 1 on any FAIL (or any WARN with --strict).

Sections are found by first-level headings in the .qmd files of the manuscript
directory (index.qmd, figures.qmd and tables.qmd are skipped). Files they include with
`{{< include ... >}}` (the _generated/*.md analysis paragraphs) are counted as part of them. Discussion stops at
back-matter headings (Contributors, Funding, Competing interests, Statements...).

Usage:
  uv run ma-manuscript-quarto/scripts/length_lint.py --dir projects/<p>/07_manuscript \
      [--benchmark ma-manuscript-quarto/references/length-benchmarks/bmj_nma.json] \
      [--tolerance 0.10] [--strict] [--json out.json] [--out-md out.md]
"""
from __future__ import annotations

import argparse
import json
import re
import statistics as st
import sys
from pathlib import Path

DEFAULT_BENCH = Path(__file__).resolve().parent.parent / "references" / "length-benchmarks" / "bmj_nma.json"
SECTIONS = ("Introduction", "Methods", "Results", "Discussion")
SKIP_FILES = {"index.qmd", "figures.qmd", "tables.qmd", "_quarto.yml"}
BACK_MATTER = re.compile(r"^(statements?|contributors?|funding|competing|conflicts?|ethic|data (sharing|availability)|"
                         r"transparency|dissemination|provenance|acknowledg|author contributions|references)", re.I)
BOX = re.compile(r"^(what is already known|what this study adds|key (messages|points)|summary box)", re.I)


def section_name(title: str) -> str | None:
    t = title.strip().lower()
    for name, keys in (("Abstract", ("abstract",)), ("Introduction", ("intro", "background")),
                       ("Methods", ("method",)), ("Results", ("result",)), ("Discussion", ("discussion",))):
        if t.startswith(keys):
            return name
    return None


def clean(text: str) -> str:
    """Markdown paragraph -> plain text counted like the published JATS."""
    t = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    t = re.sub(r"\[[^\]]*@[\w:-]+[^\]]*\]", " ", t)                 # [@a; @b] citation groups
    t = re.sub(r"@(fig|tbl|sec|eq)-[\w-]+", r"\1 X", t)           # cross-refs render as "Fig 3" (2 tokens)
    t = re.sub(r"\{[^}]*\}", " ", t)                                # attributes {#id .class}
    t = re.sub(r"^\s*([-*+]|\d+\.)\s+", "", t, flags=re.M)          # list markers
    return t


def heading_title(line: str) -> str:
    return re.sub(r"\{.*\}\s*$", "", line.lstrip("#")).strip()


INCLUDE = re.compile(r"^[ \t]*\{\{<\s*include\s+(\S+)\s*>\}\}[ \t]*$", re.M)


def read_with_includes(path: Path, depth: int = 0) -> str:
    """Text of a section file with each `{{< include file >}}` replaced by that file's text.

    The scaffold's Methods and Results include _generated/*.md, the paragraphs the analysis
    scripts write. Skipping the include line left those words out of every count.
    """
    if depth > 5:
        raise ValueError(f"includes nested deeper than 5 levels at {path}")
    text = path.read_text(encoding="utf-8")

    def expand(match: re.Match) -> str:
        target = path.parent / match.group(1).strip("\"'")
        if not target.is_file():
            raise FileNotFoundError(f"{path.name} includes {match.group(1)}, which does not exist")
        return "\n\n" + read_with_includes(target, depth + 1) + "\n\n"

    return INCLUDE.sub(expand, text)


def parse(files: list[Path]) -> dict:
    """Return {section: [paragraph word counts]} plus abstract and box word counts."""
    paras: dict[str, list[int]] = {s: [] for s in SECTIONS}
    first: dict[str, list[str]] = {s: [] for s in SECTIONS}
    abstract = box = 0
    for f in files:
        sec = None
        in_box = in_back = in_code = False
        for block in re.split(r"\n\s*\n", read_with_includes(f)):
            lines = [ln for ln in block.strip().splitlines()]
            if not lines:
                continue
            body: list[str] = []
            close_box = False   # a ':::' closing the box applies after this block's text is counted
            for ln in lines:
                s = ln.strip()
                if s.startswith("```"):
                    in_code = not in_code
                    continue
                if in_code:
                    continue
                if s.startswith("# "):
                    sec = section_name(heading_title(s)); in_box = in_back = False
                    continue
                if s.startswith("#"):
                    title = heading_title(s)
                    in_box = bool(BOX.match(title))
                    if BACK_MATTER.match(title):
                        in_back = True
                    elif not in_box:
                        in_back = False
                    continue
                if s.startswith((":::", "{{<", "|", "![", "<!--")) or not s:
                    if s == ":::" and in_box:
                        close_box = True
                    continue
                body.append(ln)
            counted_in_box = in_box
            if close_box:
                in_box = False
            if not body or sec is None or in_back:
                continue
            text = "\n".join(body)
            if counted_in_box:
                box += len(clean(text).split())
                continue
            if sec == "Abstract":
                abstract += len(re.sub(r"\*\*[^*]+\*\*", " ", clean(text)).split())   # drop bold run-in headings
                continue
            n = len(clean(text).split())
            if n:
                paras[sec].append(n)
                first[sec].append(" ".join(clean(text).split()[:8]))
    return {"paragraphs": paras, "first_words": first, "abstract": abstract, "box": box}


def yaml_abstract(index: Path) -> str:
    """The `abstract:` of index.qmd's front matter (plain, quoted or a `|` / `>` block), or "".

    Quarto prints it in the title block. The scaffold's index.qmd has the key, and an abstract
    written there was not counted: the Abstract row was missing and nothing said so.
    """
    if not index.is_file():
        return ""
    lines = index.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        return ""
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() in ("---", "..."))
    except StopIteration:
        return ""
    front = lines[1:end]
    for i, line in enumerate(front):
        m = re.match(r"abstract:\s*(.*)$", line)
        if not m:
            continue
        value = m.group(1).strip()
        if value and not re.fullmatch(r"[|>][+-]?\d*", value):
            return value.strip("\"'")
        block = []
        for nxt in front[i + 1:]:
            if nxt.strip() and not nxt.startswith((" ", "\t")):
                break
            block.append(nxt.strip())
        return "\n".join(block)
    return ""


def verdict(x: float, lo: float, hi: float, tol: float, hard: bool) -> str:
    if lo <= x <= hi:
        return "PASS"
    inside_tol = lo * (1 - tol) <= x <= hi * (1 + tol)
    return "WARN" if (inside_tol or not hard) else "FAIL"


def lint(m: dict, bench: dict, tol: float) -> list[dict]:
    S = bench["summary"]; rows: list[dict] = []

    def add(item, value, rng, hard, note=""):
        rows.append({"item": item, "value": value, "published": rng,
                     "status": verdict(value, rng[0], rng[1], tol, hard), "note": note})

    if "abstract" in S:
        if m["abstract"]:
            add("Abstract words (headings excluded)", m["abstract"], S["abstract"], True)
        else:
            # No abstract used to mean no row at all: a manuscript without one passed.
            rows.append({"item": "Abstract words (headings excluded)", "value": 0, "published": S["abstract"], "status": "FAIL",
                         "note": "no abstract found: write it under a first-level 'Abstract' heading or as `abstract:` in index.qmd"})
    if "box" in S:
        if m["box"]:
            add("Summary box words", m["box"], S["box"], False)
        else:
            rows.append({"item": "Summary box words", "value": 0, "published": S["box"], "status": "WARN",
                         "note": "no 'What is already known / What this study adds' box found"})
    main = 0
    for sec in SECTIONS:
        p = m["paragraphs"][sec]; b = S.get(sec)
        if not b:
            continue
        if not p:
            rows.append({"item": f"{sec} words", "value": 0, "published": b["words"], "status": "FAIL", "note": "section not found"})
            continue
        main += sum(p)
        add(f"{sec} words", sum(p), b["words"], True)
        add(f"{sec} paragraphs", len(p), b["paragraphs"], False)
        add(f"{sec} median words per paragraph", st.median(p), b["median_paragraph"], False)
        for i, n in enumerate(p):
            if n > b["longest_paragraph"] * (1 + tol):
                rows.append({"item": f"{sec} paragraph {i + 1}", "value": n, "published": [b["shortest_paragraph"], b["longest_paragraph"]],
                             "status": "WARN", "note": f"longer than any published {sec} paragraph: split it ('{m['first_words'][sec][i]}...')"})
            elif n < b["shortest_paragraph"] * (1 - tol):
                rows.append({"item": f"{sec} paragraph {i + 1}", "value": n, "published": [b["shortest_paragraph"], b["longest_paragraph"]],
                             "status": "WARN", "note": f"shorter than any published {sec} paragraph: merge or expand ('{m['first_words'][sec][i]}...')"})
    add("Main text words (Introduction to Discussion)", main, S["main_text"], True)
    return rows


def report(rows: list[dict], bench: dict) -> str:
    out = [f"# Length lint against {bench['label']} ({len(bench['papers'])} articles)", "",
           "| Item | Ours | Published range | Status | Note |", "|---|---|---|---|---|"]
    for r in rows:
        v = f"{r['value']:g}" if isinstance(r["value"], float) else r["value"]
        out.append(f"| {r['item']} | {v} | {r['published'][0]:g}-{r['published'][1]:g} | {r['status']} | {r['note']} |")
    n = {s: sum(r["status"] == s for r in rows) for s in ("PASS", "WARN", "FAIL")}
    out += ["", f"{n['PASS']} PASS, {n['WARN']} WARN, {n['FAIL']} FAIL. Benchmark articles: "
            + ", ".join(f"{p['name']} ({p['pmcid']})" for p in bench["papers"]) + "."]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", type=Path, required=True, help="manuscript directory with section .qmd files")
    ap.add_argument("--benchmark", type=Path, default=DEFAULT_BENCH)
    ap.add_argument("--tolerance", type=float, default=0.10)
    ap.add_argument("--strict", action="store_true", help="exit 1 on WARN as well as FAIL")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--out-md", type=Path)
    a = ap.parse_args()
    files = sorted(p for p in a.dir.glob("*.qmd") if p.name not in SKIP_FILES)
    if not files:
        print(f"no .qmd section files in {a.dir}", file=sys.stderr)
        return 2
    bench = json.loads(a.benchmark.read_text(encoding="utf-8"))
    try:
        m = parse(files)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    # the abstract of the title block (index.qmd front matter) is printed as well as an Abstract section
    m["abstract"] += len(re.sub(r"\*\*[^*]+\*\*", " ", clean(yaml_abstract(a.dir / "index.qmd"))).split())
    rows = lint(m, bench, a.tolerance)
    md = report(rows, bench)
    print(md)
    if a.out_md:
        a.out_md.write_text(md + "\n", encoding="utf-8")
    if a.json:
        a.json.write_text(json.dumps({"rows": rows, "paragraphs": m["paragraphs"], "abstract": m["abstract"],
                                      "box": m["box"]}, indent=1), encoding="utf-8")
    bad = any(r["status"] == "FAIL" for r in rows) or (a.strict and any(r["status"] == "WARN" for r in rows))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
