# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Build a manuscript-length benchmark from published open-access articles.

Downloads the JATS XML of each article from the PMC Open Access bucket on AWS
(https://pmc-oa-opendata.s3.amazonaws.com/<PMCID>.<v>/<PMCID>.<v>.xml), or reads
local XML files, and counts words the same way `length_lint.py` counts the draft:

- one paragraph = one <p> element; words = whitespace-separated tokens
- citation markers (<xref ref-type="bibr">, with the commas/dashes between them),
  headings, tables, figures, legends, formulas, reference lists and back matter
  (contributors, funding, competing interests, data sharing...) are removed
- the summary box ("What is already known / What this study adds", <boxed-text>)
  is counted separately and taken out of the section that holds it

Only counts are stored; no article text is written, so the benchmark JSON can be
committed whatever the article licence.

Usage:
  uv run ma-manuscript-quarto/scripts/build_length_benchmark.py \
      --article Karlsson2024=PMC11409395 --article Yao2024=PMC10823535 \
      --label "BMJ network meta-analyses" --journal BMJ --design nma \
      --out ma-manuscript-quarto/references/length-benchmarks/bmj_nma.json
  # offline: --xml-dir <dir with PMCxxxx.xml files>
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

S3 = "https://pmc-oa-opendata.s3.amazonaws.com/{id}.{v}/{id}.{v}.xml"
SKIP = {"table-wrap", "fig", "label", "title", "ref-list", "table", "caption", "disp-formula",
        "supplementary-material", "boxed-text", "fn-group"}
BLOCK = {"p", "sec", "list-item", "list"}
SECTION_KEYS = [("Introduction", ("intro", "background")), ("Methods", ("method", "material")),
                ("Results", ("result",)), ("Discussion", ("discussion", "conclusion", "comment"))]


def text_of(node: ET.Element) -> str:
    """Plain text of a node with citations, headings, tables and figures removed."""
    out: list[str] = []

    def rec(n: ET.Element, top: bool = False) -> None:
        if n.tag not in SKIP or top:
            if n.tag == "xref" and n.get("ref-type") == "bibr":
                out.append("\x00")
            else:
                if n.tag in BLOCK:
                    out.append(" ")
                if n.text:
                    out.append(n.text)
                for c in n:
                    rec(c)
                if n.tag in BLOCK:
                    out.append(" ")
        if not top and n.tail:
            out.append(n.tail)

    rec(node, top=True)
    s = "".join(out)
    return re.sub(r"\x00(?:[\s,\-–—]*\x00)*", "", s)


def words(s: str) -> int:
    return len(s.split())


def section_of(title: str) -> str | None:
    t = title.strip().lower()
    for name, keys in SECTION_KEYS:
        if t.startswith(keys):
            return name
    return None


def paragraphs(sec: ET.Element) -> list[int]:
    out: list[int] = []
    for c in sec:
        if c.tag == "p":
            w = words(text_of(c))
            if w:
                out.append(w)
        elif c.tag == "sec":
            out.extend(paragraphs(c))
    return out


def count_article(root: ET.Element) -> dict:
    ab = root.find("front/article-meta/abstract")
    if ab is None:
        ab = root.find(".//abstract")
    abstract = words(" ".join(text_of(s) for s in ab.findall("sec"))) if ab is not None and ab.findall("sec") \
        else (words(text_of(ab)) if ab is not None else 0)
    boxes = list(root.iter("boxed-text"))
    box = sum(words(" ".join(" ".join(li.itertext()) for li in b.iter("list-item"))) for b in boxes)
    sections: dict[str, list[int]] = {k: [] for k, _ in SECTION_KEYS}
    body = root.find("body")
    for s in body.findall("sec") if body is not None else []:
        t = s.find("title")
        name = section_of(t.text if t is not None and t.text else "")
        if name:
            sections[name].extend(paragraphs(s))
    return {"abstract": abstract, "box": box, "paragraphs": sections,
            "tables": len(list(body.iter("table-wrap"))) if body is not None else 0,
            "figures": len([f for f in (body.iter("fig") if body is not None else []) if f.find("caption") is not None])}


def fetch(pmcid: str) -> ET.Element:
    last = None
    for v in (1, 2, 3, 4):
        try:
            with urllib.request.urlopen(S3.format(id=pmcid, v=v), timeout=60) as r:
                return ET.fromstring(r.read())
        except Exception as e:  # noqa: BLE001 - try the next version
            last = e
    raise RuntimeError(f"{pmcid}: no JATS XML in the PMC OA bucket ({last})")


def summarise(papers: list[dict]) -> dict:
    """Ranges across papers: section totals, paragraph counts, median paragraph length, longest paragraph."""
    import statistics as st
    rng = lambda xs: [min(xs), max(xs)]  # noqa: E731
    out: dict = {"abstract": rng([p["abstract"] for p in papers])}
    boxes = [p["box"] for p in papers if p["box"]]
    if boxes:
        out["box"] = rng(boxes)
    for sec, _ in SECTION_KEYS:
        ps = [p["paragraphs"][sec] for p in papers if p["paragraphs"][sec]]
        if ps:
            out[sec] = {"words": rng([sum(x) for x in ps]), "paragraphs": rng([len(x) for x in ps]),
                        "median_paragraph": rng([st.median(x) for x in ps]),
                        "shortest_paragraph": min(min(x) for x in ps), "longest_paragraph": max(max(x) for x in ps)}
    out["main_text"] = rng([sum(sum(v) for v in p["paragraphs"].values()) for p in papers])
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--article", action="append", required=True, help="NAME=PMCID (repeat)")
    ap.add_argument("--xml-dir", type=Path, help="read <PMCID>.xml from here instead of downloading")
    ap.add_argument("--label", required=True)
    ap.add_argument("--journal", default="")
    ap.add_argument("--design", default="", help="e.g. nma, pairwise")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    papers = []
    for item in a.article:
        name, _, pmcid = item.partition("=")
        if not pmcid:
            print(f"--article must be NAME=PMCID, got {item}", file=sys.stderr)
            return 2
        root = ET.parse(a.xml_dir / f"{pmcid}.xml").getroot() if a.xml_dir else fetch(pmcid)
        papers.append({"name": name, "pmcid": pmcid, **count_article(root)})
        print(f"{name}: main text {sum(sum(v) for v in papers[-1]['paragraphs'].values())} words")
    bench = {"label": a.label, "journal": a.journal, "design": a.design, "built": date.today().isoformat(),
             "counting": "whitespace tokens per <p>; citations, headings, tables, figures, legends and back matter "
                         "removed; summary box counted separately",
             "summary": summarise(papers), "papers": papers}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(bench, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
