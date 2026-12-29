#!/usr/bin/env python3
"""Pick one assessment time per study, arm, outcome and prespecified time window.

Trials report the same outcome at several times (2, 6, 12, 26 weeks...). A network
meta-analysis needs one value per arm and window, chosen by a rule fixed in the
protocol. Meng et al. (BMJ 2026;395:e101057) used two windows (up to 3 months, and
3 to 6 months) and took the assessment closest to the window's target time.

That rule has a known blind spot: a treatment that acts fast and fades (for example a
steroid injection) looks weaker when its trials are read at the tail of the window,
and treatments whose trials measure at different times are not compared at the same
moment. So besides the selected datasets this script reports:

- where each treatment's chosen times sit (median week per treatment and window),
  flagging treatments whose median differs from the rest of the network;
- how many arms had more than one assessment in the window, and how many change when
  the rule changes (``--alt-rules`` writes the same data under other rules, ready to
  run as a sensitivity analysis);
- trials whose arms share no assessment time in a window (within a trial every arm
  is read at the same time: the rule chooses among the times all arms report);
- rows whose time could not be read, and rows whose time lies in no window, listed
  instead of silently dropped.

Input: a long CSV with one row per arm and assessment (the shape of
``05_extraction/extraction.csv`` or an nmakit arm-level file). Columns are found by
name: study (study / study_id / trial_id), treatment (treatment / arm / arm_label /
node), outcome (outcome / outcome_id, optional) and timepoint (timepoint / time /
week / weeks). Every other column is passed through unchanged.

Times may be written as "6 weeks", "6 wk", "12w", "3 months", "3 mo", "day 10",
"10 d", "1 year", "6" (a bare number uses ``--bare-unit``, default weeks), or ranges
such as "8-12 weeks" (the midpoint is used).

Usage:
    uv run select_timepoints.py --input 05_extraction/extraction.csv \
        --window short:0-13:13 --window mid:13-26:26 \
        --out-dir 05_extraction/timepoints --alt-rules earliest,latest

    ``--window NAME:LOW-HIGH:TARGET`` in weeks. LOW is exclusive except for the first
    window (0 is included), HIGH is inclusive, so 0-13 and 13-26 do not overlap.

Outputs (in --out-dir):
    <window>.csv                 selected rows (rule = --rule), input columns plus
                                 window, timepoint_weeks, n_candidates
    <window>__<rule>.csv         the same under each --alt-rules rule
    timepoint_selection.csv      one line per study/arm/outcome/window: every
                                 candidate time and the time each rule chose
    timepoint_report.md          timing by treatment, rule sensitivity, unread times
    timepoint_summary.json       counts and flags, read by the methods gate (Stage 05)

Exit status: 0 = done; 1 = done but there are flags (timing imbalance, unread
times, trials whose arms share no time, or arms with no assessment in a
window) and ``--strict`` was given. Rows whose time lies outside every window
are counted and listed (a trial may well report later times) but are no flag;
2 = bad input, including two rows for the same study, treatment, outcome and
time (nothing is written: one of them would be dropped).
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path

WEEKS_PER = {
    "d": 1 / 7,
    "day": 1 / 7,
    "days": 1 / 7,
    "w": 1.0,
    "wk": 1.0,
    "wks": 1.0,
    "week": 1.0,
    "weeks": 1.0,
    "m": 52.0 / 12,
    "mo": 52.0 / 12,
    "mos": 52.0 / 12,
    "mon": 52.0 / 12,
    "month": 52.0 / 12,
    "months": 52.0 / 12,
    "y": 52.0,
    "yr": 52.0,
    "yrs": 52.0,
    "year": 52.0,
    "years": 52.0,
}

ALIASES = {
    "study": ["study", "study_id", "studlab", "trial_id", "trial", "studyid"],
    "treatment": ["treatment", "node", "arm", "arm_label", "treat", "intervention", "arm_id"],
    "outcome": ["outcome", "outcome_id", "outcome_name", "endpoint"],
    "timepoint": ["timepoint", "time_point", "time", "week", "weeks", "followup", "follow_up"],
}

RULES = ("closest", "earliest", "latest")

NUM = r"(\d+(?:\.\d+)?)"
UNIT = r"(days?|d|weeks?|wks?|wk|w|months?|mos?|mon|m|years?|yrs?|yr|y)"
RE_RANGE = re.compile(rf"^{NUM}\s*(?:-|–|to)\s*{NUM}\s*{UNIT}?$")
RE_UNIT_FIRST = re.compile(rf"^{UNIT}\s*{NUM}$")
RE_NUM_UNIT = re.compile(rf"^{NUM}\s*{UNIT}?$")


def parse_weeks(text: str, bare_unit: str = "weeks") -> float | None:
    """Return the time in weeks, or None when it cannot be read."""
    if text is None:
        return None
    s = str(text).strip().lower()
    s = re.sub(r"^(at|after|follow[- ]?up|fu)\s*:?\s*", "", s)
    s = re.sub(r"\s*(post[- ]?(treatment|injection|intervention|randomi[sz]ation)|after .*)$", "", s)
    s = s.replace(",", ".").strip()
    if not s:
        return None
    bare = WEEKS_PER[bare_unit]
    m = RE_RANGE.match(s)
    if m:
        lo, hi, unit = float(m.group(1)), float(m.group(2)), m.group(3)
        return (lo + hi) / 2 * (WEEKS_PER[unit] if unit else bare)
    m = RE_UNIT_FIRST.match(s)
    if m:
        return float(m.group(2)) * WEEKS_PER[m.group(1)]
    m = RE_NUM_UNIT.match(s)
    if m:
        unit = m.group(2)
        return float(m.group(1)) * (WEEKS_PER[unit] if unit else bare)
    return None


@dataclass(frozen=True)
class Window:
    name: str
    low: float
    high: float
    target: float
    first: bool = False

    def contains(self, weeks: float) -> bool:
        above = weeks >= self.low if self.first else weeks > self.low
        return above and weeks <= self.high


def parse_window(spec: str) -> Window:
    m = re.match(rf"^([A-Za-z0-9_.-]+):{NUM}-{NUM}:{NUM}$", spec.strip())
    if not m:
        raise ValueError(f"window '{spec}' is not NAME:LOW-HIGH:TARGET (weeks), e.g. short:0-13:13")
    name, low, high, target = m.group(1), float(m.group(2)), float(m.group(3)), float(m.group(4))
    if not low < high:
        raise ValueError(f"window '{name}': LOW must be below HIGH")
    if not low <= target <= high:
        raise ValueError(f"window '{name}': TARGET must lie inside LOW-HIGH")
    return Window(name, low, high, target)


def prepare_windows(specs: list[str]) -> list[Window]:
    wins = sorted((parse_window(s) for s in specs), key=lambda w: w.low)
    if len({w.name for w in wins}) != len(wins):
        raise ValueError("window names must be unique")
    for a, b in zip(wins, wins[1:]):
        if b.low < a.high:
            raise ValueError(f"windows '{a.name}' and '{b.name}' overlap")
    return [Window(w.name, w.low, w.high, w.target, first=(i == 0)) for i, w in enumerate(wins)]


def pick(times: list[float], rule: str, target: float, tie: str = "later") -> float:
    """Choose one time from the candidates under a rule."""
    if rule == "earliest":
        return min(times)
    if rule == "latest":
        return max(times)
    best = min(abs(t - target) for t in times)
    tied = [t for t in times if abs(t - target) - best < 1e-9]
    return max(tied) if tie == "later" else min(tied)


def find_column(header: list[str], role: str, explicit: str | None) -> str | None:
    if explicit:
        if explicit not in header:
            raise ValueError(f"column '{explicit}' not found; columns are {', '.join(header)}")
        return explicit
    norm = {re.sub(r"[ .-]", "_", h.strip().lower()): h for h in header}
    for alias in ALIASES[role]:
        if alias in norm:
            return norm[alias]
    return None


def fmt(x: float | None) -> str:
    if x is None:
        return ""
    return f"{x:.1f}".rstrip("0").rstrip(".")


def select(rows, cols, windows, rule, alt_rules, tie, bare_unit):
    """Group rows, pick per window. Returns (selected, selection_log, unread, missing)."""
    study_c, trt_c, out_c, time_c = cols
    unread = []
    groups: dict[tuple, list[tuple[float, dict]]] = {}
    arms: set[tuple] = set()
    for i, row in enumerate(rows, start=2):
        key = (row[study_c].strip(), row[trt_c].strip(), row[out_c].strip() if out_c else "")
        arms.add(key)
        weeks = parse_weeks(row.get(time_c, ""), bare_unit)
        if weeks is None:
            unread.append((i, key, row.get(time_c, "")))
            continue
        for w in windows:
            if w.contains(weeks):
                groups.setdefault((w.name,) + key, []).append((weeks, row))
                break
    rules = (rule,) + tuple(alt_rules)
    selected = {r: {w.name: [] for w in windows} for r in rules}
    log = []
    trials: dict[tuple, list[tuple]] = {}
    for key in sorted(arms):
        trials.setdefault((key[0], key[2]), []).append(key)
    for w in windows:
        for (study, outcome), keys in sorted(trials.items()):
            cands = {k: groups.get((w.name,) + k, []) for k in keys}
            present = [k for k in keys if cands[k]]
            # Arms of one trial must be read at the same time, or the contrast compares
            # two moments. Choose from the times every arm reports; only when there is
            # none fall back to a separate choice per arm, and say so.
            sets = [{round(t, 2) for t, _ in cands[k]} for k in present]
            shared = sorted(set.intersection(*sets)) if sets else []
            for k in keys:
                times = sorted({t for t, _ in cands[k]})
                entry = {
                    "window": w.name,
                    "study": k[0],
                    "treatment": k[1],
                    "outcome": k[2],
                    "candidates_weeks": ";".join(fmt(t) for t in times),
                    "same_time_as_other_arms": "",
                }
                if not times:
                    for r in rules:
                        entry[f"{r}_weeks"] = ""
                    entry["rules_agree"] = ""
                    log.append(entry)
                    continue
                if len(present) > 1:
                    entry["same_time_as_other_arms"] = "yes" if shared else "no"
                chosen = {}
                for r in rules:
                    t = pick(shared if shared else times, r, w.target, tie)
                    t = min(times, key=lambda x: abs(x - t))
                    chosen[r] = t
                    entry[f"{r}_weeks"] = fmt(t)
                    row = next(rw for tt, rw in cands[k] if tt == t)
                    out = dict(row)
                    out.update(window=w.name, timepoint_weeks=fmt(t), n_candidates=str(len(times)))
                    selected[r][w.name].append(out)
                entry["rules_agree"] = "yes" if len(set(chosen.values())) == 1 else "no"
                log.append(entry)
    missing = [e for e in log if not e["candidates_weeks"]]
    return selected, log, unread, missing


def repeated_rows(rows, cols, bare_unit):
    """Rows that share study, treatment, outcome and time: [(key, weeks, [line numbers])].

    One row is kept per arm and time, so a second row with the same key would be
    dropped without a word: two arms of a trial given the same treatment label
    (two doses mapped to one node), or one arm entered twice (two analysis sets,
    two scales under one outcome name).
    """
    study_c, trt_c, out_c, time_c = cols
    seen: dict[tuple, list[int]] = {}
    for i, row in enumerate(rows, start=2):
        weeks = parse_weeks(row.get(time_c, ""), bare_unit)
        if weeks is None:
            continue
        key = (row[study_c].strip(), row[trt_c].strip(), row[out_c].strip() if out_c else "", round(weeks, 2))
        seen.setdefault(key, []).append(i)
    return [(k[:3], k[3], lines) for k, lines in seen.items() if len(lines) > 1]


def outside_windows(rows, cols, windows, bare_unit):
    """Rows whose time was read but lies in no window: [(line, key, raw time, weeks)].

    Such a row is in no output file. It used to leave no trace either: an arm
    assessed only at week 27 with windows up to 26 appeared as "no assessment in a
    window", and an arm with one assessment inside and three outside showed nothing.
    """
    study_c, trt_c, out_c, time_c = cols
    out = []
    for i, row in enumerate(rows, start=2):
        weeks = parse_weeks(row.get(time_c, ""), bare_unit)
        if weeks is not None and not any(w.contains(weeks) for w in windows):
            key = (row[study_c].strip(), row[trt_c].strip(), row[out_c].strip() if out_c else "")
            out.append((i, key, row.get(time_c, ""), weeks))
    return out


def timing_by_treatment(log, windows, rule, imbalance_weeks):
    """Median chosen week per treatment and window, with an imbalance flag."""
    out = []
    for w in windows:
        per: dict[str, list[float]] = {}
        for e in log:
            if e["window"] == w.name and e[f"{rule}_weeks"]:
                per.setdefault(e["treatment"], []).append(float(e[f"{rule}_weeks"]))
        for trt, vals in sorted(per.items()):
            rest = [v for t, vs in per.items() if t != trt for v in vs]
            med = statistics.median(vals)
            rest_med = statistics.median(rest) if rest else None
            gap = None if rest_med is None else med - rest_med
            out.append(
                {
                    "window": w.name,
                    "treatment": trt,
                    "arms": len(vals),
                    "median_weeks": med,
                    "range": (min(vals), max(vals)),
                    "rest_median": rest_med,
                    "gap": gap,
                    "flag": gap is not None and abs(gap) >= imbalance_weeks,
                }
            )
    return out


def write_csv(path: Path, rows: list[dict], header: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=header, extrasaction="ignore")
        wr.writeheader()
        wr.writerows(rows)


def report(windows, rule, alt_rules, log, timing, unread, missing, imbalance_weeks, outside=()) -> str:
    lines = ["# Time-point selection", ""]
    lines.append(f"Primary rule: **{rule}**" + (f"; sensitivity rules: {', '.join(alt_rules)}" if alt_rules else ""))
    lines.append("")
    lines.append("| Window | Weeks | Target |")
    lines.append("|---|---|---|")
    for w in windows:
        lo = f"{fmt(w.low)} (incl.)" if w.first else f">{fmt(w.low)}"
        lines.append(f"| {w.name} | {lo} to {fmt(w.high)} | {fmt(w.target)} |")
    lines += ["", "## When each treatment was measured", ""]
    lines.append(
        f"Median of the chosen assessment times. A treatment is flagged when its median is "
        f"{fmt(imbalance_weeks)} weeks or more from the median of all other arms in the window: "
        "its estimate then compares it with the others at a different moment, which favours "
        "or penalises it if its effect changes over time (fast onset and fading, slow build-up)."
    )
    lines += ["", "| Window | Treatment | Arms | Median week | Range | Others' median | Gap | Flag |", "|---|---|---|---|---|---|---|---|"]
    for t in timing:
        gap = "" if t["gap"] is None else f"{t['gap']:+.1f}"
        lines.append(
            f"| {t['window']} | {t['treatment']} | {t['arms']} | {fmt(t['median_weeks'])} | "
            f"{fmt(t['range'][0])}–{fmt(t['range'][1])} | {fmt(t['rest_median'])} | "
            f"{gap} | {'⚠️ timing' if t['flag'] else ''} |"
        )
    lines += ["", "## Rule sensitivity", ""]
    for w in windows:
        ent = [e for e in log if e["window"] == w.name and e["candidates_weeks"]]
        multi = [e for e in ent if ";" in e["candidates_weeks"]]
        changed = [e for e in ent if e["rules_agree"] == "no"]
        lines.append(
            f"- **{w.name}**: {len(ent)} arms with an assessment, {len(multi)} with more than one; "
            + (f"{len(changed)} change under another rule." if alt_rules else "no sensitivity rule given.")
        )
        for e in changed[:20]:
            picks = ", ".join(f"{r} {e[f'{r}_weeks']}" for r in (rule,) + tuple(alt_rules))
            lines.append(f"  - {e['study']} / {e['treatment']}{' / ' + e['outcome'] if e['outcome'] else ''}: weeks {e['candidates_weeks']} → {picks}")
        if len(changed) > 20:
            lines.append(f"  - … and {len(changed) - 20} more (see timepoint_selection.csv)")
    if alt_rules:
        lines += [
            "",
            "Run the analysis again on each `<window>__<rule>.csv` and report it as a sensitivity "
            "analysis. If a treatment's effect moves across the MID between rules, say that its "
            "estimate depends on when it was measured.",
        ]
    lines += ["", "## Trials whose arms have no common time", ""]
    split = [e for e in log if e["same_time_as_other_arms"] == "no"]
    if split:
        lines.append(
            "Within these trials the arms were not assessed at a shared time inside the window, so "
            "each arm got its own time and the trial's contrast mixes two moments. Check the paper "
            "for a common time, or leave the trial out of this window in a sensitivity analysis."
        )
        lines.append("")
        for e in split:
            lines.append(f"- {e['window']}: {e['study']} / {e['treatment']}{' / ' + e['outcome'] if e['outcome'] else ''}: weeks {e['candidates_weeks']} (chose {e[f'{rule}_weeks']})")
    else:
        lines.append("None: every trial's arms were read at the same time.")
    lines += ["", "## Arms with no assessment in a window", ""]
    if missing:
        for e in missing[:40]:
            lines.append(f"- {e['window']}: {e['study']} / {e['treatment']}{' / ' + e['outcome'] if e['outcome'] else ''}")
        if len(missing) > 40:
            lines.append(f"- … and {len(missing) - 40} more")
    else:
        lines.append("None.")
    lines += ["", "## Assessments outside every window", ""]
    if outside:
        lines.append(
            f"{len(outside)} row(s) have a time that was read and lies in no window, so they are in no output "
            "file. Check that the windows cover the times the protocol means to analyse."
        )
        lines.append("")
        for i, key, raw, weeks in outside[:40]:
            lines.append(f"- line {i}: {' / '.join(k for k in key if k)}: `{raw}` (week {fmt(weeks)})")
        if len(outside) > 40:
            lines.append(f"- … and {len(outside) - 40} more")
    else:
        lines.append("None.")
    lines += ["", "## Times that could not be read", ""]
    if unread:
        for i, key, raw in unread:
            lines.append(f"- line {i}: {key[0]} / {key[1]}: `{raw}`")
        lines.append("")
        lines.append("Fix them in the extraction (e.g. `12 weeks`, `3 months`, `day 10`) and run again.")
    else:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--input", required=True, type=Path)
    ap.add_argument("--window", action="append", required=True, help="NAME:LOW-HIGH:TARGET in weeks (repeatable)")
    ap.add_argument("--rule", default="closest", choices=RULES)
    ap.add_argument("--alt-rules", default="", help="comma-separated extra rules for sensitivity (earliest,latest,closest)")
    ap.add_argument("--tie", default="later", choices=("later", "earlier"), help="closest rule: which of two equally close times to take")
    ap.add_argument("--bare-unit", default="weeks", choices=("days", "weeks", "months"), help="unit of a time written as a bare number")
    ap.add_argument("--imbalance-weeks", type=float, default=4.0, help="flag a treatment whose median time is this far from the others")
    ap.add_argument("--study-col")
    ap.add_argument("--treatment-col")
    ap.add_argument("--outcome-col")
    ap.add_argument("--time-col")
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--strict", action="store_true", help="exit 1 when anything is flagged")
    args = ap.parse_args(argv)

    try:
        windows = prepare_windows(args.window)
        alt = [r.strip() for r in args.alt_rules.split(",") if r.strip()]
        bad = [r for r in alt if r not in RULES]
        if bad:
            raise ValueError(f"unknown rule(s) {', '.join(bad)}; choose from {', '.join(RULES)}")
        alt = [r for r in dict.fromkeys(alt) if r != args.rule]
        with args.input.open(newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            header = list(reader.fieldnames or [])
            rows = list(reader)
        cols = (
            find_column(header, "study", args.study_col),
            find_column(header, "treatment", args.treatment_col),
            find_column(header, "outcome", args.outcome_col),
            find_column(header, "timepoint", args.time_col),
        )
        for role, c in zip(("study", "treatment", None, "timepoint"), cols):
            if role and c is None:
                raise ValueError(f"no {role} column found (tried {', '.join(ALIASES[role])}); name it with --{role.replace('timepoint', 'time')}-col")
    except (ValueError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    repeats = repeated_rows(rows, cols, args.bare_unit)
    if repeats:
        print(f"error: {len(repeats)} arm(s) have more than one row at the same time; one row per study, "
              "treatment, outcome and time is selected, so the others would be dropped:", file=sys.stderr)
        for key, weeks, lines in repeats[:20]:
            print(f"  lines {', '.join(map(str, lines))}: {' / '.join(k for k in key if k)} at week {fmt(weeks)}", file=sys.stderr)
        print("Give the arms distinct labels (--treatment-col), combine arms that share a node before selecting, name the "
              "outcome column (--outcome-col) or keep one analysis set per outcome.", file=sys.stderr)
        return 2

    selected, log, unread, missing = select(rows, cols, windows, args.rule, alt, args.tie, args.bare_unit)
    timing = timing_by_treatment(log, windows, args.rule, args.imbalance_weeks)
    outside = outside_windows(rows, cols, windows, args.bare_unit)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    out_header = header + [c for c in ("window", "timepoint_weeks", "n_candidates") if c not in header]
    for r, per_win in selected.items():
        for wname, rws in per_win.items():
            name = f"{wname}.csv" if r == args.rule else f"{wname}__{r}.csv"
            write_csv(args.out_dir / name, rws, out_header)
    log_header = ["window", "study", "treatment", "outcome", "candidates_weeks", "same_time_as_other_arms"] + [f"{r}_weeks" for r in (args.rule, *alt)] + ["rules_agree"]
    write_csv(args.out_dir / "timepoint_selection.csv", log, log_header)
    (args.out_dir / "timepoint_report.md").write_text(
        report(windows, args.rule, alt, log, timing, unread, missing, args.imbalance_weeks, outside), encoding="utf-8"
    )

    flagged = [t for t in timing if t["flag"]]
    split_keys = sorted({(e["window"], e["study"], e["outcome"]) for e in log if e["same_time_as_other_arms"] == "no"})
    summary = {
        "input": str(args.input),
        "windows": args.window,
        "rule": args.rule,
        "alt_rules": alt,
        "rows": len(rows),
        "unread": len(unread),
        "outside_windows": len(outside),
        "arms_without_assessment": len(missing),
        "split_trials": [{"window": w, "study": s, "outcome": o} for w, s, o in split_keys],
        "timing_imbalance": [
            {"window": t["window"], "treatment": t["treatment"], "median_weeks": round(t["median_weeks"], 1),
             "rest_median": round(t["rest_median"], 1)}
            for t in flagged
        ],
    }
    (args.out_dir / "timepoint_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    for w in windows:
        n = len(selected[args.rule][w.name])
        print(f"{w.name}: {n} arm rows selected -> {args.out_dir / (w.name + '.csv')}")
    if flagged:
        print("timing imbalance: " + "; ".join(f"{t['treatment']} ({t['window']}, median week {fmt(t['median_weeks'])} vs {fmt(t['rest_median'])})" for t in flagged))
    if unread:
        print(f"{len(unread)} row(s) with a time that could not be read (see timepoint_report.md)")
    if outside:
        print(f"{len(outside)} row(s) with a time outside every window are in no output file (see timepoint_report.md)")
    print(f"report: {args.out_dir / 'timepoint_report.md'}")
    if split_keys:
        print(f"{len(split_keys)} trial(s) whose arms share no time in a window (see timepoint_report.md)")
    return 1 if args.strict and (flagged or unread or missing or split_keys) else 0


if __name__ == "__main__":
    sys.exit(main())
