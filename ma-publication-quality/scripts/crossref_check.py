#!/usr/bin/env python3
"""Check that figures and tables are referenced in manuscript files."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

LABEL_DEF_RE = re.compile(r"\{#((?:fig|tbl)-[A-Za-z0-9_-]+)\b")
LABEL_REF_RE = re.compile(r"@((?:fig|tbl)-[A-Za-z0-9_-]+)\b")


def collect_text(manuscript_dir: Path) -> str:
    parts = []
    for path in sorted(manuscript_dir.glob("*.qmd")):
        parts.append(path.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(parts)


def find_unreferenced(files: list[Path], manuscript_text_lower: str) -> list[str]:
    missing = []
    for path in sorted(files):
        name = path.name.lower()
        stem = path.stem.lower()
        if name not in manuscript_text_lower and stem not in manuscript_text_lower:
            missing.append(path.name)
    return missing


def check_quarto_labels(manuscript_text: str) -> tuple[list[str], list[str]]:
    """Return (unreferenced_labels, undefined_references) for Quarto fig/tbl IDs."""
    defined = set(LABEL_DEF_RE.findall(manuscript_text))
    referenced = set(LABEL_REF_RE.findall(manuscript_text))
    unreferenced = sorted(defined - referenced)
    undefined = sorted(referenced - defined)
    return unreferenced, undefined


def main() -> None:
    parser = argparse.ArgumentParser(description="Check figure/table references in manuscript.")
    parser.add_argument(
        "--root",
        default=None,
        help="Project root directory (derives 07_manuscript, 06_analysis/figures, 06_analysis/tables, 09_qa/crossref_report.md)",
    )
    parser.add_argument("--manuscript-dir", default=None, help="Manuscript directory")
    parser.add_argument("--figures-dir", default=None, help="Figures directory")
    parser.add_argument("--tables-dir", default=None, help="Tables directory")
    parser.add_argument("--out", default=None, help="Output report")
    args = parser.parse_args()

    if args.root is not None:
        root = Path(args.root)
        manuscript_dir = Path(args.manuscript_dir) if args.manuscript_dir else root / "07_manuscript"
        figures_dir = Path(args.figures_dir) if args.figures_dir else root / "06_analysis" / "figures"
        tables_dir = Path(args.tables_dir) if args.tables_dir else root / "06_analysis" / "tables"
        out_path = Path(args.out) if args.out else root / "09_qa" / "crossref_report.md"
    else:
        manuscript_dir = Path(args.manuscript_dir) if args.manuscript_dir else Path("07_manuscript")
        # If --manuscript-dir points inside a standard project (<proj>/07_manuscript), default sibling dirs cleanly
        if manuscript_dir.name == "07_manuscript" and manuscript_dir.parent != Path("."):
            proj = manuscript_dir.parent
            figures_dir = Path(args.figures_dir) if args.figures_dir else proj / "06_analysis" / "figures"
            tables_dir = Path(args.tables_dir) if args.tables_dir else proj / "06_analysis" / "tables"
            out_path = Path(args.out) if args.out else proj / "09_qa" / "crossref_report.md"
        else:
            figures_dir = Path(args.figures_dir) if args.figures_dir else Path("06_analysis/figures")
            tables_dir = Path(args.tables_dir) if args.tables_dir else Path("06_analysis/tables")
            out_path = Path(args.out) if args.out else Path("09_qa/crossref_report.md")

    warnings: list[str] = []
    if not manuscript_dir.exists():
        warnings.append(f"Manuscript directory not found: {manuscript_dir}")
    if not figures_dir.exists():
        warnings.append(f"Figures directory not found: {figures_dir}")
    if not tables_dir.exists():
        warnings.append(f"Tables directory not found: {tables_dir}")

    for w in warnings:
        print(f"WARNING: {w}", file=sys.stderr)

    manuscript_text = collect_text(manuscript_dir) if manuscript_dir.exists() else ""
    manuscript_text_lower = manuscript_text.lower()

    figure_files = [p for p in figures_dir.glob("*.*") if p.is_file()] if figures_dir.exists() else []
    table_files = [p for p in tables_dir.glob("*.*") if p.is_file()] if tables_dir.exists() else []

    missing_figures = find_unreferenced(figure_files, manuscript_text_lower)
    missing_tables = find_unreferenced(table_files, manuscript_text_lower)
    unref_labels, undef_refs = check_quarto_labels(manuscript_text)

    lines = [
        "# Cross-Reference Report",
        "",
    ]
    if warnings:
        lines.append("## Warnings")
        for w in warnings:
            lines.append(f"- {w}")
        lines.append("")

    lines.append("## Unreferenced Figures")
    lines.extend([f"- {item}" for item in missing_figures] if missing_figures else ["- None"])

    lines.append("")
    lines.append("## Unreferenced Tables")
    lines.extend([f"- {item}" for item in missing_tables] if missing_tables else ["- None"])

    lines.append("")
    lines.append("## Unreferenced Quarto Labels ({#fig-*} / {#tbl-*})")
    lines.extend([f"- #{item}" for item in unref_labels] if unref_labels else ["- None"])

    lines.append("")
    lines.append("## Undefined Quarto Citations (@fig-* / @tbl-*)")
    lines.extend([f"- @{item}" for item in undef_refs] if undef_refs else ["- None"])

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
