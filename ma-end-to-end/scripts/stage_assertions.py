#!/usr/bin/env python3
"""Stage assertions: data-integrity checks run at the stage that produces the data.

The stage gates for 02-04 and 09 only checked that a file exists, and the strong
checks (search audit, PRISMA reconciliation, full-text adjudication, GRADE rows)
ran only in the Stage 10 report, after everything downstream was built on the
error. Each assertion here has an ID, a stage, the rule it enforces and how to
fix a failure. `ASSERTIONS` is the catalogue; tests require one seeded defect per
ID, so a check cannot silently stop firing.

The methods gate (methods_gate.py) checks methods content against the protocol;
this module checks that the data are complete, consistent and traceable.

Usage:
    uv run stage_assertions.py --root projects/<name> --stage 03
    uv run stage_assertions.py --root projects/<name> --all            # every stage reached
    uv run stage_assertions.py --root ... --all --advance-only         # hooks
    uv run stage_assertions.py --catalogue                             # print the catalogue (markdown)

Exit status: 0 = pass; 1 = an assertion failed; 2 = bad input.
A stage whose input files do not exist yet is "not reached", not failed.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
for directory in ("ma-end-to-end/scripts", "ma-search-bibliography/scripts", "ma-manuscript-quarto/scripts",
                  "ma-screening-quality/scripts"):
    if str(REPO / directory) not in sys.path:
        sys.path.insert(0, str(REPO / directory))

STAGES = ("02", "03", "04", "05", "08", "09")
KAPPA_MIN = 0.60

# id: (stage, rule, fix)
ASSERTIONS: dict[str, tuple[str, str, str]] = {
    "A02.1": ("02", "Every active search round has a valid search audit; PubMed and Scopus searches are complete "
              "and match their archived exports",
              "run_multi_db_search.py, then search_audit.py --round <round>"),
    "A02.2": ("02", "Each round's deduplicated bibliography exists, is not empty, and has no more records than "
              "the databases returned",
              "rerun dedupe_bib.py on that round's exports; check db_counts.csv"),
    "A03.1": ("03", "Every deduplicated record has exactly one resolved screening decision, and no decision refers "
              "to a record outside the search",
              "screen the missing records; remove decisions for unknown IDs"),
    "A03.2": ("03", "Two independent reviewers decided every record",
              "run the second reviewer (ai_screen.py with the other reviewer role)"),
    "A03.3": ("03", f"Agreement between the two reviewers is Cohen's kappa >= {KAPPA_MIN:.2f}",
              "recalibrate the criteria on a pilot set, then re-screen; report the kappa"),
    "A03.4": ("03", "Every disagreement between reviewers has a final decision (and a note, where the file "
              "has a resolution column)",
              "fill Final_Decision (and the resolution note) for each conflict"),
    "A04.1": ("04", "Every record advanced at screening (include/unclear) or found in other sources has a "
              "full-text decision, and every full-text decision traces back to one",
              "add the missing reports to fulltext_decisions.csv, or declare hand-searched reports in "
              "04_fulltext/other_sources.csv"),
    "A04.2": ("04", "Full-text decisions are resolved, exclusions carry a reason code, reviewer conflicts are "
              "adjudicated, and the manifest lists the same reports",
              "fill FT_Final_Decision / FT_Exclusion_Code / FT_Adjudication_Reason; rebuild manifest.csv"),
    "A04.3": ("04", "At least one report is included", "revisit eligibility or the search"),
    "A05.1": ("05", "Every included report is extracted, and every extracted row links to an included report",
              "extract the missing reports; map secondary reports in 05_extraction/study_map.csv"),
    "A05.2": ("05", "Extracted numbers are internally possible: counts are non-negative whole numbers, events do "
              "not exceed the arm size, SDs and SEs are positive, estimates lie inside their CIs, ratio "
              "measures are positive, percentages are 0-100 and P values 0-1",
              "re-read the source for the flagged cells"),
    "A05.3": ("05", "Every extracted study says where its numbers came from (page, table or figure)",
              "fill source_locator (or page_reference in 05_extraction/source.csv)"),
    "A08.1": ("08", "Every GRADE/CINeMA row names its outcome, a valid certainty and the reasons for it",
              "complete 08_reviews/grade_summary.csv"),
    "A08.2": ("08", "Risk of bias is judged for every included study, with valid judgements",
              "complete the RoB 2 / ROBINS-I table for the missing studies"),
    "A09.1": ("09", "The PRISMA checklist (PRISMA-NMA for NMA) has a location for every item",
              "fill the checklist in 07_manuscript/ or 09_qa/"),
    "A09.2": ("09", "The PRISMA flow counts reconcile from search to included studies",
              "uv run ma-manuscript-quarto/scripts/prisma_flow.py --root <project> and fix what it lists"),
}

ROB_VALUES = {"low", "some concerns", "high", "moderate", "serious", "critical", "no information",
              "low risk", "high risk", "unclear", "unclear risk"}


# ---------------------------------------------------------------- helpers

def _read_csv(path: Path) -> tuple[list[str], list[dict]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


def _col(fields: list[str], *names: str) -> str | None:
    norm = {f.casefold().replace("_", "").replace(" ", ""): f for f in fields}
    for name in names:
        hit = norm.get(name.casefold().replace("_", "").replace(" ", ""))
        if hit:
            return hit
    return None


def _num(value) -> float | None:
    try:
        text = str(value).strip().replace(",", "")
        return float(text) if text and text.upper() not in {"NA", "NR", "N/A", "NAN", "-"} else None
    except ValueError:
        return None


def load_protocol(root: Path) -> dict:
    path = root / "01_protocol/pico.yaml"
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def active_rounds(root: Path) -> list[Path]:
    from search_audit import executed_search_rounds
    return executed_search_rounds(root)[0]


def screening_files(root: Path) -> list[Path]:
    return [root / "03_screening" / r.name / "decisions.csv" for r in active_rounds(root)]


def included_reports(root: Path) -> set[str]:
    from validate_stage_transition import load_fulltext_decisions
    decisions, _ = load_fulltext_decisions(root / "04_fulltext/fulltext_decisions.csv")
    return {rid for rid, d in decisions.items() if d == "include"}


# ---------------------------------------------------------------- 02 search

def check_search(root: Path, protocol: dict) -> list[tuple[str, str]]:
    from final_qa_report import check_searches
    from validate_stage_transition import load_db_total, read_bib_ids
    out = [("A02.1", i) for i in check_searches(root, protocol, "all")]
    for rnd in active_rounds(root):
        bib = rnd / "dedupe.bib"
        if not bib.is_file():
            out.append(("A02.2", f"{rnd.name}: missing dedupe.bib"))
            continue
        n = len(read_bib_ids(bib))
        total = load_db_total(rnd / "db_counts.csv")
        if n == 0:
            out.append(("A02.2", f"{rnd.name}: dedupe.bib has no records"))
        elif total is not None and n > total:
            out.append(("A02.2", f"{rnd.name}: {n} deduplicated records but the databases returned only {total}"))
    return out


# ---------------------------------------------------------------- 03 screening

REVIEWER_COLS = (("Reviewer1_Decision", "Reviewer2_Decision"), ("decision_A", "decision_B"),
                 ("reviewer_a", "reviewer_b"))


def check_screening(root: Path, protocol: dict) -> list[tuple[str, str]]:
    from dual_review_agreement import compute_agreement
    from prisma_flow import read_selection
    from validate_stage_transition import read_bib_ids
    out = []
    for rnd in active_rounds(root):
        path = root / "03_screening" / rnd.name / "decisions.csv"
        if not path.is_file():
            out.append(("A03.1", f"{rnd.name}: missing 03_screening/{rnd.name}/decisions.csv"))
            continue
        decisions, issues = read_selection(path, "final_decision")
        out += [("A03.1", f"{rnd.name}: {i}") for i in issues]
        records = read_bib_ids(rnd / "dedupe.bib")
        missing, extra = records - decisions.keys(), decisions.keys() - records
        if missing:
            out.append(("A03.1", f"{rnd.name}: {len(missing)} record(s) without a decision, e.g. {', '.join(sorted(missing)[:3])}"))
        if extra:
            out.append(("A03.1", f"{rnd.name}: {len(extra)} decision(s) for records not in dedupe.bib, e.g. {', '.join(sorted(extra)[:3])}"))

        fields, rows = _read_csv(path)
        pair = next(((a, b) for a, b in ((_col(fields, x), _col(fields, y)) for x, y in REVIEWER_COLS) if a and b), None)
        if not pair:
            out.append(("A03.2", f"{rnd.name}: no second reviewer column (expected Reviewer1_Decision and Reviewer2_Decision)"))
            continue
        a_vals = [(r.get(pair[0]) or "").strip().lower() for r in rows]
        b_vals = [(r.get(pair[1]) or "").strip().lower() for r in rows]
        blank = sum(1 for a, b in zip(a_vals, b_vals) if not a or not b)
        if blank:
            out.append(("A03.2", f"{rnd.name}: {blank} record(s) lack a decision from one of the two reviewers"))
        try:
            agreement, kappa = compute_agreement(a_vals, b_vals)[:2]
            if agreement < 1 and kappa < KAPPA_MIN:  # perfect agreement on one label leaves kappa undefined
                out.append(("A03.3", f"{rnd.name}: Cohen's kappa {kappa:.2f} is below {KAPPA_MIN:.2f}"))
        except ValueError as exc:
            out.append(("A03.3", f"{rnd.name}: kappa cannot be computed ({exc})"))
        final = _col(fields, "final_decision")
        note = _col(fields, "resolution", "resolution_note", "conflict_resolution", "adjudication_reason",
                    "Final_Reason", "final_reason")
        unresolved = []
        for row, a, b in zip(rows, a_vals, b_vals):
            if a and b and a != b:
                if not final or not (row.get(final) or "").strip() or (note and not (row.get(note) or "").strip()):
                    unresolved.append((row.get(_col(fields, "record_id", "recordid") or "", "") or "?").strip())
        if unresolved:
            out.append(("A03.4", f"{rnd.name}: {len(unresolved)} reviewer conflict(s) without a final decision and "
                                 f"resolution note, e.g. {', '.join(unresolved[:3])}"))
    return out


# ---------------------------------------------------------------- 04 full text

def check_fulltext_stage(root: Path, protocol: dict) -> list[tuple[str, str]]:
    from prisma_flow import read_other_sources, read_selection
    from validate_stage_transition import load_fulltext_decisions, load_manifest_ids
    out = []
    decisions, issues = load_fulltext_decisions(root / "04_fulltext/fulltext_decisions.csv")
    out += [("A04.2", i) for i in issues]
    manifest, problem = load_manifest_ids(root / "04_fulltext/manifest.csv")
    if problem or manifest != decisions.keys():
        diff = problem or f"{len(decisions.keys() - manifest)} decision(s) not in the manifest, " \
                          f"{len(manifest - decisions.keys())} manifest report(s) without a decision"
        out.append(("A04.2", f"manifest.csv does not match fulltext_decisions.csv ({diff})"))
    advanced: set[str] = set()
    for path in screening_files(root):
        sel, _ = read_selection(path, "final_decision")
        advanced |= {rid for rid, d in sel.items() if d in {"include", "maybe", "unclear"}}
    other, other_issues = read_other_sources(root)
    out += [("A04.1", i) for i in other_issues]
    sought = advanced | other.keys()
    if sought - decisions.keys():
        miss = sorted(sought - decisions.keys())
        out.append(("A04.1", f"{len(miss)} advanced report(s) without a full-text decision, e.g. {', '.join(miss[:3])}"))
    if decisions.keys() - sought:
        extra = sorted(decisions.keys() - sought)
        out.append(("A04.1", f"{len(extra)} full-text decision(s) not advanced at screening nor listed in "
                             f"other_sources.csv, e.g. {', '.join(extra[:3])}"))
    if decisions and not any(d == "include" for d in decisions.values()):
        out.append(("A04.3", "no report is included"))
    return out


# ---------------------------------------------------------------- 05 extraction

COUNT = re.compile(r"(^|_)(n|total|randomi[sz]ed|evaluable|analy[sz]ed|events?|patients|participants|deaths|cases)(_|$)", re.I)
EVENTS = re.compile(r"(^|_)(events?|deaths|cases|responders)(_|$)", re.I)
ARM_N = re.compile(r"(^|_)(n|total|randomi[sz]ed|evaluable|analy[sz]ed|patients|participants)(_|$)", re.I)
SPREAD = re.compile(r"(^|_)(sd|se|std|stderr)(_|$)", re.I)
RATIO = re.compile(r"(^|_)(hr|or|rr|irr|rom)(_|$)", re.I)
PCT = re.compile(r"(^|_)(pct|percent)(_|$)|%", re.I)
PVAL = re.compile(r"(^|_)(p|pval|p_value|pvalue)$", re.I)
LOWER = ("_lower", "_lo", "_lcl", "_ci_lower", "_ci_low", "_low", "_l95")
UPPER = ("_upper", "_hi", "_ucl", "_ci_upper", "_ci_high", "_high", "_u95")


def numeric_issues(fields: list[str], rows: list[dict], label: str = "") -> list[str]:
    issues = []
    lower = {f: f[: -len(s)] for f in fields for s in LOWER if f.lower().endswith(s)}
    upper = {f[: -len(s)]: f for f in fields for s in UPPER if f.lower().endswith(s)}
    by_base = {f.lower(): f for f in fields}
    sid_col = _col(fields, "study_id", "trial_id", "record_id", "study", "trial")
    for i, row in enumerate(rows, 2):
        where = f"{label}row {i}" + (f" ({row.get(sid_col, '').strip()})" if sid_col and row.get(sid_col) else "")
        arm_sizes = [v for f in fields if ARM_N.search(f) and not EVENTS.search(f) and (v := _num(row.get(f))) is not None]
        for f in fields:
            v = _num(row.get(f))
            if v is None:
                continue
            if COUNT.search(f) and not RATIO.search(f) and not PCT.search(f) and (v < 0 or v != int(v)):
                issues.append(f"{where}: {f}={row.get(f)} is not a non-negative whole number")
            if EVENTS.search(f) and arm_sizes and v > max(arm_sizes):
                issues.append(f"{where}: {f}={row.get(f)} exceeds the arm size {max(arm_sizes):g}")
            if SPREAD.search(f) and v <= 0:
                issues.append(f"{where}: {f}={row.get(f)} must be positive")
            if RATIO.search(f) and v <= 0:
                issues.append(f"{where}: {f}={row.get(f)} is a ratio and must be positive")
            if PCT.search(f) and not 0 <= v <= 100:
                issues.append(f"{where}: {f}={row.get(f)} is outside 0-100")
            if PVAL.search(f) and not 0 <= v <= 1:
                issues.append(f"{where}: {f}={row.get(f)} is outside 0-1")
        for lo_col, base in lower.items():
            hi_col = upper.get(base)
            est_col = by_base.get(base.lower())
            lo, hi = _num(row.get(lo_col)), _num(row.get(hi_col)) if hi_col else None
            est = _num(row.get(est_col)) if est_col else None
            if lo is not None and hi is not None and lo > hi:
                issues.append(f"{where}: {lo_col}={lo:g} is above {hi_col}={hi:g}")
            elif est is not None and lo is not None and hi is not None and not lo <= est <= hi:
                issues.append(f"{where}: {est_col}={est:g} lies outside its CI {lo:g} to {hi:g}")
    return issues


def check_extraction(root: Path, protocol: dict) -> list[tuple[str, str]]:
    from validate_stage_transition import extraction_coverage
    out = []
    extraction = root / "05_extraction/extraction.csv"
    if (root / "04_fulltext/fulltext_decisions.csv").is_file():
        out += [("A05.1", i) for i in extraction_coverage(root, included_reports(root))[1]]
    if not extraction.is_file():
        return out + [("A05.1", "missing 05_extraction/extraction.csv")]
    fields, rows = _read_csv(extraction)
    out += [("A05.2", i) for i in numeric_issues(fields, rows)]
    for extra in sorted((root / "05_extraction").glob("*arms*.csv")):
        f2, r2 = _read_csv(extra)
        out += [("A05.2", i) for i in numeric_issues(f2, r2, f"{extra.name} ")]
    sid = _col(fields, "study_id", "trial_id", "record_id")
    loc = _col(fields, "source_locator", "page_reference", "source_location", "source_page", "source")
    located: set[str] = set()
    if loc:
        located |= {(r.get(sid) or "").strip() for r in rows if (r.get(loc) or "").strip()}
    source = root / "05_extraction/source.csv"
    if source.is_file():
        sf, sr = _read_csv(source)
        s_id, s_loc = _col(sf, "study_id", "trial_id", "record_id"), _col(sf, "page_reference", "source_locator")
        if s_id and s_loc:
            located |= {(r.get(s_id) or "").strip() for r in sr if (r.get(s_loc) or "").strip()}
    studies = {(r.get(sid) or "").strip() for r in rows} - {""} if sid else set()
    unlocated = sorted(studies - located)
    if unlocated:
        out.append(("A05.3", f"{len(unlocated)} stud(ies) without a source location, e.g. {', '.join(unlocated[:3])}"))
    return out


# ---------------------------------------------------------------- 08 certainty and risk of bias

def rob_tables(root: Path) -> list[Path]:
    seen = []
    for d in ("08_reviews", "05_extraction", "03_screening"):
        seen += [p for p in sorted((root / d).rglob("*.csv"))
                 if re.search(r"rob|risk_of_bias|robins", p.name, re.I) and "template" not in p.name.lower()]
    return seen


def check_certainty(root: Path, protocol: dict) -> list[tuple[str, str]]:
    from final_qa_report import check_grade
    out = [("A08.1", i) for i in check_grade(root)]
    tables = rob_tables(root)
    if not tables:
        return out + [("A08.2", "no risk-of-bias table (e.g. 08_reviews/rob2.csv) found")]
    judged: set[str] = set()
    for path in tables:
        fields, rows = _read_csv(path)
        sid = _col(fields, "study_id", "record_id", "trial", "trial_id", "study")
        judgement = _col(fields, "overall", "overall_judgement", "overall_judgment", "judgment", "judgement")
        if not sid or not judgement:
            out.append(("A08.2", f"{path.relative_to(root)}: needs a study column and an overall/judgment column"))
            continue
        for i, row in enumerate(rows, 2):
            value = (row.get(judgement) or "").strip().casefold()
            if value not in ROB_VALUES:
                out.append(("A08.2", f"{path.relative_to(root)} row {i}: judgement {row.get(judgement)!r} is not a "
                                     "valid risk-of-bias level"))
            else:
                judged.add((row.get(sid) or "").strip())
    expected = set()
    extraction = root / "05_extraction/extraction.csv"
    if extraction.is_file():
        fields, rows = _read_csv(extraction)
        sid = _col(fields, "study_id", "trial_id", "record_id")
        expected = {(r.get(sid) or "").strip() for r in rows} - {""} if sid else set()
    if expected and len(judged) < len(expected):
        missing = sorted(expected - judged)
        out.append(("A08.2", f"risk of bias judged for {len(judged)} of {len(expected)} included studies"
                             + (f"; not found: {', '.join(missing[:3])}" if missing else "")))
    return out


# ---------------------------------------------------------------- 09 reporting

def check_reporting(root: Path, protocol: dict) -> list[tuple[str, str]]:
    from final_qa_report import analysis_type
    from prisma_flow import build_prisma_summary
    from publication_readiness_score import check_prisma_checklist
    kind = "nma" if analysis_type(protocol) in {"nma", "dta_nma"} else "pairwise"
    out = [("A09.1", i) for i in check_prisma_checklist(root, kind)[2]]
    try:
        build_prisma_summary(root, None, "final_decision", None, strict=True)
    except SystemExit as exc:
        out.append(("A09.2", str(exc)))
    return out


CHECKS = {
    "02": ("Search", check_search, lambda r: (r / "02_search").is_dir() and any((r / "02_search").glob("round-*/*"))),
    "03": ("Screening", check_screening, lambda r: any((r / "03_screening").glob("round-*/decisions.csv"))),
    "04": ("Full text", check_fulltext_stage, lambda r: (r / "04_fulltext/fulltext_decisions.csv").is_file()),
    "05": ("Extraction", check_extraction, lambda r: (r / "05_extraction/extraction.csv").is_file()),
    "08": ("Certainty and risk of bias", check_certainty, lambda r: (r / "08_reviews/grade_summary.csv").is_file()),
    "09": ("Reporting", check_reporting, lambda r: (r / "09_qa").is_dir() and any((r / "09_qa").iterdir())),
}


def run(root: Path, stages: list[str], skip_unreached: bool) -> dict:
    protocol = load_protocol(root)
    result = {}
    for st in stages:
        title, fn, reached = CHECKS[st]
        if skip_unreached and not reached(root):
            result[st] = {"title": title, "status": "not reached", "issues": []}
            continue
        found = fn(root, protocol)
        result[st] = {"title": title, "status": "FAIL" if found else "PASS",
                      "issues": [f"{aid} {msg}" for aid, msg in found]}
    return result


def blocking_stages(result: dict) -> list[str]:
    order = [st for st in STAGES if st in result]
    started = [st for st in order if result[st]["status"] != "not reached"]
    return [st for st in order if result[st]["status"] == "FAIL" and any(order.index(l) > order.index(st) for l in started)]


def catalogue() -> str:
    lines = ["| ID | Stage | Asserts | Fix |", "|---|---|---|---|"]
    lines += [f"| {aid} | {st} | {rule} | {fix} |" for aid, (st, rule, fix) in ASSERTIONS.items()]
    return "\n".join(lines)


def to_markdown(root: Path, result: dict) -> str:
    lines = [f"# Stage assertions: {root.name}", ""]
    for st, r in result.items():
        lines += [f"## Stage {st}: {r['title']} — {r['status']}", ""]
        for issue in r["issues"]:
            aid = issue.split(" ", 1)[0]
            lines.append(f"- {issue}  \n  fix: {ASSERTIONS[aid][2]}")
        if not r["issues"]:
            lines.append("- all assertions hold" if r["status"] == "PASS" else "- inputs not created yet")
        lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", type=Path)
    ap.add_argument("--stage", action="append", choices=STAGES + tuple(s.lstrip("0") for s in STAGES), default=[])
    ap.add_argument("--all", action="store_true", help="every stage the project has reached")
    ap.add_argument("--out", help="markdown report path, relative to --root")
    ap.add_argument("--json", help="JSON report path, relative to --root")
    ap.add_argument("--advance-only", action="store_true", help="fail only if a later stage was started after a failing one")
    ap.add_argument("--quiet", action="store_true", help="print only failing stages")
    ap.add_argument("--catalogue", action="store_true", help="print the assertion catalogue and exit")
    args = ap.parse_args(argv)
    if args.catalogue:
        print(catalogue())
        return 0
    if not args.root or not args.root.is_dir():
        print("error: --root must be a project directory", file=sys.stderr)
        return 2
    stages = [s.zfill(2) for s in args.stage] or (list(STAGES) if args.all else [])
    if not stages:
        print("error: give --stage, --all or --catalogue", file=sys.stderr)
        return 2
    try:
        result = run(args.root, stages, skip_unreached=args.all)
    except (yaml.YAMLError, json.JSONDecodeError, OSError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    md = to_markdown(args.root, result)
    for path, text in ((args.out, md), (args.json, json.dumps(result, indent=2))):
        if path:
            (args.root / path).parent.mkdir(parents=True, exist_ok=True)
            (args.root / path).write_text(text + "\n", encoding="utf-8")
    failing = [st for st, r in result.items() if r["status"] == "FAIL"]
    if args.quiet:
        for st in failing:
            r = result[st]
            print(f"Stage {st} ({r['title']}): " + "; ".join(r["issues"]))
    else:
        print(md)
    if args.advance_only:
        return 1 if blocking_stages(result) else 0
    return 1 if failing else 0


if __name__ == "__main__":
    sys.exit(main())
