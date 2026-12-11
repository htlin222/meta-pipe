#!/usr/bin/env python3
"""Generate a PRISMA flow summary from project artifacts."""

from __future__ import annotations

import argparse
import csv
from collections import Counter
import re
import sys
from pathlib import Path


def read_kv(path: Path, key: str) -> int | None:
    if not path.exists():
        return None
    pattern = re.compile(rf"^{re.escape(key)}\s*:\s*(\d+)")
    for line in path.read_text().splitlines():
        match = pattern.match(line.strip())
        if match:
            return int(match.group(1))
    return None


def read_selection(path: Path, column: str) -> tuple[dict[str, str], list[str]]:
    if not path.is_file():
        return {}, ["Missing title/abstract decisions"]
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        headers = {name.casefold(): name for name in reader.fieldnames or []}
        key = headers.get(column.casefold())
        id_key = headers.get("record_id") or headers.get("recordid")
        if not key or not id_key:
            return {}, ["Missing title/abstract decision or record ID column"]
        decisions, issues = {}, []
        for row in reader:
            record_id = (row.get(id_key) or "").strip()
            decision = (row.get(key) or "").strip().lower()
            if not record_id or record_id in decisions:
                issues.append(f"Blank or duplicate screening record ID on line {reader.line_num}")
                continue
            if decision not in {"include", "maybe", "unclear", "exclude", "registry_track"}:
                issues.append(f"{record_id}: unresolved title/abstract decision")
            decisions[record_id] = decision
    return decisions, issues


OTHER_SOURCES = "04_fulltext/other_sources.csv"


def read_other_sources(root: Path) -> tuple[dict[str, str], list[str]]:
    """Reports identified outside the database search (hand-search, citation lists, experts...).

    ``04_fulltext/other_sources.csv`` with columns ``record_id,source``: one row per report that
    enters at full-text assessment without passing the search/dedupe/screening counts. PRISMA 2020
    reports these in the "Identification of studies via other methods" column (#120).
    """
    path = root / OTHER_SOURCES
    if not path.is_file():
        return {}, []
    sources: dict[str, str] = {}
    issues = []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if not {"record_id", "source"} <= set(reader.fieldnames or []):
            return {}, [f"{OTHER_SOURCES}: needs record_id and source columns"]
        for row in reader:
            record_id = (row.get("record_id") or "").strip()
            source = (row.get("source") or "").strip()
            if not record_id or record_id in sources:
                issues.append(f"{OTHER_SOURCES}: blank or duplicate record_id on line {reader.line_num}")
            elif not source:
                issues.append(f"{OTHER_SOURCES}: {record_id} has no source (say where it was found)")
            else:
                sources[record_id] = source
    return sources, issues


def report_study_map(root: Path, included: set[str]) -> dict[str, set[str]]:
    """record_id -> study IDs from 05_extraction/extraction.csv and study_map.csv."""
    mapping: dict[str, set[str]] = {}
    for filename in ("extraction.csv", "study_map.csv"):
        path = root / "05_extraction" / filename
        if not path.is_file():
            continue
        with path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                record_id = (row.get("record_id") or "").strip()
                study_id = (row.get("study_id") or row.get("trial_id") or "").strip()
                if record_id in included and study_id:
                    mapping.setdefault(record_id, set()).add(study_id)
    return mapping


def study_ids_for_reports(root: Path, included: set[str]) -> set[str] | None:
    """Count unique studies from explicit report-to-study links."""
    if not included:
        return set()
    mapping = report_study_map(root, included)
    if included != mapping.keys() or any(len(studies) != 1 for studies in mapping.values()):
        return None
    return set().union(*mapping.values())


def mapping_problems(root: Path, included: set[str]) -> str:
    mapping = report_study_map(root, included)
    parts = []
    if included - mapping.keys():
        parts.append(describe_ids("no study_id", included - mapping.keys()))
    ambiguous = {rid for rid, studies in mapping.items() if len(studies) != 1}
    if ambiguous:
        parts.append(describe_ids("more than one study_id", ambiguous))
    return "; ".join(parts)


def describe_ids(label: str, ids: set[str], limit: int = 10) -> str:
    """'label: a, b, c (+N more)' so a failure names the records to fix (#113)."""
    shown = sorted(ids)[:limit]
    more = f" (+{len(ids) - limit} more)" if len(ids) > limit else ""
    return f"{label}: {', '.join(shown)}{more}"


def id_mismatch(left_label: str, left: set[str], right_label: str, right: set[str]) -> str:
    parts = []
    if left - right:
        parts.append(describe_ids(f"in {left_label} only", left - right))
    if right - left:
        parts.append(describe_ids(f"in {right_label} only", right - left))
    return "; ".join(parts)


