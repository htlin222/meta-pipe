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
import hashlib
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

STAGES = ("02", "03", "04", "05", "06", "08", "09")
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
    "A05.4": ("05", "Every numeric column in the extraction files has a role (count, ratio, CI bound, ...), from "
              "its name or 05_extraction/column_roles.yaml, so A05.2 checks it; a column no rule covers fails "
              "instead of going unchecked",
              "declare the column in 05_extraction/column_roles.yaml (role: free if no range applies)"),
    "A06.1": ("06", "The analysis was run on the current data: 06_analysis/analysis_inputs.csv records the "
              "inputs of each run, at least one is a 05_extraction file, and every input still has the "
              "recorded hash",
              "rerun the listed analysis scripts; they record their inputs with tooling/r/mp_record_inputs.R"),
    "A08.1": ("08", "Every GRADE/CINeMA row names its outcome, a valid certainty and the reasons for it",
              "complete 08_reviews/grade_summary.csv"),
    "A08.2": ("08", "Risk of bias is judged for every included study, matched by name, with valid "
              "judgements; every judged study is an included study",
              "complete the RoB 2 / ROBINS-I table; when it names a study differently from extraction.csv, "
              "add the name as an alias in 05_extraction/study_map.csv (study_id,alias)"),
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

# Each numeric column gets one role. A name rule assigns most; 05_extraction/column_roles.yaml
# declares the rest. A numeric column with no role fails A05.4, so an unusual name cannot slip
# past the plausibility checks (A05.2) unseen.
ROLES = ("count", "events", "arm_n", "spread", "ratio", "percent", "pvalue", "ci_lower", "ci_upper", "free")
ROLES_FILE = "05_extraction/column_roles.yaml"
_T = r"(?:^|_)({})(\d*|_[a-z0-9]+)?$"   # a role word, then an optional arm/time suffix (events_a, n1)
NAME_RULES = (   # first match wins
    ("percent", re.compile(r"(^|_)(pct|percent|proportion_pct)(_|$)|%", re.I)),
    ("pvalue", re.compile(r"(^|_)(p|pval|p_value|pvalue)$", re.I)),
    ("free", re.compile(r"(^|_)log|^ln_|(^|_)(te|md|smd|rd|ard|diff|difference|mean|median|beta|coef|year|age|dose|"
                        r"score|time|duration|months?|weeks?|days?|follow_?up\w*|pmid|id|nct\w*|doi|row|order|rank)\d*(_|$)",
                        re.I)),
    ("spread", re.compile(r"(^|_)(sd|se|sete|std|stderr|variance|var)(\d*)(_|$)", re.I)),
    ("ratio", re.compile(r"(^|_)(hr|or|rr|irr|rom|ratio)(_|$)", re.I)),
    ("events", re.compile(_T.format(r"events?|deaths|cases|responders|r"), re.I)),
    ("arm_n", re.compile(_T.format(r"n|total|randomi[sz]ed|evaluable|analy[sz]ed|patients|participants|enrolled|itt"),
                         re.I)),
    ("events", re.compile(r"^e([a-z]|\d)$", re.I)),      # netmeta / meta: eI, eC, e1
    ("arm_n", re.compile(r"^n([a-z]|\d)$", re.I)),       # nI, nC, n1
)
LOWER = ("_lower", "_lo", "_lcl", "_ci_lower", "_ci_low", "_low", "_l95", "_ll", "_lci")
UPPER = ("_upper", "_hi", "_ucl", "_ci_upper", "_ci_high", "_high", "_u95", "_ul", "_uci")
_WORD = {"events": r"events?|deaths|cases|responders|r|e", "arm_n": r"n|total|randomi[sz]ed|evaluable|analy[sz]ed|"
         r"patients|participants|enrolled|itt"}


