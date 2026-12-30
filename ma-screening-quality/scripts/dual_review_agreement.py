#!/usr/bin/env python3
"""Compute dual-review agreement and Cohen's kappa from screening decisions.

kappa = (po - pe) / (1 - pe), with a 95% confidence interval kappa +/- 1.96 * SE and
SE = sqrt(po * (1 - po) / (n * (1 - pe)^2)) [mchugh2012]. When both reviewers put every
record in the same single category, pe = 1 and kappa is undefined (0/0): it is reported as
undefined, never as 0 or 1.
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

UNDEFINED = ("undefined: both reviewers gave every record the same single decision, so chance "
             "agreement is 1 and kappa is 0/0")
MIN_PAIRS = 30  # below this the interval is too wide to be useful [mchugh2012]


def read_column(path: Path, column: str) -> list[str]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if column not in (reader.fieldnames or []):
            raise ValueError(f"Missing column '{column}' in {path}")
        values = [(row.get(column) or "").strip() for row in reader]
    return values


def agreement_stats(a_vals: list[str], b_vals: list[str]) -> dict:
    """Agreement between two reviewers; `kappa`, `se`, `ci_low`, `ci_high` are None when undefined.

    Labels are compared without regard to case or surrounding spaces ("Include" = "include").
    Rows where only one reviewer decided are counted (`only_a`, `only_b`), not hidden.
    """
    if len(a_vals) != len(b_vals):
        raise ValueError("Reviewer columns have different lengths")
    a_vals = [(v or "").strip().casefold() for v in a_vals]
    b_vals = [(v or "").strip().casefold() for v in b_vals]

    labels = sorted({v for v in a_vals + b_vals if v})
    if not labels:
        raise ValueError("No labels found in reviewer columns")

    matrix = defaultdict(lambda: defaultdict(int))
    count_a = Counter()
    count_b = Counter()
    only_a = only_b = neither = 0

    for a, b in zip(a_vals, b_vals):
        if not a or not b:
            if a:
                only_a += 1
            elif b:
                only_b += 1
            else:
                neither += 1
            continue
        matrix[a][b] += 1
        count_a[a] += 1
        count_b[b] += 1

    n = sum(count_a.values())
    if n == 0:
        raise ValueError("No paired decisions to evaluate")

    agree = sum(matrix[label][label] for label in labels)
    po = agree / n
    pe = sum((count_a[label] / n) * (count_b[label] / n) for label in labels)

    kappa = se = ci_low = ci_high = None
    # pe = 1 only when every pair sits in one cell of the table: compare counts, not floats
    if agree != n or len(count_a) > 1 or len(count_b) > 1:
        kappa = (po - pe) / (1 - pe)
        se = math.sqrt(po * (1 - po) / (n * (1 - pe) ** 2))
        ci_low, ci_high = max(-1.0, kappa - 1.96 * se), min(1.0, kappa + 1.96 * se)
    return {
        "rows": len(a_vals), "n": n, "only_a": only_a, "only_b": only_b, "neither": neither,
        "po": po, "pe": pe, "kappa": kappa, "se": se, "ci_low": ci_low, "ci_high": ci_high,
        "matrix": matrix, "labels": labels,
    }


def compute_agreement(a_vals: list[str], b_vals: list[str]) -> tuple[float, float, dict[str, dict[str, int]], list[str], int]:
    """(po, kappa, matrix, labels, n). kappa is NaN when it is undefined (see agreement_stats)."""
    s = agreement_stats(a_vals, b_vals)
    kappa = float("nan") if s["kappa"] is None else s["kappa"]
    return s["po"], kappa, s["matrix"], s["labels"], s["n"]


def report_lines(s: dict) -> list[str]:
    """Markdown report for the result of agreement_stats()."""
    lines = [
        "# Dual-Review Agreement",
        "",
        f"Records analyzed: {s['n']}",
        f"Percent agreement: {s['po']:.3f}",
    ]
    if s["kappa"] is None:
        lines.append(f"Cohen's kappa: {UNDEFINED}")
    else:
        lines.append(f"Cohen's kappa: {s['kappa']:.3f}")
        lines.append(f"95% CI: {s['ci_low']:.3f} to {s['ci_high']:.3f} (SE {s['se']:.3f})")
        if s["n"] < MIN_PAIRS:
            lines.append(f"Note: only {s['n']} paired decisions; with fewer than {MIN_PAIRS} the interval is wide.")
    one_sided = s["only_a"] + s["only_b"]
    if one_sided:
        lines.append(
            f"WARNING: {one_sided} record(s) have a decision from only one reviewer "
            f"(A only: {s['only_a']}, B only: {s['only_b']}) and are NOT in the statistics above."
        )
    if s["neither"]:
        lines.append(f"Records with no decision from either reviewer: {s['neither']} (not analyzed)")
    labels, matrix = s["labels"], s["matrix"]
    lines += ["", "## Confusion Matrix", ""]
    lines.append("| Reviewer A \\ Reviewer B | " + " | ".join(labels) + " |")
    lines.append("| --- | " + " | ".join(["---"] * len(labels)) + " |")
    for label_a in labels:
        row = [str(matrix[label_a][label_b]) for label_b in labels]
        lines.append(f"| {label_a} | " + " | ".join(row) + " |")
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description="Compute screening agreement stats.")
    parser.add_argument("--file", required=True, help="CSV file with two reviewer columns")
    parser.add_argument("--col-a", required=True, help="Column name for reviewer A decisions")
    parser.add_argument("--col-b", required=True, help="Column name for reviewer B decisions")
    parser.add_argument("--out", required=True, help="Output markdown file")
    parser.add_argument("--allow-incomplete", action="store_true",
                        help="Exit 0 even when some records have a decision from only one reviewer")
    args = parser.parse_args()

    path = Path(args.file)
    s = agreement_stats(read_column(path, args.col_a), read_column(path, args.col_b))
    Path(args.out).write_text("\n".join(report_lines(s)) + "\n", encoding="utf-8")

    one_sided = s["only_a"] + s["only_b"]
    if s["kappa"] is None:
        print(f"Cohen's kappa is {UNDEFINED}", file=sys.stderr)
    if one_sided:
        print(f"{one_sided} record(s) have a decision from only one reviewer and were left out "
              f"(A only: {s['only_a']}, B only: {s['only_b']}); see {args.out}", file=sys.stderr)
        if not args.allow_incomplete:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
