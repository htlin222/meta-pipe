#!/usr/bin/env python3
"""Validate manuscript claim anchors against specific rows in analysis tables."""

from __future__ import annotations

import argparse
import csv
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
import json
import re
from pathlib import Path

NUMBER_RE = re.compile(r"(?<![\w.])[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?")
CLAIM_MARKER = re.compile(r"^<!-- claim:([A-Za-z0-9_-]+) -->[ \t]*$", re.M)


def agrees(reported: str, actual: str) -> bool:
    value, source = Decimal(reported), Decimal(actual)
    if not value.is_finite() or not source.is_finite():
        return False
    with localcontext() as context:
        context.rounding = ROUND_HALF_UP
        return source.quantize(Decimal(1).scaleb(value.as_tuple().exponent)) == value


def double_rounding_risk(reported: str, actual: str) -> bool:
    """True when the source cell is itself rounded to one digit more and ends in 5 (#122).

    Rounding such a cell again (1.065 -> 1.07) can differ from rounding the exact estimate once
    (1.0645 -> 1.06), so the prose cannot be verified from that cell.
    """
    value, source = Decimal(reported), Decimal(actual)
    if not value.is_finite() or not source.is_finite():
        return False
    extra = -source.as_tuple().exponent - (-value.as_tuple().exponent)
    return extra == 1 and source.as_tuple().digits[-1] == 5


def validate_claims(results_path: Path, tables_dir: Path, claims_path: Path) -> list[str]:
    if not claims_path.is_file() or not results_path.is_file() or not tables_dir.is_dir():
        return ["Missing Results, analysis tables, or structured result_claims.csv"]
    text = results_path.read_text()
    anchors: dict[str, list[str]] = {}
    for match in CLAIM_MARKER.finditer(text):
        paragraph = re.split(r"\n\s*\n", text[match.end():].lstrip(), maxsplit=1)[0]
        anchors.setdefault(match[1], []).append(paragraph)
    with claims_path.open(newline="", encoding="utf-8") as handle:
        claims = list(csv.DictReader(handle))
    if not claims:
        return ["Structured claim ledger is empty"]
    issues, seen = [], set()
    for row in claims:
        claim_id = (row.get("claim_id") or "").strip()
        if not claim_id or claim_id in seen:
            issues.append(f"Missing or duplicate claim ID: {claim_id!r}")
            continue
        seen.add(claim_id)
        try:
            paragraphs = anchors.get(claim_id, [])
            if len(paragraphs) != 1:
                raise ValueError("expected one claim anchor in Results")
            outcome = row["outcome"].strip()
            effect = row["effect_measure"].strip()
            if not outcome or outcome.casefold() not in paragraphs[0].casefold():
                raise ValueError("anchored Results paragraph does not identify the outcome")
            if not effect or not re.search(r"(?<!\w)" + re.escape(effect) + r"(?!\w)", paragraphs[0], re.I):
                raise ValueError("anchored Results paragraph does not identify the effect measure")
            for field in ("comparison", "time_point"):
                reported = (row.get(field) or "").strip()
                if reported and reported.casefold() not in paragraphs[0].casefold():
                    raise ValueError(f"anchored Results paragraph does not identify {field}")

            selector = json.loads(row["source_row"])
            columns = json.loads(row["source_columns"])
            if not isinstance(selector, dict) or not selector or not all(isinstance(v, str) and v for v in selector.values()):
                raise ValueError("source_row must identify the exact row with nonempty CSV field values")
            if not isinstance(columns, dict) or set(columns) != {"estimate", "lower", "upper"}:
                raise ValueError("source_columns must name estimate, lower, and upper fields")
            table = (claims_path.parent / row["table_ref"]).resolve()
            if not table.is_relative_to(tables_dir.resolve()) or table.suffix.lower() != ".csv":
                raise ValueError("table_ref must be a CSV in the analysis tables directory")
            with table.open(newline="", encoding="utf-8") as handle:
                matching = [
                    source for source in csv.DictReader(handle)
                    if all(source.get(key) == value for key, value in selector.items())
                ]
            if len(matching) != 1:
                raise ValueError(f"expected one matching source row, found {len(matching)}")
            for field in ("outcome", "comparison", "time_point"):
                label = (row.get(field) or "").strip()
                source_label = (matching[0].get(field) or "").strip()
                if label and source_label and label.casefold() != source_label.casefold():
                    raise ValueError(f"source row identifies a different {field}")
            interval = NUMBER_RE.findall(row["ci"])
            values = [row["effect_estimate"].strip(), *interval]
            if len(interval) != 2 or not all(NUMBER_RE.fullmatch(value) for value in values):
                raise ValueError("claim must specify a numeric estimate and two interval bounds")
            fields = list(zip(("estimate", "lower", "upper"), values))
            mismatched = [f"{key} {value} vs {matching[0][columns[key]]}" for key, value in fields
                          if not agrees(value, matching[0][columns[key]])]
            if mismatched:
                raise ValueError("claim estimate or interval differs from the specified source row ("
                                 + "; ".join(mismatched) + "): round once from the exact estimate")
            risky = [f"{key} {matching[0][columns[key]]}" for key, value in fields
                     if double_rounding_risk(value, matching[0][columns[key]])]
            if risky:
                raise ValueError("source cell is already rounded and ends in 5 (" + "; ".join(risky)
                                 + "), so rounding it again can misreport the estimate (double rounding): "
                                 "point source_columns at the unrounded estimate saved from the fit "
                                 "(at least two more decimals than the prose)")
            if not Decimal(values[1]) <= Decimal(values[0]) <= Decimal(values[2]):
                raise ValueError("claim interval does not contain the estimate")
            # Locate estimate before the ordered interval in the anchored prose.
            # An intervening label such as '95% CI' is permitted.
            numbers = [Decimal(value) for value in NUMBER_RE.findall(paragraphs[0])]
            point, lower, upper = map(Decimal, values)
            if not any(
                (a, b, c) == (point, lower, upper)
                for i, a in enumerate(numbers)
                for b, c in zip(numbers[i + 1:], numbers[i + 2:])
            ):
                raise ValueError("anchored Results paragraph is missing the estimate and ordered interval")
        except (OSError, ValueError, TypeError, KeyError, AttributeError, InvalidOperation) as exc:
            issues.append(f"{claim_id}: {exc}")
    issues.extend(f"{anchor}: Results anchor has no claim row" for anchor in sorted(anchors.keys() - seen))
    return issues


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", required=True, help="Results file path")
    parser.add_argument("--tables-dir", required=True, help="Tables directory")
    parser.add_argument("--claims", help="Structured claim ledger (required for release validation)")
    parser.add_argument("--out", required=True, help="Output report path")
    args = parser.parse_args()

    results_path = Path(args.results)
    tables_dir = Path(args.tables_dir)

    if not results_path.exists():
        raise SystemExit(f"Missing results file: {results_path}")
    if not tables_dir.exists():
        raise SystemExit(f"Missing tables directory: {tables_dir}")

    claims_path = Path(args.claims) if args.claims else results_path.with_name("result_claims.csv")
    issues = validate_claims(results_path, tables_dir, claims_path)
    lines = ["# Claim-to-Table Check", "", f"Status: {'FAIL' if issues else 'PASS'}", ""]
    lines.extend(f"- {issue}" for issue in issues)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n")
    if issues:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