def load_column_roles(root: Path) -> tuple[dict[str, dict], list[str]]:
    """Declared roles: {column: {"role": ..., "of": estimate, "denominator": arm size column}}."""
    path = root / ROLES_FILE
    if not path.is_file():
        return {}, []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    columns = data.get("columns", data) if isinstance(data, dict) else None
    if not isinstance(columns, dict):
        return {}, [f"{ROLES_FILE}: expected a 'columns:' mapping of column -> role"]
    roles, issues = {}, []
    for col, spec in columns.items():
        spec = {"role": spec} if isinstance(spec, str) else spec
        if not isinstance(spec, dict) or spec.get("role") not in ROLES:
            issues.append(f"{ROLES_FILE}: {col}: role must be one of {', '.join(ROLES)}")
            continue
        roles[str(col)] = spec
    return roles, issues


def classify(fields: list[str], declared: dict[str, dict] | None = None) -> dict[str, dict]:
    """Role of every column a rule or declaration covers; columns with no role are left out."""
    declared = declared or {}
    by_lower = {f.lower(): f for f in fields}
    out: dict[str, dict] = {}
    for f in fields:
        if f in declared:
            out[f] = dict(declared[f])
            continue
        low = f.lower()
        bound = next((("ci_lower", low[: -len(s)]) for s in LOWER if low.endswith(s)), None) or \
            next((("ci_upper", low[: -len(s)]) for s in UPPER if low.endswith(s)), None)
        if bound and bound[1] in by_lower:
            out[f] = {"role": bound[0], "of": by_lower[bound[1]]}
            continue
        role = next((r for r, rx in NAME_RULES if rx.search(f)), None)
        if role:
            out[f] = {"role": role}
    for f, spec in out.items():   # pair events with the arm size of the same arm (events_a <-> n_a, e1 <-> n1)
        if spec["role"] == "events" and "denominator" not in spec:
            key = _arm_key(f, "events")
            spec["denominator"] = next((g for g, s in out.items() if s["role"] == "arm_n"
                                        and _arm_key(g, "arm_n") == key), None)
    return out


def _arm_key(col: str, role: str) -> str:
    return re.sub(rf"(?i)(^|_)({_WORD[role]})(?=\d|_|$)", "", col, count=1).strip("_").lower() \
        if re.search(rf"(?i)(^|_)({_WORD[role]})(\d|_|$)", col) else col[1:].lower()


def unclassified_numeric(fields: list[str], rows: list[dict], roles: dict[str, dict]) -> list[str]:
    out = []
    for f in fields:
        if f in roles:
            continue
        cells = [(r.get(f) or "").strip() for r in rows]
        cells = [c for c in cells if c and c.upper() not in {"NA", "NR", "N/A", "NAN", "-"}]
        if cells and sum(_num(c) is not None for c in cells) * 2 > len(cells):
            out.append(f)
    return out


