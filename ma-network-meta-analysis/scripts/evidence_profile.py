#!/usr/bin/env python3
"""Evidence profile of every treatment against the reference of a network meta-analysis.

A pooled estimate versus the reference (usual care, placebo) can rest mostly on
indirect evidence, on two small trials, or on trials that enrolled one special
population. Meng et al. (BMJ 2026;395:e101057, adhesive capsulitis) is a clear example:

- shockwave versus usual care: 68% of the estimate was indirect, from 2 direct trials,
  and 6 of its 15 trials enrolled only people with diabetes;
- manipulation under anaesthesia: no trial compared it directly with usual care;
- steroid injection: 0.7 points on a 0-10 pain scale, below the minimal important
  difference.

This script puts those facts in one table for each treatment, so the manuscript and
the GRADE/CINeMA indirectness and imprecision judgements can quote them.

Inputs (nmakit writes all of them to its output folder, see nma_14_publication_figures.R):
    tables/effects_vs_reference.csv  treatment, TE, lower, upper, k_direct, is_ref
    tables/netsplit.csv              comparison ("A:B"), k, prop_direct (optional; without it the
                                     share of direct evidence is left empty and flagged, except
                                     where no trial compared the treatment with the reference)
    summary.json                     reference treatment and effect measure (optional)

Optional:
    --data FILE         the arm-level input (study, treatment, ...) used for the NMA
    --covariates FILE   a study-level CSV (study + restriction columns) joined to --data on
                        study, when the restriction columns are not in --data itself
    --restriction COL   a study-level column in --data that marks a restricted
                        population (yes/true/1); repeatable. Reports, per treatment,
                        how many of its trials carry the restriction.
    --mid VALUE         minimal important difference on the effect scale (e.g. 1 for
                        a 0-10 pain score, or 0.8 for a ratio: both 0.8 and 1.25 mean
                        the same threshold)

Usage:
    uv run evidence_profile.py --nmakit-dir 06_analysis/nmakit \
        --data 05_extraction/nma_input.csv --restriction diabetes_only --mid 1

Writes <nmakit-dir>/tables/evidence_profile.csv and evidence_profile.md (or --out).
Exit status: 0 = written; 1 = written and something is flagged with --strict;
2 = bad input.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from pathlib import Path

RATIO = {"OR", "RR", "HR", "IRR", "ROM"}
TRUE = {"1", "yes", "y", "true", "t"}
FALSE = {"0", "no", "n", "false", "f"}
UNKNOWN = {"", "na", "n/a", "nr", "nan", "null", "none", "unknown", "unclear"}
STUDY = ["study", "studlab", "study_id", "trial_id", "trial", "studyid", "author", "id"]
TREAT = ["treatment", "treat", "node", "arm", "intervention", "trt", "drug"]


def num(x) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def column(header, names, explicit=None):
    if explicit:
        if explicit not in header:
            raise ValueError(f"column '{explicit}' not in {', '.join(header)}")
        return explicit
    norm = {re.sub(r"[ .-]", "_", h.strip().lower()): h for h in header}
    return next((norm[n] for n in names if n in norm), None)


def split_comparison(label: str) -> tuple[str, str] | None:
    for sep in (":", " vs ", " vs. ", " - "):
        if sep in label:
            a, b = label.split(sep, 1)
            return a.strip(), b.strip()
    return None


def prop_direct_vs_ref(
    trt: str, ref: str, k_direct: int | None, netsplit: list[dict], split_available: bool = True
) -> float | None:
    """Share of the estimate that comes from direct evidence.

    netsplit lists only comparisons with both direct and indirect evidence. A
    comparison missing from it is wholly indirect when no trial compared the two
    treatments, and wholly direct otherwise. That reading needs the netsplit table:
    without it (``split_available=False``) a comparison with direct trials may also
    have indirect evidence, and its share is unknown (None), not 100%.
    The share is the one netmeta's netsplit reports [konig2013].
    """
    for row in netsplit:
        pair = split_comparison(row.get("comparison", ""))
        if pair and set(pair) == {trt, ref}:
            return num(row.get("prop_direct"))
    if k_direct is None:
        return None
    if k_direct == 0:
        return 0.0
    return 1.0 if split_available else None


def mid_category(te, lo, hi, mid, ratio) -> str:
    """Where the estimate sits against the null and the MID (both directions)."""
    if mid is None or None in (te, lo, hi):
        return ""
    m = abs(math.log(mid)) if ratio else abs(mid)
    if m == 0:
        return ""
    excludes_null = lo > 0 or hi < 0
    if abs(te) < m:
        return "point estimate below MID" + ("" if excludes_null else "; CI includes null")
    beyond = (lo >= m) or (hi <= -m)
    if beyond:
        return "whole CI beyond MID"
    return "point estimate beyond MID; CI crosses MID" + ("" if excludes_null else " and null")


def restriction_shares(data_rows, study_c, trt_c, cols):
    """{treatment: {col: (restricted_trials, trials, trials_with_unknown_status)}}

    A trial is restricted when a row says yes, not restricted when a row says no, and unknown when
    the cell is empty or "NA". An empty cell used to count as "not restricted", so a treatment whose
    trials had not been coded looked like one studied in unrestricted populations. Any other value
    is an input error.
    """
    by_study: dict[str, dict] = {}
    trts: dict[str, set] = {}
    for r in data_rows:
        s, t = r[study_c].strip(), r[trt_c].strip()
        trts.setdefault(t, set()).add(s)
        flags = by_study.setdefault(s, {c: None for c in cols})
        for c in cols:
            v = str(r.get(c) or "").strip().lower()
            if v in TRUE:
                flags[c] = True
            elif v in FALSE:
                flags[c] = bool(flags[c])
            elif v not in UNKNOWN:
                raise ValueError(f"restriction column '{c}', study '{s}': '{r.get(c)}' is not yes/no (1/0, true/false) or empty")
    return {
        t: {c: (sum(by_study[s][c] is True for s in ss), len(ss), sum(by_study[s][c] is None for s in ss)) for c in cols}
        for t, ss in trts.items()
    }


def fmt_effect(te, lo, hi, ratio, digits=2) -> str:
    if None in (te, lo, hi):
        return ""
    f = (lambda x: math.exp(x)) if ratio else (lambda x: x)
    return f"{f(te):.{digits}f} ({f(lo):.{digits}f} to {f(hi):.{digits}f})"


def build(vs_ref, netsplit, ref, sm, mid, shares, indirect_threshold, few_direct, share_threshold, split_available=True):
    ratio = (sm or "").upper() in RATIO
    rows = []
    for r in vs_ref:
        trt = r["treatment"]
        if trt == ref or str(r.get("is_ref", "")).upper() == "TRUE":
            continue
        te, lo, hi = num(r.get("TE")), num(r.get("lower")), num(r.get("upper"))
        k = num(r.get("k_direct"))
        k = None if k is None else int(k)
        pd = prop_direct_vs_ref(trt, ref, k, netsplit, split_available)
        flags = []
        if k == 0:
            flags.append("no direct trial vs reference")
        elif pd is None and k is not None:
            flags.append("share of direct evidence unknown (no netsplit table)")
        elif pd is not None and pd < indirect_threshold:
            flags.append(f"mostly indirect ({100 * (1 - pd):.0f}%)")
        if k is not None and 0 < k <= few_direct:
            flags.append(f"only {k} direct trial{'s' if k > 1 else ''}")
        restr = []
        for col, (n_r, n, n_unknown) in (shares.get(trt, {}) or {}).items():
            if n_r or n_unknown:
                restr.append(f"{col}: {n_r}/{n}" + (f" ({n_unknown} not recorded)" if n_unknown else ""))
            if n_r and n and n_r / n >= share_threshold:
                flags.append(f"{n_r} of {n} trials {col}")
            if n_unknown:
                flags.append(f"{col} not recorded for {n_unknown} of {n} trials")
        cat = mid_category(te, lo, hi, mid, ratio)
        if cat.startswith("point estimate below MID"):
            flags.append("below MID")
        rows.append(
            {
                "treatment": trt,
                "effect_vs_reference": fmt_effect(te, lo, hi, ratio),
                "k_direct": "" if k is None else str(k),
                "percent_direct": "" if pd is None else f"{100 * pd:.0f}",
                "percent_indirect": "" if pd is None else f"{100 * (1 - pd):.0f}",
                "restricted_populations": "; ".join(restr),
                "mid_category": cat,
                "flags": "; ".join(flags),
            }
        )
    return rows


def markdown(rows, ref, sm, mid, indirect_threshold) -> str:
    out = [f"# Evidence profile vs {ref}", ""]
    out.append(
        f"Effect measure: {sm or 'as fitted'}"
        + (f"; MID {mid:g}" if mid is not None else "; no MID given (`--mid`)")
        + f". A treatment is 'mostly indirect' when under {100 * indirect_threshold:.0f}% of its estimate comes from direct trials."
    )
    out += ["", "| Treatment | Effect (95% CI) | Direct trials | % direct | Restricted populations | Against MID | Flags |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        out.append(
            f"| {r['treatment']} | {r['effect_vs_reference']} | {r['k_direct']} | {r['percent_direct']} | "
            f"{r['restricted_populations']} | {r['mid_category']} | {r['flags']} |"
        )
    out += [
        "",
        "## How to use this",
        "",
        "- **No direct trial / mostly indirect**: the estimate depends on transitivity. Consider downgrading for "
        "indirectness or intransitivity (CINeMA), and say it in the results, e.g. \"68% of this estimate came "
        "from indirect comparisons and two trials compared it directly with usual care\".",
        "- **Few direct trials**: check the direct estimate alone (netsplit) and whether it agrees with the indirect one.",
        "- **Restricted populations**: if many of a treatment's trials enrolled one population (e.g. diabetes only), "
        "its estimate may not apply to everyone; run a sensitivity analysis without them or a meta-regression on the column.",
        "- **Below MID**: an effect that is statistically clear but smaller than patients notice. Before calling a "
        "treatment ineffective, check when it was measured (`select_timepoints.py` timing report): a fast-acting "
        "treatment measured at the end of a window can look smaller than it is.",
    ]
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--nmakit-dir", type=Path, help="nmakit output folder (holds tables/ and summary.json)")
    ap.add_argument("--vs-ref", type=Path, help="effects_vs_reference.csv (default: <nmakit-dir>/tables/)")
    ap.add_argument("--netsplit", type=Path, help="netsplit.csv (default: <nmakit-dir>/tables/)")
    ap.add_argument("--reference", help="reference treatment (default: from summary.json)")
    ap.add_argument("--sm", help="effect measure, e.g. MD, SMD, OR, RR, HR (default: from summary.json)")
    ap.add_argument("--data", type=Path)
    ap.add_argument("--study-col")
    ap.add_argument("--treatment-col")
    ap.add_argument("--covariates", type=Path, help="study-level CSV with the restriction columns, joined on study")
    ap.add_argument("--restriction", action="append", default=[])
    ap.add_argument("--mid", type=float)
    ap.add_argument("--indirect-threshold", type=float, default=0.5)
    ap.add_argument("--few-direct", type=int, default=2)
    ap.add_argument("--restriction-share", type=float, default=0.3)
    ap.add_argument("--out", type=Path, help="output folder (default: <nmakit-dir>/tables)")
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args(argv)

    try:
        base = args.nmakit_dir
        vs_path = args.vs_ref or (base / "tables" / "effects_vs_reference.csv" if base else None)
        if not vs_path or not vs_path.exists():
            raise ValueError("effects_vs_reference.csv not found: give --nmakit-dir or --vs-ref")
        ns_path = args.netsplit or (base / "tables" / "netsplit.csv" if base else None)
        if args.netsplit and not args.netsplit.exists():
            raise ValueError(f"--netsplit file not found: {args.netsplit}")
        summary = {}
        if base and (base / "summary.json").exists():
            summary = json.loads((base / "summary.json").read_text(encoding="utf-8"))
        vs_ref = read_csv(vs_path)
        netsplit = read_csv(ns_path) if ns_path and ns_path.exists() else []
        ref = args.reference or summary.get("reference") or next(
            (r["treatment"] for r in vs_ref if str(r.get("is_ref", "")).upper() == "TRUE"), None
        )
        if not ref:
            raise ValueError("reference treatment unknown: give --reference")
        sm = args.sm or summary.get("sm")
        if args.mid is not None and (sm or "").upper() in RATIO and args.mid <= 0:
            raise ValueError("a ratio MID must be positive, e.g. 0.8 or 1.25")
        shares = {}
        if args.data:
            data = read_csv(args.data)
            header = list(data[0].keys()) if data else []
            sc = column(header, STUDY, args.study_col)
            tc = column(header, TREAT, args.treatment_col)
            if not sc or not tc:
                raise ValueError("--data needs study and treatment columns (or --study-col / --treatment-col)")
            if args.covariates:
                cov = read_csv(args.covariates)
                cov_header = list(cov[0].keys()) if cov else []
                csc = column(cov_header, STUDY)
                if not csc:
                    raise ValueError("--covariates needs a study column")
                by = {r[csc].strip(): r for r in cov}
                unmatched = sorted({r[sc].strip() for r in data} - set(by))
                if unmatched:
                    raise ValueError(f"--covariates has no row for: {', '.join(unmatched[:5])}")
                for r in data:
                    for c in cov_header:
                        if c != csc:
                            r.setdefault(c, by[r[sc].strip()].get(c, ""))
                header = header + [c for c in cov_header if c not in header and c != csc]
            missing = [c for c in args.restriction if c not in header]
            if missing:
                raise ValueError(f"restriction column(s) not in --data: {', '.join(missing)}")
            shares = restriction_shares(data, sc, tc, args.restriction)
        elif args.restriction:
            raise ValueError("--restriction needs --data")
    except (ValueError, OSError, json.JSONDecodeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    split_available = bool(ns_path and ns_path.exists())
    rows = build(
        vs_ref, netsplit, ref, sm, args.mid, shares, args.indirect_threshold, args.few_direct, args.restriction_share,
        split_available,
    )
    out = args.out or (base / "tables" if base else vs_path.parent)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "evidence_profile.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["treatment"])
        wr.writeheader()
        wr.writerows(rows)
    (out / "evidence_profile.md").write_text(markdown(rows, ref, sm, args.mid, args.indirect_threshold), encoding="utf-8")
    flagged = [r for r in rows if r["flags"]]
    for r in flagged:
        print(f"{r['treatment']}: {r['flags']}")
    print(f"wrote {out / 'evidence_profile.md'}")
    if not split_available:
        print(
            "note: no netsplit.csv, so % direct is known only where no trial compared the treatment with the "
            "reference (0%); it is left empty and flagged for the others"
        )
    elif not netsplit:
        print("note: netsplit.csv has no split comparisons (no closed loops), so % direct is 0 or 100")
    return 1 if args.strict and flagged else 0


if __name__ == "__main__":
    sys.exit(main())