def build_prisma_summary(
    root: Path,
    round_name: str | None,
    decisions_column: str,
    out_md: Path | None,
    strict: bool = False,
) -> dict[str, str]:
    repo = Path(__file__).resolve().parents[2]
    for directory in ("ma-end-to-end/scripts", "ma-search-bibliography/scripts"):
        scripts = str(repo / directory)
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
    from search_audit import executed_search_rounds
    from validate_stage_transition import load_db_total, load_fulltext_decisions, read_bib_ids

    fulltext_csv = root / "04_fulltext" / "fulltext_decisions.csv"
    search_dir = root / "02_search"
    active_rounds, round_issues = executed_search_rounds(root)
    rounds = [round_name] if round_name else [path.name for path in active_rounds]
    totals = []
    records = set()
    decisions = {}
    screening_issues = list(round_issues)
    all_have_dedupe = bool(rounds)
    for name in rounds:
        search_round = search_dir / name
        total = load_db_total(search_round / "db_counts.csv")
        total_source = "db_counts.csv"
        if total is None:
            total, total_source = read_kv(search_round / "log.md", "count"), "log.md (PubMed only; db_counts.csv missing)"
        totals.append(total)
        dedupe_bib = search_round / "dedupe.bib"
        round_records = read_bib_ids(dedupe_bib)
        if not dedupe_bib.is_file():
            all_have_dedupe = False
            screening_issues.append(f"{name}: missing deduplicated bibliography")
        records.update(round_records)
        round_decisions, round_issues = read_selection(
            root / "03_screening" / name / "decisions.csv", decisions_column
        )
        screening_issues.extend(f"{name}: {issue}" for issue in round_issues)
        if round_records != round_decisions.keys():
            screening_issues.append(f"{name}: deduplicated IDs do not match screening decisions ("
                                    + id_mismatch("dedupe.bib", set(round_records), "decisions.csv",
                                                  set(round_decisions)) + ")")
        if totals[-1] is not None and totals[-1] < len(round_records):
            screening_issues.append(f"{name}: search total {totals[-1]} from {total_source} is smaller than "
                                    f"the deduplicated count {len(round_records)}")
        for record_id, decision in round_decisions.items():
            if record_id in decisions and decisions[record_id] != decision:
                screening_issues.append(f"{record_id}: conflicting decisions across search rounds")
            decisions[record_id] = decision
    records_identified = sum(totals) if totals and None not in totals else None
    records_after_dedupe = len(records) if all_have_dedupe else None
    advanced = {record_id for record_id, decision in decisions.items() if decision in {"include", "maybe", "unclear"}}
    fulltext, fulltext_issues = load_fulltext_decisions(fulltext_csv)
    other_sources, other_issues = read_other_sources(root)
    included = {record_id for record_id, decision in fulltext.items() if decision == "include"}
    studies = study_ids_for_reports(root, included) if fulltext_csv.is_file() else None
    counts = {
        "records_identified": records_identified,
        "records_after_dedupe": records_after_dedupe,
        "records_screened": len(decisions) if rounds else None,
        "records_excluded": sum(d == "exclude" for d in decisions.values()),
        "records_registry_track": sum(d == "registry_track" for d in decisions.values()),
        "reports_sought": len(advanced),
        "reports_other_sources": len(other_sources),
        "reports_not_retrieved": sum(d == "not_retrieved" for d in fulltext.values()) if fulltext_csv.is_file() else None,
        "reports_assessed": sum(d in {"include", "exclude"} for d in fulltext.values()) if fulltext_csv.is_file() else None,
        "reports_excluded": sum(d == "exclude" for d in fulltext.values()) if fulltext_csv.is_file() else None,
        "reports_included": len(included) if fulltext_csv.is_file() else None,
        "studies_included": len(studies) if studies is not None else None,
    }

    issues = screening_issues + fulltext_issues + other_issues
    found_twice = advanced & other_sources.keys()
    if found_twice:
        issues.append(describe_ids(f"Also found by the database search, so not an other-source report "
                                   f"(remove from {OTHER_SOURCES})", found_twice))
    if advanced | other_sources.keys() != fulltext.keys():
        issues.append("Reports sought do not match the full-text decision IDs ("
                      + id_mismatch(f"screening include/maybe or {OTHER_SOURCES}",
                                    advanced | other_sources.keys(), "fulltext_decisions.csv",
                                    set(fulltext))
                      + f"). A report found outside the database search goes in {OTHER_SOURCES} "
                      "(record_id,source)")
    if studies is None and included:
        issues.append("Included reports lack a consistent report-to-study mapping in 05_extraction/"
                      "study_map.csv or extraction.csv (" + mapping_problems(root, included) + ")")
    missing = [key for key, value in counts.items() if value is None]
    if missing:
        issues.append(f"Missing counts: {', '.join(missing)}")
    if strict and issues:
        raise SystemExit("PRISMA flow failed: " + "; ".join(issues))
    counts = {key: "NA" if value is None else str(value) for key, value in counts.items()}

    lines = [
        "# PRISMA Flow Summary",
        "",
        "## Counts",
        "",
        f"- Records identified: {counts['records_identified']}",
        f"- Records after deduplication: {counts['records_after_dedupe']}",
        f"- Records screened: {counts['records_screened']}",
        f"- Records excluded: {counts['records_excluded']}",
        f"- Reports sought for retrieval: {counts['reports_sought']}",
        f"- Reports from other sources (hand-search, citations...): {counts['reports_other_sources']}",
        f"- Records routed to registry track: {counts['records_registry_track']}",
        f"- Reports not retrieved: {counts['reports_not_retrieved']}",
        f"- Reports assessed for eligibility: {counts['reports_assessed']}",
        f"- Reports excluded: {counts['reports_excluded']}",
        f"- Reports included: {counts['reports_included']}",
        f"- Studies included: {counts['studies_included']}",
        "",
        "## Mermaid Diagram",
        "",
        "```mermaid",
        "flowchart TD",
        f"A[Records identified (n={counts['records_identified']})] --> B[Records after deduplication (n={counts['records_after_dedupe']})]",
        f"B --> C[Records screened (n={counts['records_screened']})]",
        f"C --> D[Records excluded (n={counts['records_excluded']})]",
        f"C --> E[Reports sought for retrieval (n={counts['reports_sought']})]",
        f"E --> H[Reports not retrieved (n={counts['reports_not_retrieved']})]",
        f"E --> F[Reports assessed for eligibility (n={counts['reports_assessed']})]",
        f"F --> I[Reports excluded (n={counts['reports_excluded']})]",
        f"F --> G[Studies included (n={counts['studies_included']})]",
        *([f"O[Reports from other sources (n={counts['reports_other_sources']})] --> F"] if other_sources else []),
        "```",
        *(["", "## Other sources", ""] + [f"- {name}: {n}" for name, n in
                                         sorted(Counter(other_sources.values()).items())] if other_sources else []),
        "",
        "## Notes",
        *([f"- {issue}" for issue in issues] or ["- Counts reconcile for the selected search rounds."]),
    ]

    if out_md is not None:
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text("\n".join(lines) + "\n")
    return counts


