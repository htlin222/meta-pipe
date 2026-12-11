#!/usr/bin/env python3
"""Find unresolved Quarto cross-references in a rendered manuscript (PDF, HTML or DOCX).

When Pandoc cannot attach a label (for example a ``: Caption {#tbl-x}`` line placed after
the table's footnote paragraph instead of directly after the table), the label is never
defined and every ``@tbl-x`` renders literally as ``?@tbl-x``. The render still succeeds,
so this check reads the rendered file itself (#118).

Usage:
  uv run --project tooling/python ma-manuscript-quarto/scripts/rendered_crossrefs.py \
      projects/<p>/07_manuscript/_manuscript/index.pdf [index.html index.docx ...]
Exit code 0 = none found, 1 = unresolved references found, 2 = unreadable file.
"""

from __future__ import annotations

import argparse
import html
import re
import sys
import zipfile
from pathlib import Path

# Quarto cross-reference prefixes (figures, tables, sections, equations, listings, theorems...)
PREFIXES = "fig|tbl|sec|eq|lst|thm|lem|cor|prp|cnj|def|exm|exr|sol|rem|suppfig|supptbl"
UNRESOLVED_RE = re.compile(rf"\?@(?:{PREFIXES})-[A-Za-z0-9_-]*[A-Za-z0-9]")


def rendered_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        import pdfplumber

        with pdfplumber.open(path) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)
    if suffix == ".docx":
        with zipfile.ZipFile(path) as archive:
            xml = "".join(archive.read(name).decode("utf-8", "replace") for name in archive.namelist()
                          if name.startswith("word/") and name.endswith(".xml"))
        # Word splits text into runs; join the runs before searching
        return html.unescape(re.sub(r"<[^>]+>", "", xml))
    text = path.read_text(encoding="utf-8", errors="replace")
    return html.unescape(re.sub(r"<[^>]+>", "", text))


def unresolved_in_text(text: str) -> list[str]:
    """Distinct unresolved references, in order of first appearance."""
    return list(dict.fromkeys(UNRESOLVED_RE.findall(text)))


def unresolved_crossrefs(path: Path) -> list[str]:
    return unresolved_in_text(rendered_text(path))


def describe(path: Path, refs: list[str]) -> str:
    return (f"{path.name}: {len(refs)} unresolved cross-reference(s): {', '.join(refs)}. "
            "The label is not defined in the rendered document: put each ': Caption {#tbl-...}' line "
            "directly after its table (before any footnote paragraph), check the label spelling, "
            "then re-render. lint_qmd.py rule L018 finds and fixes detached table captions.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="+", type=Path, help="Rendered PDF, HTML or DOCX files")
    args = parser.parse_args(argv)
    status = 0
    for path in args.files:
        try:
            refs = unresolved_crossrefs(path)
        except Exception as exc:  # unreadable output is reported, not raised
            print(f"ERROR {path}: cannot read rendered output ({exc})", file=sys.stderr)
            return 2
        if refs:
            print(f"FAIL {describe(path, refs)}")
            status = 1
        else:
            print(f"PASS {path.name}: no unresolved cross-references")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