def numeric_issues(fields: list[str], rows: list[dict], label: str = "",
                   declared: dict[str, dict] | None = None) -> list[str]:
    issues = []
    roles = classify(fields, declared)
    sid_col = _col(fields, "study_id", "trial_id", "record_id", "study", "trial")
    for i, row in enumerate(rows, 2):
        where = f"{label}row {i}" + (f" ({row.get(sid_col, '').strip()})" if sid_col and row.get(sid_col) else "")
        arm_sizes = [v for f, s in roles.items() if s["role"] == "arm_n" and (v := _num(row.get(f))) is not None]
        for f, spec in roles.items():
            v = _num(row.get(f))
            if v is None:
                continue
            role = spec["role"]
            if role in {"ci_lower", "ci_upper"} and spec.get("of") in roles:
                role = roles[spec["of"]]["role"]          # a ratio's CI bound must be positive too
            if role in {"count", "events", "arm_n"} and (v < 0 or v != int(v)):
                issues.append(f"{where}: {f}={row.get(f)} is not a non-negative whole number")
            if role == "events":
                denom = _num(row.get(spec["denominator"])) if spec.get("denominator") else None
                limit = denom if denom is not None else (max(arm_sizes) if arm_sizes else None)
                if limit is not None and v > limit:
                    issues.append(f"{where}: {f}={row.get(f)} exceeds the arm size {limit:g}")
            if role == "spread" and v <= 0:
                issues.append(f"{where}: {f}={row.get(f)} must be positive")
            if role == "ratio" and v <= 0:
                issues.append(f"{where}: {f}={row.get(f)} is a ratio and must be positive")
            if role == "percent" and not 0 <= v <= 100:
                issues.append(f"{where}: {f}={row.get(f)} is outside 0-100")
            if role == "pvalue" and not 0 <= v <= 1:
                issues.append(f"{where}: {f}={row.get(f)} is outside 0-1")
        bounds = {}
        for f, spec in roles.items():
            if spec["role"] in {"ci_lower", "ci_upper"} and spec.get("of"):
                bounds.setdefault(spec["of"], {})[spec["role"]] = f
        for est_col, pair in bounds.items():
            lo_col, hi_col = pair.get("ci_lower"), pair.get("ci_upper")
            lo = _num(row.get(lo_col)) if lo_col else None
            hi = _num(row.get(hi_col)) if hi_col else None
            est = _num(row.get(est_col))
            if lo is not None and hi is not None and lo > hi:
                issues.append(f"{where}: {lo_col}={lo:g} is above {hi_col}={hi:g}")
            elif est is not None and lo is not None and hi is not None and not lo <= est <= hi:
                issues.append(f"{where}: {est_col}={est:g} lies outside its CI {lo:g} to {hi:g}")
    return issues


def extraction_tables(root: Path) -> list[Path]:
    directory = root / "05_extraction"
    return [directory / "extraction.csv"] + sorted(p for p in directory.glob("*arms*.csv"))


def check_extraction(root: Path, protocol: dict) -> list[tuple[str, str]]:
    from validate_stage_transition import extraction_coverage
    out = []
    extraction = root / "05_extraction/extraction.csv"
    if (root / "04_fulltext/fulltext_decisions.csv").is_file():
        out += [("A05.1", i) for i in extraction_coverage(root, included_reports(root))[1]]
    if not extraction.is_file():
        return out + [("A05.1", "missing 05_extraction/extraction.csv")]
    declared, role_issues = load_column_roles(root)
    out += [("A05.4", i) for i in role_issues]
    for table in extraction_tables(root):
        f2, r2 = _read_csv(table)
        label = "" if table == extraction else f"{table.name} "
        out += [("A05.2", i) for i in numeric_issues(f2, r2, label, declared)]
        loose = unclassified_numeric(f2, r2, classify(f2, declared))
        if loose:
            out.append(("A05.4", f"{table.name}: numeric column(s) with no role, so not checked: {', '.join(loose)}"))
    fields, rows = _read_csv(extraction)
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


def _norm_id(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text).casefold())


ALIAS_COLS = re.compile(r"(^|_)(study|trial|record|alias|aliases|acronym|name|nct|registration|registry)(_|$)|id$", re.I)


def study_aliases(root: Path) -> dict[str, set[str]]:
    """Included study -> normalised names it may go by: its IDs, trial name and NCT number in
    extraction.csv, plus every alias in 05_extraction/study_map.csv (study_id,alias or record_id)."""
    aliases: dict[str, set[str]] = {}
    for name in ("extraction.csv", "study_map.csv"):
        path = root / "05_extraction" / name
        if not path.is_file():
            continue
        fields, rows = _read_csv(path)
        sid = _col(fields, "study_id", "trial_id", "record_id")
        if not sid:
            continue
        cols = [f for f in fields if ALIAS_COLS.search(f)]
        for row in rows:
            study = (row.get(sid) or "").strip()
            if not study or (name == "study_map.csv" and study not in aliases):
                continue
            names = aliases.setdefault(study, set())
            for col in cols:
                for value in re.split(r"[;|]", row.get(col) or ""):
                    if _norm_id(value):
                        names.add(_norm_id(value))
    return aliases


