#!/usr/bin/env python3
"""Check PRISMA/MOOSE checklists for completion.

An item is complete when its Status says it is reported (✅, ✓, [x], yes, done, complete,
reported) and its Location names a place in the manuscript, or when its Status is
"N/A" with a reason in Notes (or Location). Anything else is incomplete: an empty cell,
a placeholder (TBD, TODO, ...), "No", "Partial", ⚠️. A checklist with no item rows, or
without Status and Location columns, is incomplete too.

Exit status: 0 = every checklist complete; 2 = something is missing (listed in --out).
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

DONE = {"✅", "✓", "✔", "✔️", "☑", "[x]", "x", "yes", "y", "done", "complete", "completed", "reported"}
NOT_APPLICABLE = {"n/a", "na", "not applicable"}
PLACEHOLDER = re.compile(
    r"^\s*(?:tbd|todo|tba|fill|pending|xx+|\?+|-+|—|n/?a|none|no|to be (?:completed|added|determined|confirmed))\s*$"
    r"|\b(?:TBD|TODO|to be completed|to be added)\b|<[^>]*(?:insert|placeholder)[^>]*>",
    re.I,
)
ITEM_ID = re.compile(r"(S?\d+)[a-z]?")


def parse_checklist(path: Path) -> tuple[list[tuple[str, str]], list[str]]:
    """Return ([(item id, why it is incomplete or "")], problems with the table itself)."""
    status_col = location_col = notes_col = None
    items: list[tuple[str, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        lowered = [c.casefold() for c in cells]
        if "status" in lowered:
            status_col = lowered.index("status")
            location_col = next((i for i, c in enumerate(lowered) if "location" in c or "page" in c), None)
            notes_col = next((i for i, c in enumerate(lowered) if c in ("note", "notes", "justification")), None)
            continue
        item = cells[0].strip("*_ ")
        if not ITEM_ID.fullmatch(item):
            continue
        if status_col is None or location_col is None:
            continue

        def cell(col: int | None) -> str:
            return cells[col] if col is not None and col < len(cells) else ""

        status, location, notes = cell(status_col), cell(location_col), cell(notes_col)
        state = status.casefold().strip("*_ ")
        if state in NOT_APPLICABLE:
            reason = notes or location
            why = "" if reason and not PLACEHOLDER.search(reason) else "N/A without a reason"
        elif state in DONE:
            why = "" if location and not PLACEHOLDER.search(location) else f"no manuscript location ({location or 'empty'})"
        elif not state:
            why = "no status"
        else:
            why = f"status '{status}'"
        items.append((item, why))

    problems = []
    if status_col is None or location_col is None:
        problems.append("no table with Status and Location columns")
    elif not items:
        problems.append("no checklist items")
    return items, problems


def audit(name: str, path: Path, expected: set[str] | None = None) -> list[str]:
    if not path.exists():
        return [f"Missing {name} checklist: {path}"]
    items, problems = parse_checklist(path)
    issues = [f"{name}: {p} in {path}" for p in problems]
    incomplete = [f"{item} ({why})" for item, why in items if why]
    if incomplete:
        issues.append(f"{name} incomplete rows: {', '.join(incomplete)}")
    if expected and not problems:
        present = {ITEM_ID.fullmatch(item).group(1) for item, _ in items}
        missing = sorted(expected - present, key=lambda v: (v.startswith("S"), int(v.lstrip("S"))))
        if missing:
            issues.append(f"{name} items not in the checklist: {', '.join(missing)}")
    return issues


def main() -> None:
    parser = argparse.ArgumentParser(description="Check reporting checklist completion.")
    parser.add_argument("--prisma", default="07_manuscript/prisma_checklist.md")
    parser.add_argument("--moose", default=None, help="Optional MOOSE checklist path")
    parser.add_argument("--out", default="09_qa/reporting_checklist_audit.md")
    args = parser.parse_args()

    # PRISMA 2020 and PRISMA-NMA both carry items 1 to 27.
    issues = audit("PRISMA", Path(args.prisma), expected={str(n) for n in range(1, 28)})
    if args.moose:
        issues += audit("MOOSE", Path(args.moose))

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Reporting Checklist Audit", ""]
    if issues:
        lines.append("## Issues")
        for issue in issues:
            lines.append(f"- {issue}")
    else:
        lines.append("- All reporting checklists complete.")

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if issues:
        for issue in issues:
            print(issue)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
