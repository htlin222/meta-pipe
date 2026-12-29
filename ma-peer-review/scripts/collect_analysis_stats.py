#!/usr/bin/env python3
"""Collect analysis statistics from Stage 06 outputs for GRADE assessment.

Parses markdown reports and CSV tables produced by R meta-analysis scripts
to extract I², Egger's test p-values, pooled effects, CI bounds, total events,
and number of studies.  Outputs a structured JSON file that
``auto_grade_suggestion.py`` can consume to pre-populate GRADE domain
suggestions with computed rationale.

References
----------
- Cochrane Handbook §14.4.4 (inconsistency)
- Guyatt et al. 2011 (PMID: 21839614): imprecision
- Sterne et al. 2011 (PMID: 21784880): publication bias
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Markdown parsing helpers
# ---------------------------------------------------------------------------

_NUM = r"[-+]?\d+\.?\d*"

# Patterns for I² (e.g. "I²=0.0%", "I² = 62.3%", "I²: 0.0%")
_I2_PAT = re.compile(rf"I[²2]\s*[:=]\s*({_NUM})\s*%", re.IGNORECASE)

# A P value as R and authors write it: "p=0.707", "p-value = 2.9e-04", "P < 0.001".
# The exponent matters: read without it, 1.2e-03 became 1.2 and a significant test read as
# clearly non-significant. "p < x" is kept as x (an upper bound); "p > x" is not a value.
_P_NUM = r"(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
_P_VAL = rf"(?<![A-Za-z])p(?:[- ]?values?)?\s*(?:[:=<≤]|&lt;)\s*({_P_NUM})"
# Text between a test's name and its P value: the same sentence, and no other test named
# in between. An unbounded gap gave Cochran's Q the next "p=" on the line, e.g. Egger's.
_GAP = r"(?:(?!\.\s|\bEgger|\bCochran|\bBegg|\bPeters|\bHarbord)[^\n])*?"

# Cochran's Q p-value (e.g. "Cochran's Q = 3.1, p = 0.714", "p=0.707 for Cochran's Q")
_Q_P_PAT = re.compile(rf"Cochran{_GAP}{_P_VAL}", re.IGNORECASE)
_Q_P_PAT_BEFORE = re.compile(rf"{_P_VAL}\s*(?:for|on|from|by)\s+(?:the\s+)?Cochran", re.IGNORECASE)
# Fallback: generic Q line
_Q_P_PAT2 = re.compile(rf"(?<![A-Za-z])Q\s*=\s*{_NUM}{_GAP}{_P_VAL}", re.IGNORECASE)

# Egger's test p-value (e.g. "p=0.713", "p = 0.915")
_EGGER_PAT = re.compile(rf"Egger{_GAP}{_P_VAL}", re.IGNORECASE)

# Pooled effect: HR or RR with CI
_EFFECT_HR_PAT = re.compile(
    rf"(?:Pooled\s+)?(?:Hazard\s+Ratio|HR)\s*[:=]?\s*({_NUM})\s*"
    rf"\(?95%\s*CI[:=]?\s*({_NUM})\s*[–—-]\s*({_NUM})\)?",
    re.IGNORECASE,
)
_EFFECT_RR_PAT = re.compile(
    rf"(?:Pooled\s+)?(?:Risk\s+Ratio|RR)\s*[:=]?\s*({_NUM})\s*"
    rf"\(?95%\s*CI[:=]?\s*({_NUM})\s*[–—-]\s*({_NUM})\)?",
    re.IGNORECASE,
)

# Number of studies (e.g. "k=3", "3 trials", "5 RCTs")
_K_PAT = re.compile(r"(\d+)\s*(?:trials?|RCTs?|stud(?:ies|y))", re.IGNORECASE)

# Total patients (e.g. "N=2,402" or "N=1681")
_N_PAT = re.compile(r"N\s*=\s*([\d,]+)", re.IGNORECASE)

# Prediction interval
_PI_PAT = re.compile(
    rf"prediction\s+interval.*?({_NUM})\s*[–—-]\s*({_NUM})",
    re.IGNORECASE,
)

# tau² (e.g. "τ²=0.0000" or "tau²=0")
_TAU2_PAT = re.compile(rf"[τt]au[²2]\s*[:=]\s*({_NUM})", re.IGNORECASE)


# An interval in a table cell: "0.51-0.86", "0.51 to 0.86" or "[1.16, 1.37]".
_CI_CELL = re.compile(rf"({_NUM})\s*(?:[–—-]|,|;|\bto\b)\s*({_NUM})")
_MEASURE_COLUMNS = ("HR", "RR", "OR", "RD", "MD", "SMD", "IRR")


def _first_float(pattern: re.Pattern[str], text: str) -> float | None:
    m = pattern.search(text)
    return float(m.group(1)) if m else None


def _first_match(pattern: re.Pattern[str], text: str) -> re.Match[str] | None:
    return pattern.search(text)


def parse_report(text: str) -> dict[str, Any]:
    """Extract key statistics from a Stage 06 markdown report."""
    stats: dict[str, Any] = {}

    # I²
    val = _first_float(_I2_PAT, text)
    if val is not None:
        stats["i_squared"] = val

    # tau²
    val = _first_float(_TAU2_PAT, text)
    if val is not None:
        stats["tau_squared"] = val

    # Q-test p-value
    val = _first_float(_Q_P_PAT, text)
    if val is None:
        val = _first_float(_Q_P_PAT_BEFORE, text)
    if val is None:
        val = _first_float(_Q_P_PAT2, text)
    if val is not None:
        stats["q_p_value"] = val

    # Egger's p-value
    val = _first_float(_EGGER_PAT, text)
    if val is not None:
        stats["egger_p"] = val

    # Pooled effect (HR preferred, then RR)
    m = _first_match(_EFFECT_HR_PAT, text)
    if m:
        stats["effect_measure"] = "HR"
        stats["pooled_effect"] = float(m.group(1))
        stats["ci_lower"] = float(m.group(2))
        stats["ci_upper"] = float(m.group(3))
    else:
        m = _first_match(_EFFECT_RR_PAT, text)
        if m:
            stats["effect_measure"] = "RR"
            stats["pooled_effect"] = float(m.group(1))
            stats["ci_lower"] = float(m.group(2))
            stats["ci_upper"] = float(m.group(3))

    # Prediction interval
    m = _first_match(_PI_PAT, text)
    if m:
        stats["pi_lower"] = float(m.group(1))
        stats["pi_upper"] = float(m.group(2))

    # Number of studies
    val = _first_float(_K_PAT, text)
    if val is not None:
        stats["k_studies"] = int(val)

    # Total N
    m = _first_match(_N_PAT, text)
    if m:
        stats["n_total"] = int(m.group(1).replace(",", ""))

    return stats


def parse_results_csv(path: Path) -> dict[str, Any]:
    """Extract pooled row statistics from a Stage 06 results CSV."""
    stats: dict[str, Any] = {}
    if not path.exists():
        return stats

    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    pooled_row = None
    non_pooled = []
    for row in rows:
        first_val = next(iter(row.values()), "")
        if "pool" in first_val.lower() or "random" in first_val.lower():
            pooled_row = row
        else:
            non_pooled.append(row)

    stats["k_studies"] = len(non_pooled)

    if pooled_row:
        # Try to get I² from CSV (column I2_Pct or similar)
        for key in ("I2_Pct", "I2", "i2", "i_squared"):
            if key in pooled_row and pooled_row[key]:
                try:
                    stats["i_squared"] = float(pooled_row[key].rstrip("%"))
                except ValueError:
                    pass

        # CI bounds
        ci_val = pooled_row.get("CI_95", "")
        ci_match = _CI_CELL.search(ci_val)
        if ci_match:
            stats["ci_lower"] = float(ci_match.group(1))
            stats["ci_upper"] = float(ci_match.group(2))

        # Pooled estimate and its measure, from the column named after the measure
        for key in _MEASURE_COLUMNS:
            try:
                stats["pooled_effect"] = float(pooled_row.get(key) or pooled_row.get(f"Pooled_{key}") or "")
                stats["effect_measure"] = key
                break
            except ValueError:
                continue

        try:
            stats["n_total"] = int((pooled_row.get("N_Total") or "").replace(",", ""))
        except ValueError:
            pass

        # P-value
        for key in ("P_value", "p_value", "P"):
            pval = pooled_row.get(key, "").strip()
            if pval and pval != "—":
                try:
                    stats["pooled_p"] = float(pval)
                except ValueError:
                    if pval.startswith("<"):
                        try:
                            stats["pooled_p"] = float(pval[1:])
                        except ValueError:
                            pass

    # Total events from individual rows (for binary outcomes)
    total_events = 0
    has_events = False
    for row in non_pooled:
        for key in ("ICI_Events", "Events_ICI", "events_intervention"):
            if key in row and row[key]:
                try:
                    total_events += int(row[key])
                    has_events = True
                except ValueError:
                    pass
        for key in ("Control_Events", "Events_Control", "events_control"):
            if key in row and row[key]:
                try:
                    total_events += int(row[key])
                    has_events = True
                except ValueError:
                    pass
        # pCR-style: "508/784 (64.8%)"
        for key in ("pCR_ICI", "pCR_Control"):
            val = row.get(key, "")
            frac_m = re.match(r"(\d+)/(\d+)", val)
            if frac_m:
                total_events += int(frac_m.group(1))
                has_events = True

    if has_events:
        stats["total_events"] = total_events

    return stats


def parse_rob2_csv(path: Path) -> dict[str, Any]:
    """Summarize RoB 2 judgments from a quality CSV.

    Returns counts by judgment level and proportion of high-risk studies.
    """
    if not path.exists():
        raise SystemExit(f"--rob-csv file not found: {path}")

    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    # Group by study
    studies: dict[str, list[str]] = {}
    for row in rows:
        sid = ""
        for key in ("record_id", "study_id", "id"):
            if key in row and row[key]:
                sid = row[key].strip()
                break
        judgment = ""
        for key in ("judgment", "overall", "risk"):
            if key in row and row[key]:
                judgment = row[key].strip().lower()
                break
        if sid:
            studies.setdefault(sid, []).append(judgment)

    # Determine overall per study. A study with a blank or unreadable judgment is not
    # "low risk by default": it stops the run, because the proportion at high risk that the
    # GRADE suggestion uses would be computed over studies that were never judged.
    overall: dict[str, str] = {}
    unjudged = []
    for sid, judgments in studies.items():
        if not all(re.search(r"high|concern|some|low", j) for j in judgments):
            unjudged.append(sid)
        elif any("high" in j for j in judgments):
            overall[sid] = "high"
        elif any("concern" in j or "some" in j for j in judgments):
            overall[sid] = "some concerns"
        else:
            overall[sid] = "low"
    if unjudged or not overall:
        raise SystemExit(
            f"{path}: no risk-of-bias judgment (Low / Some concerns / High in a `judgment`, `overall` "
            f"or `risk` column) for {len(unjudged) or 'any'} study(ies)"
            + (f": {', '.join(unjudged[:5])}" if unjudged else "")
            + ". Complete the assessment before collecting statistics."
        )

    n = len(overall)
    n_high = sum(1 for v in overall.values() if v == "high")
    n_some = sum(1 for v in overall.values() if v == "some concerns")
    n_low = sum(1 for v in overall.values() if v == "low")

    return {
        "n_studies": n,
        "n_high_risk": n_high,
        "n_some_concerns": n_some,
        "n_low_risk": n_low,
        "pct_high_risk": round(n_high / n * 100, 1) if n else 0,
        "per_study": overall,
    }


# ---------------------------------------------------------------------------
# Outcome discovery
# ---------------------------------------------------------------------------

def discover_outcomes(analysis_dir: Path) -> dict[str, dict[str, Any]]:
    """Discover outcomes by scanning for report files and result CSVs."""
    outcomes: dict[str, dict[str, Any]] = {}

    # Match report files: *_REPORT.md, *_SUMMARY.md
    for md_file in sorted(analysis_dir.glob("*_REPORT.md")):
        name = md_file.stem.replace("_META_ANALYSIS_REPORT", "").replace("_REPORT", "")
        text = md_file.read_text(encoding="utf-8")
        stats = parse_report(text)
        stats["_source_report"] = md_file.name
        outcomes.setdefault(name, {}).update(stats)

    # Also parse META_ANALYSIS_SUMMARY.md (often has pCR data)
    summary_file = analysis_dir / "META_ANALYSIS_SUMMARY.md"
    if summary_file.exists():
        text = summary_file.read_text(encoding="utf-8")
        stats = parse_report(text)
        # Determine outcome name from content
        if "pCR" in text or "pathologic" in text.lower():
            outcome_name = "pCR"
        else:
            outcome_name = "primary"
        stats["_source_report"] = summary_file.name
        outcomes.setdefault(outcome_name, {}).update(stats)

    # Merge data from CSV tables: `tables/<outcome>_meta_analysis_results.csv`, or the older
    # flat `tables_<outcome>_meta_analysis_results.csv`. Only the flat name was read, so once a
    # project kept its tables in `tables/` every count (studies, events) and interval in them
    # was missing. A value read from a table row replaces one scraped from report prose.
    def tables(suffix: str) -> list[Path]:
        return sorted(analysis_dir.glob(f"tables_*_{suffix}.csv")) + sorted((analysis_dir / "tables").glob(f"*_{suffix}.csv"))

    def outcome_name(path: Path, suffix: str) -> str:
        stem = path.stem.removeprefix("tables_")
        return stem.removesuffix(f"_meta_analysis_{suffix}").removesuffix(f"_{suffix}")

    for csv_file in tables("results"):
        # e.g. tables/pCR_meta_analysis_results.csv -> pCR
        name = outcome_name(csv_file, "results")
        outcomes.setdefault(name, {}).update(parse_results_csv(csv_file))
        outcomes[name].setdefault("_source_csv", csv_file.name)

    # Also check summary CSVs (safety)
    for csv_file in tables("summary"):
        # Safety CSVs may contain multiple outcomes as rows
        if csv_file.exists():
            with csv_file.open(newline="", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    outcome_name = ""
                    for key in ("Outcome", "outcome", "outcome_name"):
                        if key in row and row[key]:
                            outcome_name = row[key].strip()
                            break
                    if not outcome_name:
                        continue
                    sub_stats: dict[str, Any] = {"_source_csv": csv_file.name}
                    for key in ("I2_Pct", "I2"):
                        if key in row and row[key] and row[key] != "—":
                            try:
                                sub_stats["i_squared"] = float(row[key].rstrip("%"))
                            except ValueError:
                                pass
                    for key in ("P_value", "p_value"):
                        if key in row and row[key] and row[key] != "—":
                            try:
                                sub_stats["pooled_p"] = float(row[key])
                            except ValueError:
                                pass
                    for key in ("Pooled_RR", "Pooled_HR", "Pooled_OR"):
                        if key in row and row[key] and row[key] != "—":
                            try:
                                sub_stats["pooled_effect"] = float(row[key])
                                sub_stats["effect_measure"] = key.replace("Pooled_", "")
                            except ValueError:
                                pass
                    ci_val = row.get("CI_95", "")
                    ci_match = _CI_CELL.search(ci_val)
                    if ci_match:
                        sub_stats["ci_lower"] = float(ci_match.group(1))
                        sub_stats["ci_upper"] = float(ci_match.group(2))
                    for key in ("Trials", "trials", "k"):
                        if key in row and row[key] and row[key] != "—":
                            try:
                                sub_stats["k_studies"] = int(row[key])
                            except ValueError:
                                pass
                    # Total events
                    for key in ("ICI_Events",):
                        if key in row and row[key] and row[key] != "—":
                            try:
                                ev = int(row[key])
                                ctrl_ev = 0
                                for ck in ("Control_Events",):
                                    if ck in row and row[ck] and row[ck] != "—":
                                        ctrl_ev = int(row[ck])
                                sub_stats["total_events"] = ev + ctrl_ev
                            except ValueError:
                                pass

                    outcomes.setdefault(outcome_name, {}).update(sub_stats)

    return outcomes


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Collect analysis statistics from Stage 06 for GRADE assessment."
    )
    parser.add_argument(
        "--analysis-dir",
        required=True,
        help="Path to 06_analysis/ directory",
    )
    parser.add_argument(
        "--rob-csv",
        default=None,
        help="Path to quality_rob2.csv (RoB 2 assessment)",
    )
    parser.add_argument(
        "--out",
        required=True,
        help="Output JSON path (e.g., 08_reviews/analysis_stats.json)",
    )
    args = parser.parse_args()

    analysis_dir = Path(args.analysis_dir)
    if not analysis_dir.is_dir():
        raise SystemExit(f"Analysis directory not found: {analysis_dir}")

    result: dict[str, Any] = {
        "source": str(analysis_dir),
        "outcomes": discover_outcomes(analysis_dir),
    }
    if not result["outcomes"]:
        raise SystemExit(
            f"No outcome statistics found in {analysis_dir}: this script reads *_REPORT.md, "
            "META_ANALYSIS_SUMMARY.md, tables/*_results.csv and tables/*_summary.csv. Nothing was "
            "written; an empty statistics file would make every GRADE domain read as 'no data'."
        )
    # What a GRADE suggestion needs and this run could not find, per outcome
    for stats in result["outcomes"].values():
        missing = [label for label, keys in (
            ("I-squared", ("i_squared",)), ("confidence interval", ("ci_lower", "ci_upper")),
            ("number of studies", ("k_studies",)),
        ) if any(k not in stats for k in keys)]
        if missing:
            stats["_missing"] = missing

    # RoB 2 summary
    if args.rob_csv:
        rob_path = Path(args.rob_csv)
        result["rob2_summary"] = parse_rob2_csv(rob_path)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")

    n = len(result["outcomes"])
    print(f"Collected statistics for {n} outcome(s):")
    for name, stats in result["outcomes"].items():
        keys = [k for k in stats if not k.startswith("_")]
        print(f"  {name}: {', '.join(keys)}")
        if stats.get("_missing"):
            print(f"  WARNING {name}: not found: {', '.join(stats['_missing'])}", file=sys.stderr)
    if "rob2_summary" in result:
        rob = result["rob2_summary"]
        print(
            f"  RoB 2: {rob['n_studies']} studies "
            f"({rob['n_high_risk']} high, {rob['n_some_concerns']} some concerns, "
            f"{rob['n_low_risk']} low)"
        )
    print(f"Output: {args.out}")


if __name__ == "__main__":
    main()