def match_study(label: str, aliases: dict[str, set[str]]) -> list[str]:
    """Studies a risk-of-bias row label refers to: exact match on any alias of the whole label, the part
    before a parenthesis or the part inside it; else a unique containment match of 6+ characters."""
    forms = {_norm_id(label)} | {_norm_id(p) for p in re.split(r"[()\[\]]", label)}
    forms.discard("")
    exact = [s for s, names in aliases.items() if forms & names]
    if exact:
        return exact
    return [s for s, names in aliases.items()
            if any(len(a) >= 6 and len(f) >= 6 and (a in f or f in a) for a in names for f in forms)]


def check_certainty(root: Path, protocol: dict) -> list[tuple[str, str]]:
    from final_qa_report import check_grade
    out = [("A08.1", i) for i in check_grade(root)]
    tables = rob_tables(root)
    if not tables:
        return out + [("A08.2", "no risk-of-bias table (e.g. 08_reviews/rob2.csv) found")]
    aliases = study_aliases(root)
    judged: set[str] = set()
    for path in tables:
        rel = path.relative_to(root)
        fields, rows = _read_csv(path)
        sid = _col(fields, "study_id", "record_id", "trial", "trial_id", "study")
        judgement = _col(fields, "overall", "overall_judgement", "overall_judgment", "judgment", "judgement")
        if not sid or not judgement:
            out.append(("A08.2", f"{rel}: needs a study column and an overall/judgment column"))
            continue
        for i, row in enumerate(rows, 2):
            label = (row.get(sid) or "").strip()
            value = (row.get(judgement) or "").strip().casefold()
            if value not in ROB_VALUES:
                out.append(("A08.2", f"{rel} row {i}: judgement {row.get(judgement)!r} is not a valid risk-of-bias level"))
                continue
            if not aliases:
                continue
            hits = match_study(label, aliases)
            if len(hits) == 1:
                judged.add(hits[0])
            elif hits:
                out.append(("A08.2", f"{rel} row {i}: {label!r} could be any of {', '.join(sorted(hits))}"))
            else:
                out.append(("A08.2", f"{rel} row {i}: {label!r} is not an included study (or needs an alias)"))
    missing = sorted(set(aliases) - judged)
    if missing:
        out.append(("A08.2", f"no risk-of-bias judgement for {len(missing)} of {len(aliases)} included studies: "
                             f"{', '.join(missing[:5])}{' ...' if len(missing) > 5 else ''}"))
    return out


# ---------------------------------------------------------------- 06 analysis

INPUTS_FILE = "06_analysis/analysis_inputs.csv"


def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def check_analysis_inputs(root: Path, protocol: dict) -> list[tuple[str, str]]:
    path = root / INPUTS_FILE
    if not path.is_file():
        return [("A06.1", f"06_analysis has results but no {INPUTS_FILE}, so nothing shows they come from the "
                          "current data; source tooling/r/mp_record_inputs.R in each script and rerun")]
    fields, rows = _read_csv(path)
    if not {"run", "input", "md5"} <= set(fields):
        return [("A06.1", f"{INPUTS_FILE}: needs the columns run, input, md5")]
    stale: dict[str, list[str]] = {}
    for row in rows:
        run, rel, md5 = (row.get(k, "").strip() for k in ("run", "input", "md5"))
        target = root / rel
        if not target.is_file():
            stale.setdefault(run, []).append(f"{rel} (deleted)")
        elif _md5(target) != md5.lower():
            stale.setdefault(run, []).append(f"{rel} (changed after {row.get('recorded_at') or 'the run'})")
    out = [("A06.1", f"{run} is stale: {'; '.join(items)}") for run, items in sorted(stale.items())]
    if rows and not any(r.get("input", "").strip().startswith("05_extraction/") for r in rows):
        out.append(("A06.1", f"{INPUTS_FILE}: no recorded run read a 05_extraction file"))
    if not rows:
        out.append(("A06.1", f"{INPUTS_FILE} records no runs"))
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
    "06": ("Analysis", check_analysis_inputs,
           lambda r: (r / INPUTS_FILE).is_file() or any(p.is_file() for p in (r / "06_analysis/tables").glob("*"))),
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
