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
    """record_id -> study IDs: the mapping contract the Stage 05 gate applies."""
    scripts = str(Path(__file__).resolve().parents[2] / "ma-end-to-end/scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    from validate_stage_transition import report_study_map as shared

    return shared(root, included)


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


def flow_arithmetic(counts: dict) -> list[str]:
    """Every box of the flow diagram must equal the boxes it splits into.

    PRISMA 2020 item 16a asks for the flow from records identified to studies included, ideally
    as a flow diagram [page2021]. A reader checks such a diagram by adding its boxes up, so
    (pipeline layout) database reports and reports found by other methods are two columns, each
    with its own "sought", "not retrieved" and "assessed" boxes, and a record sent to the
    registry track leaves the flow at screening in a box of its own.
    """
    checks = [
        ("Records screened", "records_screened",
         ("records_excluded", "records_registry_track", "reports_sought")),
        ("Reports sought for retrieval (databases)", "reports_sought",
         ("reports_not_retrieved_db", "reports_assessed_db")),
        ("Reports sought for retrieval (other sources)", "reports_other_sources",
         ("reports_not_retrieved_other", "reports_assessed_other")),
        ("Reports assessed for eligibility (databases)", "reports_assessed_db",
         ("reports_excluded_db", "reports_included_db")),
        ("Reports assessed for eligibility (other sources)", "reports_assessed_other",
         ("reports_excluded_other", "reports_included_other")),
    ]
    problems = []
    for label, whole, parts in checks:
        values = [counts.get(key) for key in (whole, *parts)]
        if None in values:
            continue
        if values[0] != sum(values[1:]):
            problems.append(f"{label} ({values[0]}) is not the sum of its boxes ("
                            + " + ".join(f"{key} {value}" for key, value in zip(parts, values[1:]))
                            + f" = {sum(values[1:])})")
    return problems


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
        db_counts = search_round / "db_counts.csv"
        total = load_db_total(db_counts)
        total_source = "db_counts.csv"
        if total is None and db_counts.is_file():
            # The file is there and its `total` row is missing or not a number. The PubMed count of
            # log.md is not the total of a multi-database search: it was shown as "Records identified".
            screening_issues.append(f"{name}: db_counts.csv has no usable `total` row; rerun db_counts.py")
        elif total is None:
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
    have_ft = fulltext_csv.is_file()

    def n_ft(wanted: set[str], other: bool) -> int | None:
        """Full-text dispositions of database reports, or of reports from other sources."""
        if not have_ft:
            return None
        return sum(d in wanted and (rid in other_sources) == other for rid, d in fulltext.items())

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
        # Two columns (see flow_arithmetic): a report found outside the database search is
        # sought, retrieved and assessed in its own column.
        "reports_not_retrieved_db": n_ft({"not_retrieved"}, False),
        "reports_assessed_db": n_ft({"include", "exclude"}, False),
        "reports_excluded_db": n_ft({"exclude"}, False),
        "reports_included_db": n_ft({"include"}, False),
        "reports_not_retrieved_other": n_ft({"not_retrieved"}, True),
        "reports_assessed_other": n_ft({"include", "exclude"}, True),
        "reports_excluded_other": n_ft({"exclude"}, True),
        "reports_included_other": n_ft({"include"}, True),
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
    issues.extend(flow_arithmetic(counts))
    if strict and issues:
        raise SystemExit("PRISMA flow failed: " + "; ".join(issues))
    counts = {key: "NA" if value is None else str(value) for key, value in counts.items()}
    # Read by render_svg: a diagram drawn from counts that do not reconcile says so on its face.
    counts["unreconciled_issues"] = str(len(issues))
    registry = counts["records_registry_track"] != "0"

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
        "## Reports by source",
        "",
        "The three lines above count every report. The diagram has one column per source:",
        "",
        f"- Databases: sought {counts['reports_sought']}, not retrieved {counts['reports_not_retrieved_db']}, "
        f"assessed {counts['reports_assessed_db']}, excluded {counts['reports_excluded_db']}, "
        f"included {counts['reports_included_db']}",
        f"- Other sources: sought {counts['reports_other_sources']}, not retrieved "
        f"{counts['reports_not_retrieved_other']}, assessed {counts['reports_assessed_other']}, "
        f"excluded {counts['reports_excluded_other']}, included {counts['reports_included_other']}",
        "",
        "## Mermaid Diagram",
        "",
        *(["**These counts do not reconcile (see Notes): do not use this diagram.**", ""] if issues else []),
        "```mermaid",
        "flowchart TD",
        f"A[Records identified (n={counts['records_identified']})] --> B[Records after deduplication (n={counts['records_after_dedupe']})]",
        f"B --> C[Records screened (n={counts['records_screened']})]",
        f"C --> D[Records excluded (n={counts['records_excluded']})]",
        *([f"C --> R[Records routed to registry track (n={counts['records_registry_track']})]"] if registry else []),
        f"C --> E[Reports sought for retrieval (n={counts['reports_sought']})]",
        f"E --> H[Reports not retrieved (n={counts['reports_not_retrieved_db']})]",
        f"E --> F[Reports assessed for eligibility (n={counts['reports_assessed_db']})]",
        f"F --> I[Reports excluded (n={counts['reports_excluded_db']})]",
        f"F --> G[Studies included (n={counts['studies_included']}); reports included (n={counts['reports_included']})]",
        *([f"O[Reports sought from other sources (n={counts['reports_other_sources']})] --> "
           f"OH[Reports not retrieved (n={counts['reports_not_retrieved_other']})]",
           f"O --> OF[Reports assessed for eligibility (n={counts['reports_assessed_other']})]",
           f"OF --> OI[Reports excluded (n={counts['reports_excluded_other']})]",
           "OF --> G"] if other_sources else []),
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
    """The database column in the middle, what leaves the flow on the right, reports found by
    other methods (if any) on the left (flow diagram of PRISMA 2020 item 16a [page2021])."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    get = lambda key: counts.get(key, "NA")  # noqa: E731
    other = get("reports_other_sources") not in ("0", "NA")
    # Totals when the per-source split is absent (counts built by an older caller).
    split = "reports_assessed_db" in counts
    suffix = "_db" if split else ""
    box_w, box_h, gap = 300, 56, 34
    left_x, mid_x, right_x = 20, 340, 660
    width, top = 980, 50
    row_y = lambda row: top + row * (box_h + gap)  # noqa: E731

    main = [
        ("Records identified", get("records_identified")),
        ("Records after deduplication", get("records_after_dedupe")),
        ("Records screened", get("records_screened")),
        ("Reports sought for retrieval", get("reports_sought")),
        ("Reports assessed for eligibility", get("reports_assessed" + suffix)),
        ("Reports included", get("reports_included")),
        ("Studies included", get("studies_included")),
    ]
    excluded = f"Records excluded: n={get('records_excluded')}"
    if get("records_registry_track") not in ("0", "NA"):
        excluded += f"; registry track: n={get('records_registry_track')}"
    right = {2: excluded,
             3: f"Reports not retrieved: n={get('reports_not_retrieved' + suffix)}",
             4: f"Reports excluded: n={get('reports_excluded' + suffix)}"}
    left = {}
    if other and split:
        left = {3: f"Other sources, reports sought: n={get('reports_other_sources')}; "
                   f"not retrieved: n={get('reports_not_retrieved_other')}",
                4: f"Other sources, reports assessed: n={get('reports_assessed_other')}; "
                   f"excluded: n={get('reports_excluded_other')}"}
    height = row_y(len(main)) + 10

    svg_lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
        '<style>',
        '.box { fill: #f7f7f7; stroke: #333; stroke-width: 1; }',
        '.text { font-family: Arial, sans-serif; font-size: 13px; }',
        '.warn { font-family: Arial, sans-serif; font-size: 15px; fill: #b00020; font-weight: bold; }',
        '.line { stroke: #333; stroke-width: 1; }',
        '</style>',
    ]
    if get("unreconciled_issues") not in ("0", "NA"):
        svg_lines.append(f'<text class="warn" x="{left_x}" y="24">Counts do not reconcile '
                         f'({get("unreconciled_issues")} issue(s), see prisma_flow.md): not for publication</text>')

    def side_box(x: int, row: int, text: str) -> None:
        y = row_y(row)
        svg_lines.append(f'<rect class="box" x="{x}" y="{y}" width="{box_w}" height="{box_h}" rx="6" ry="6"/>')
        first, _, rest = text.partition("; ")
        svg_lines.append(f'<text class="text" x="{x + 10}" y="{y + 24}">{first}</text>')
        if rest:
            svg_lines.append(f'<text class="text" x="{x + 10}" y="{y + 44}">{rest}</text>')

    for row, (title, count) in enumerate(main):
        y = row_y(row)
        svg_lines.append(f'<rect class="box" x="{mid_x}" y="{y}" width="{box_w}" height="{box_h}" rx="6" ry="6"/>')
        svg_lines.append(f'<text class="text" x="{mid_x + 10}" y="{y + 24}">{title}</text>')
        svg_lines.append(f'<text class="text" x="{mid_x + 10}" y="{y + 44}">n={count}</text>')
        if row > 0:
            svg_lines.append(f'<line class="line" x1="{mid_x + box_w / 2}" y1="{y - gap}" '
                             f'x2="{mid_x + box_w / 2}" y2="{y}" />')
        if row in right:
            side_box(right_x, row, right[row])
            svg_lines.append(f'<line class="line" x1="{mid_x + box_w}" y1="{y + box_h / 2}" '
                             f'x2="{right_x}" y2="{y + box_h / 2}" />')
        if row in left:
            side_box(left_x, row, left[row])
    if left:
        # other-source reports join the flow at "Reports included"
        svg_lines.append(f'<line class="line" x1="{left_x + box_w / 2}" y1="{row_y(3) + box_h}" '
                         f'x2="{left_x + box_w / 2}" y2="{row_y(4)}" />')
        svg_lines.append(f'<line class="line" x1="{left_x + box_w / 2}" y1="{row_y(4) + box_h}" '
                         f'x2="{mid_x}" y2="{row_y(5) + box_h / 2}" />')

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