def render_svg(out_path: Path, counts: dict[str, str]) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    width = 900
    height = 900
    box_w = 360
    box_h = 60
    x = (width - box_w) // 2
    y = 40
    y_gap = 80

    labels = [
        ("Records identified", counts.get("records_identified", "NA")),
        ("Records after deduplication", counts.get("records_after_dedupe", "NA")),
        ("Records screened", counts.get("records_screened", "NA")),
        ("Records excluded", counts.get("records_excluded", "NA")),
        ("Reports sought for retrieval", counts.get("reports_sought", "NA")),
        ("Reports not retrieved", counts.get("reports_not_retrieved", "NA")),
        ("Reports assessed for eligibility", counts.get("reports_assessed", "NA")),
        ("Reports excluded", counts.get("reports_excluded", "NA")),
        ("Reports included", counts.get("reports_included", "NA")),
        ("Studies included", counts.get("studies_included", "NA")),
    ]

    svg_lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
        '<style>',
        '.box { fill: #f7f7f7; stroke: #333; stroke-width: 1; }',
        '.text { font-family: Arial, sans-serif; font-size: 14px; }',
        '.line { stroke: #333; stroke-width: 1; }',
        '</style>',
    ]

    positions = []
    for idx, (title, count) in enumerate(labels):
        box_y = y + idx * y_gap
        positions.append((x, box_y))
        svg_lines.append(f'<rect class="box" x="{x}" y="{box_y}" width="{box_w}" height="{box_h}" rx="6" ry="6"/>')
        svg_lines.append(
            f'<text class="text" x="{x + 12}" y="{box_y + 24}">{title}</text>'
        )
        svg_lines.append(
            f'<text class="text" x="{x + 12}" y="{box_y + 44}">n={count}</text>'
        )

        if idx > 0:
            prev_x, prev_y = positions[idx - 1]
            svg_lines.append(
                f'<line class="line" x1="{prev_x + box_w/2}" y1="{prev_y + box_h}" '
                f'x2="{x + box_w/2}" y2="{box_y}" />'
            )

    svg_lines.append("</svg>")
    out_path.write_text("\n".join(svg_lines) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate PRISMA flow markdown.")
    parser.add_argument("--root", default=".", help="Project root")
    parser.add_argument("--round", default="all", help="Search round (default: all audited rounds)")
    parser.add_argument("--decisions-column", default="final_decision", help="Decision column name")
    parser.add_argument("--out", required=True, help="Output markdown file")
    parser.add_argument("--out-svg", default=None, help="Optional SVG output path")
    parser.add_argument("--strict", action="store_true", help="Fail if counts or report dispositions are incomplete or inconsistent")
    args = parser.parse_args()

    root = Path(args.root)
    round_name = None if args.round == "all" else args.round

    counts = build_prisma_summary(
        root,
        round_name,
        args.decisions_column,
        Path(args.out),
        strict=args.strict,
    )

    if args.out_svg:
        render_svg(Path(args.out_svg), counts)


if __name__ == "__main__":
    main()
