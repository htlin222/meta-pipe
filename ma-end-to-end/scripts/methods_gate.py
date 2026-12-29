#!/usr/bin/env python3
"""Methods gate: content checks that every meta-analysis must pass, stage by stage.

The stage gates used to check that files exist. This gate checks what is in them,
against a methods contract written in the protocol before any data are seen. The
checks come from what separates a strong network meta-analysis from a weak one
(Meng et al., BMJ 2026;395:e101057, and an audit of three other BMJ NMAs, none of
which passed every item):

    01 protocol    `analysis_plan` in 01_protocol/pico.yaml: reference treatment
                   (NMA), each outcome's effect measure and MID with its source, the
                   time-point plan (windows + selection rule, or why one fixed
                   assessment makes it unnecessary), harms outcomes, restricted
                   populations to track, software, meta-regression covariates (or why
                   none; required from gate_version 3).
    05 extraction  time points chosen by the protocol rule (select_timepoints.py):
                   report present and newer than the extraction, no unread times,
                   no trial whose arms were read at different times unless justified.
    06 analysis    NMA: evidence profile (evidence_profile.py) present and newer than
                   the estimates it reads; a harms result table. Every planned
                   meta-regression covariate fitted, or reported as not estimable.
    08 certainty   each GRADE/CINeMA row rates indirectness; a treatment the evidence
                   profile flags as having no direct trial, or a mostly indirect
                   estimate, is not rated "no concerns" for indirectness without a
                   stated reason.
    07 manuscript  wording matches certainty (no "effective" for low or very low
                   certainty); harms claims carry the "not reported is not absent"
                   caveat; time-point rule, MIDs, planned meta-regression, software
                   versions and a data/code statement are reported; treatments with no direct trial are
                   described as such; flagged restricted populations get an
                   applicability statement.

Usage:
    uv run methods_gate.py --root projects/<name> --stage 01 [--stage 05 ...]
    uv run methods_gate.py --root projects/<name> --all      # every stage reached
    uv run methods_gate.py --root ... --all --out 09_qa/methods_gate.md --json 09_qa/methods_gate.json

    uv run methods_gate.py --root ... --all --advance-only   # hooks: fail only when work moved past a failing stage

Exit status: 0 = every checked stage passes; 1 = a check failed; 2 = bad input.
With --advance-only, 1 only when a failing stage is followed by a later stage that has
been started (you may work on a stage while its checks fail, but not move past it).
A stage whose inputs do not exist yet is reported as "not reached", not failed.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

import yaml

STAGES = ("01", "05", "06", "07", "08")
CERTAINTY = {"high", "moderate", "low", "very low"}
TIME_RULES = {"closest", "earliest", "latest"}
# placeholders in the indirectness column, incl. the "Not assessed" auto_grade_suggestion.py writes
NOT_RATED = {"", "not rated", "na", "n/a", "not assessed", "not assessable", "tbd", "todo", "pending", "?", "-"}
NO_CONCERN = {"no concerns", "not serious", "no", "none", "low", ""}
HEDGES = re.compile(
    r"\b(may|might|could|possibly|probably|likely|uncertain|unclear|suggest\w*|appear\w*|"
    r"low[- ]certainty|very low|insufficient|little or no|not convincing\w*|probability|could not be shown|cannot show)\b",
    re.I,
)
STRONG = re.compile(
    r"\b(is|are|was|were)\s+(highly\s+|clearly\s+|very\s+)?(effective|efficacious|superior|safe)\b|"
    r"\b(reduces|improves|increases|prevents|cures)\b",
    re.I,
)
HARMS_CLAIM = re.compile(
    r"\b(well[- ]tolerated|is safe|are safe|was safe|were safe|safety of|"
    r"no (serious |major )?(adverse events|harms|side effects)|few (side effects|adverse events|harms))\b",
    re.I,
)
HARMS_CAVEAT = re.compile(
    r"(absence of (reported )?(adverse events|harms?|evidence)|not evidence of|"
    r"(incompletely|inconsistently|poorly|rarely|selectively) reported|"
    r"under-?reported|not (designed|powered) to detect|cannot (rule out|exclude))",
    re.I,
)


# --------------------------------------------------------------------------- io
def read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def load_protocol(root: Path) -> dict:
    path = root / "01_protocol/pico.yaml"
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def analysis_kind(protocol: dict) -> str:
    at = protocol.get("analysis_type")
    if isinstance(at, dict):
        kind = at.get("confirmed") or at.get("preliminary") or ""
    else:
        kind = at or ""
    kind = str(kind).lower()
    if "nma" in kind or "network" in kind:
        return "nma"
    return kind or "unknown"


def manuscript_files(root: Path) -> list[Path]:
    ms = root / "07_manuscript"
    if not ms.is_dir():
        return []
    skip = re.compile(r"(README|SUMMARY|MAPPING|ASSEMBLY|CHECKLIST|NOTES|outline)", re.I)
    files = [p for p in sorted(ms.rglob("*")) if p.suffix in {".qmd", ".md"} and not skip.search(p.name)]
    return [p for p in files if "_manuscript" not in p.parts and "_freeze" not in p.parts]


def manuscript_text(root: Path) -> str:
    """All manuscript text, without reference lists (a cited title is not a claim)."""
    parts = []
    for p in manuscript_files(root):
        t = p.read_text(encoding="utf-8", errors="replace")
        t = re.split(r"(?mi)^#{1,3}\s*(references|bibliography)\s*$", t)[0]
        parts.append(t)
    return "\n\n".join(parts)


def paragraphs(text: str) -> list[str]:
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]


def sentences(par: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z(])", par) if s.strip()]


def newest(paths) -> float:
    return max((p.stat().st_mtime for p in paths if p.exists()), default=0.0)


def find_one(root: Path, pattern: str) -> Path | None:
    hits = sorted(root.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
    return hits[0] if hits else None


def plan(protocol: dict) -> dict:
    p = protocol.get("analysis_plan")
    return p if isinstance(p, dict) else {}


def plan_outcomes(protocol: dict) -> list[dict]:
    outs = plan(protocol).get("outcomes")
    return [o for o in outs if isinstance(o, dict)] if isinstance(outs, list) else []


def gate_version(root: Path) -> int:
    try:
        return int(json.loads((root / ".ma_meta.json").read_text(encoding="utf-8")).get("gate_version", 0))
    except (OSError, ValueError, TypeError, AttributeError):
        return 0


def metareg_covariates(protocol: dict) -> list[str]:
    """Names of the covariates planned for meta-regression ([] when none or not applicable)."""
    mr = plan(protocol).get("meta_regression")
    if not isinstance(mr, dict) or mr.get("applicable", True) is False:
        return []
    covs = mr.get("covariates")
    names = [c.get("name") if isinstance(c, dict) else c for c in covs] if isinstance(covs, list) else []
    return [str(n).strip() for n in names if str(n or "").strip()]


def check_metareg_plan(root: Path, protocol: dict) -> list[str]:
    ap = plan(protocol)
    if "meta_regression" not in ap:
        # projects created before gate_version 3 predate this field
        if gate_version(root) < 3:
            return []
        return ["analysis_plan.meta_regression: list the covariates, or `applicable: false` with a reason"]
    mr = ap["meta_regression"]
    if not isinstance(mr, dict):
        return ["analysis_plan.meta_regression: give covariates, or `applicable: false` with a reason"]
    if mr.get("applicable", True) is False:
        return [] if str(mr.get("reason") or "").strip() else ["analysis_plan.meta_regression.applicable is false but no reason is given"]
    if not metareg_covariates(protocol):
        return ["analysis_plan.meta_regression.covariates: list at least one covariate, or set `applicable: false` with a reason"]
    issues = []
    for c in mr["covariates"]:
        if not isinstance(c, dict) or not str(c.get("name") or "").strip():
            issues.append("analysis_plan.meta_regression.covariates: each entry needs name, type and rationale")
            continue
        if c.get("type") not in {"continuous", "categorical"}:
            issues.append(f"meta-regression covariate '{c['name']}': type must be continuous or categorical")
        if not str(c.get("rationale") or "").strip():
            issues.append(f"meta-regression covariate '{c['name']}': rationale missing")
    return issues


# the covariate could not be analysed for a reason in the data itself, so reporting that is enough
METAREG_DONE = {"fitted", "too_few_studies", "no_variation", "disconnected"}


def check_metareg_results(root: Path, protocol: dict) -> list[str]:
    planned = metareg_covariates(protocol)
    if not planned:
        return []
    script = ("ma-network-meta-analysis/assets/r/nma_12_meta_regression.R" if analysis_kind(protocol) == "nma"
              else "ma-meta-analysis/assets/r/12_meta_regression.R")
    rows: dict[str, list[dict]] = {}
    for p in (root / "06_analysis").rglob("meta_regression_*.csv"):
        if not p.name.endswith("_effects.csv"):
            for r in read_csv(p):
                rows.setdefault((r.get("covariate") or "").strip(), []).append(r)
    issues = []
    for name in planned:
        found = rows.get(name)
        if not found:
            issues.append(f"meta-regression on '{name}' is planned but was not run: {script}")
        elif not any(r.get("status") in METAREG_DONE for r in found):
            issues.append(f"meta-regression on '{name}' did not run ({found[0].get('status')}: {found[0].get('reason')}); fix it and rerun {script}")
    return issues


# ----------------------------------------------------------------------- stage 01
def check_protocol(root: Path, protocol: dict) -> list[str]:
    if not protocol:
        return ["01_protocol/pico.yaml missing or not a mapping"]
    ap = plan(protocol)
    if not ap:
        return ["01_protocol/pico.yaml has no `analysis_plan:` block (template: ma-topic-intake/references/pico-template.yaml)"]
    issues = []
    kind = analysis_kind(protocol)
    if kind == "nma" and not str(ap.get("reference") or "").strip():
        issues.append("analysis_plan.reference: name the reference treatment of the network")
    outs = plan_outcomes(protocol)
    if not outs:
        issues.append("analysis_plan.outcomes: list each outcome with measure, mid and mid_source")
    for o in outs:
        name = o.get("name") or "?"
        if not str(o.get("measure") or "").strip():
            issues.append(f"outcome '{name}': effect measure (e.g. MD, SMD, OR, RR, HR) missing")
        mid = o.get("mid")
        if mid in (None, ""):
            issues.append(f"outcome '{name}': mid missing (give a value, or `mid: none` with `mid_reason`)")
        elif str(mid).strip().lower() == "none":
            if not str(o.get("mid_reason") or "").strip():
                issues.append(f"outcome '{name}': `mid: none` needs mid_reason")
        elif not str(o.get("mid_source") or "").strip():
            issues.append(f"outcome '{name}': mid_source (citation for the MID) missing")
    tp = ap.get("timepoints")
    if not isinstance(tp, dict):
        issues.append("analysis_plan.timepoints: give windows + rule, or `applicable: false` with a reason")
    elif tp.get("applicable", True) is False:
        if not str(tp.get("reason") or "").strip():
            issues.append("analysis_plan.timepoints.applicable is false but no reason is given")
    else:
        wins = tp.get("windows")
        if not isinstance(wins, list) or not wins:
            issues.append("analysis_plan.timepoints.windows: list windows as NAME:LOW-HIGH:TARGET (weeks)")
        else:
            for w in wins:
                if not re.match(r"^[A-Za-z0-9_.-]+:\d+(\.\d+)?-\d+(\.\d+)?:\d+(\.\d+)?$", str(w)):
                    issues.append(f"analysis_plan.timepoints.windows: '{w}' is not NAME:LOW-HIGH:TARGET")
        if str(tp.get("rule") or "") not in TIME_RULES:
            issues.append(f"analysis_plan.timepoints.rule: one of {', '.join(sorted(TIME_RULES))}")
        for r in tp.get("sensitivity_rules") or []:
            if r not in TIME_RULES:
                issues.append(f"analysis_plan.timepoints.sensitivity_rules: '{r}' is not a rule")
    harms = ap.get("harms_outcomes")
    if harms in (None, "", []):
        issues.append("analysis_plan.harms_outcomes: list the adverse-event outcomes (or `none` with harms_reason)")
    elif str(harms).strip().lower() == "none" and not str(ap.get("harms_reason") or "").strip():
        issues.append("analysis_plan.harms_outcomes is none but harms_reason is missing")
    if "restrictions" not in ap:
        issues.append("analysis_plan.restrictions: list study-level population restrictions to track ([] if none)")
    if not str(ap.get("software") or "").strip():
        issues.append("analysis_plan.software: name the main packages (versions are checked in the manuscript)")
    return issues + check_metareg_plan(root, protocol)


# ----------------------------------------------------------------------- stage 05
def timepoints_plan(protocol: dict) -> dict | None:
    tp = plan(protocol).get("timepoints")
    if not isinstance(tp, dict) or tp.get("applicable", True) is False:
        return None
    return tp


def check_extraction(root: Path, protocol: dict) -> list[str]:
    if not plan(protocol):
        return ["no analysis_plan in the protocol, so there is no time-point rule to apply (fix Stage 01 first)"]
    tp = timepoints_plan(protocol)
    if tp is None:
        return []
    out = root / "05_extraction/timepoints"
    summary_path = out / "timepoint_summary.json"
    if not summary_path.is_file():
        wins = " ".join(f"--window {w}" for w in tp.get("windows") or [])
        alt = ",".join(tp.get("sensitivity_rules") or [])
        return [
            "time points not selected yet: run `uv run ma-data-extraction/scripts/select_timepoints.py "
            f"--input 05_extraction/extraction.csv {wins} --rule {tp.get('rule', 'closest')}"
            + (f" --alt-rules {alt}" if alt else "")
            + " --out-dir 05_extraction/timepoints`"
        ]
    s = json.loads(summary_path.read_text(encoding="utf-8"))
    issues = []
    src = Path(s.get("input", ""))
    src = src if src.is_absolute() else root / src
    if src.exists() and src.stat().st_mtime > summary_path.stat().st_mtime + 1:
        issues.append(f"{src.relative_to(root) if src.is_relative_to(root) else src} changed after time points were selected: run select_timepoints.py again")
    if s.get("rule") != tp.get("rule"):
        issues.append(f"time points chosen with rule '{s.get('rule')}' but the protocol says '{tp.get('rule')}'")
    if sorted(s.get("windows", [])) != sorted(str(w) for w in tp.get("windows") or []):
        issues.append("time windows used differ from analysis_plan.timepoints.windows")
    missing_alt = set(tp.get("sensitivity_rules") or []) - set(s.get("alt_rules", []))
    if missing_alt:
        issues.append(f"sensitivity rule(s) {', '.join(sorted(missing_alt))} not run (--alt-rules)")
    if s.get("unread"):
        issues.append(f"{s['unread']} extraction row(s) with a time that could not be read (05_extraction/timepoints/timepoint_report.md)")
    justified = set()
    jpath = out / "justifications.csv"
    if jpath.is_file():
        for r in read_csv(jpath):
            if str(r.get("reason", "")).strip():
                justified.add((r.get("window", "").strip(), r.get("study", "").strip()))
    split = [t for t in s.get("split_trials", []) if (t["window"], t["study"]) not in justified]
    for t in split:
        issues.append(
            f"{t['study']} ({t['window']}): arms read at different times; find a common time or justify in "
            "05_extraction/timepoints/justifications.csv (window,study,reason)"
        )
    return issues


# ----------------------------------------------------------------------- stage 06
def evidence_profile(root: Path) -> Path | None:
    return find_one(root / "06_analysis", "**/evidence_profile.csv")


def check_analysis(root: Path, protocol: dict) -> list[str]:
    issues = []
    if analysis_kind(protocol) == "nma":
        ep = evidence_profile(root)
        if ep is None:
            issues.append(
                "NMA evidence profile missing: run `uv run ma-network-meta-analysis/scripts/evidence_profile.py "
                "--nmakit-dir 06_analysis/nmakit --data <nma input> --mid <MID>` (or --vs-ref/--netsplit for other engines)"
            )
        else:
            inputs = [p for p in ep.parent.parent.rglob("*") if p.name in {"effects_vs_reference.csv", "netsplit.csv"}]
            if newest(inputs) > ep.stat().st_mtime + 1:
                issues.append(f"{ep.relative_to(root)} is older than the estimates it reads: run evidence_profile.py again")
    harms = plan(protocol).get("harms_outcomes")
    if harms and str(harms).strip().lower() != "none":
        tables = root / "06_analysis"
        if not any(re.search(r"(safety|adverse|harm|toxicit)", p.name, re.I) for p in tables.rglob("*") if p.is_file()):
            issues.append("no harms result in 06_analysis (a file named *safety*, *adverse*, *harm* or *toxicity*)")
    return issues + check_metareg_results(root, protocol)


# ----------------------------------------------------------------------- stage 08
def profile_flags(root: Path) -> dict[str, str]:
    ep = evidence_profile(root)
    if ep is None:
        return {}
    return {r["treatment"]: r.get("flags", "") for r in read_csv(ep) if r.get("flags")}


def check_certainty(root: Path, protocol: dict) -> list[str]:
    path = root / "08_reviews/grade_summary.csv"
    if not path.is_file():
        return ["08_reviews/grade_summary.csv missing"]
    rows = [r for r in read_csv(path) if any(str(v or "").strip() for v in r.values())]
    if not rows:
        # A header with no rows had nothing to check, so the stage passed.
        return ["08_reviews/grade_summary.csv has no rows: no certainty rating was made"]
    issues = []
    flags = profile_flags(root)
    reference = str(plan(protocol).get("reference") or "").strip()
    for i, r in enumerate(rows, 2):
        text = " ".join(str(v) for v in r.values()).lower()
        label = r.get("comparison") or r.get("outcome") or f"row {i}"
        ind = (r.get("indirectness") or "").strip().lower()
        if "indirectness" in r:
            rated = ind not in NOT_RATED
        else:
            rated = "indirectness" in text and "indirectness and reporting bias not rated" not in text and "indirectness not rated" not in text
        if not rated:
            issues.append(f"GRADE row {i} ({label}): indirectness not rated")
        comparison = str(r.get("comparison") or "")
        has = lambda name: bool(re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", comparison))
        for trt, fl in flags.items():
            # the flag is about this treatment against the reference, so only that comparison carries it
            if ("no direct" in fl or "mostly indirect" in fl) and has(trt) and (not reference or has(reference)):
                reason = r.get("explanation") or r.get("reasons") or r.get("notes") or ""
                if ind in NO_CONCERN - {""} and not re.search(r"(indirect (evidence|comparison|estimate)|transitiv|exchangeab)", reason, re.I):
                    issues.append(
                        f"GRADE row {i} ({label}): {trt} has {fl.split(';')[0]}, but indirectness is "
                        f"'{ind}' with no reason mentioning indirect evidence or transitivity"
                    )
    return issues


# ----------------------------------------------------------------------- stage 07
def certainty_by_treatment(root: Path) -> dict[str, str]:
    path = root / "08_reviews/grade_summary.csv"
    if not path.is_file():
        return {}
    best: dict[str, str] = {}
    order = ["very low", "low", "moderate", "high"]
    for r in read_csv(path):
        c = (r.get("certainty") or r.get("quality_rating") or r.get("confidence") or "").strip().lower()
        if c not in CERTAINTY:
            continue
        comp = str(r.get("comparison") or "")
        first = re.split(r"\s+vs\.?\s+", comp, maxsplit=1)[0].strip()
        if not first:
            continue
        if first not in best or order.index(c) > order.index(best[first]):
            best[first] = c
    return best


def check_manuscript(root: Path, protocol: dict) -> list[str]:
    files = manuscript_files(root)
    if not files:
        return ["no manuscript text in 07_manuscript (.qmd or .md)"]
    text = manuscript_text(root)
    low = text.lower()
    issues = []

    # wording vs certainty
    cert = certainty_by_treatment(root)
    weak = {t for t, c in cert.items() if c in {"low", "very low"}}
    for par in paragraphs(text):
        for s in sentences(par):
            if not STRONG.search(s) or HEDGES.search(s):
                continue
            hits = [t for t in weak if re.search(rf"(?<![\w-]){re.escape(t)}(?![\w-])", s)]
            if hits:
                issues.append(f"wording stronger than certainty ({', '.join(sorted(hits))}: {cert[hits[0]]}): \"{s[:160]}\"")
            elif re.search(r"\b(low|very low)[- ]certainty\b", s, re.I):
                issues.append(f"'{STRONG.search(s).group(0)}' in a sentence about low-certainty evidence: \"{s[:160]}\"")

    # harms
    claims = [s for par in paragraphs(text) for s in sentences(par) if HARMS_CLAIM.search(s)]
    if claims and not HARMS_CAVEAT.search(text):
        issues.append(
            f"safety claim without the caveat that unreported harms are not absent harms: \"{claims[0][:160]}\""
        )
    harms = plan(protocol).get("harms_outcomes")
    if harms and str(harms).strip().lower() != "none" and not re.search(r"(adverse event|harms?\b|toxicit|safety)", low):
        issues.append("harms outcomes are in the protocol but the manuscript never reports them")

    # time points
    tp = timepoints_plan(protocol)
    if tp is not None:
        rule_words = {"closest": r"closest|nearest", "earliest": r"earliest|first", "latest": r"latest|last"}.get(
            str(tp.get("rule")), r"closest|nearest|earliest|latest")
        if not re.search(rf"({rule_words})[^.]{{0,80}}(time ?point|assessment|follow-up|measure)", low) and not re.search(
            rf"(time ?point|assessment|follow-up)[^.]{{0,80}}({rule_words})", low
        ):
            issues.append(f"methods do not state the time-point rule ('{tp['rule']}' assessment within each window)")
        summ = root / "05_extraction/timepoints/timepoint_summary.json"
        if summ.is_file():
            s = json.loads(summ.read_text(encoding="utf-8"))
            for t in s.get("timing_imbalance", []):
                if not re.search(rf"{re.escape(t['treatment'].lower())}[^.]{{0,200}}(time ?point|timing|measured|assessed)", low):
                    issues.append(
                        f"{t['treatment']} was measured at a different time than the other arms ({t['window']}: median week "
                        f"{t['median_weeks']} vs {t['rest_median']}); say so where its result is reported"
                    )

    # MIDs
    outs = plan_outcomes(protocol)
    if any(str(o.get("mid", "")).strip().lower() not in {"", "none"} for o in outs):
        if not (re.search(r"important difference", text, re.I) or re.search(r"\bMIDs?\b", text)):
            issues.append("protocol MIDs are not reported in the manuscript")

    # planned meta-regression is reported, including when it was not possible
    if metareg_covariates(protocol) and not re.search(r"meta-?\s?regression", low):
        issues.append("meta-regression is planned in the protocol but the manuscript never reports it (or why it was not possible)")

    # clinical importance needs a threshold
    if outs and all(str(o.get("mid", "")).strip().lower() in {"", "none"} for o in outs):
        for par in paragraphs(text):
            for s_ in sentences(par):
                m = re.search(r"clinically (meaningful|important|relevant|significant|worthwhile)", s_, re.I)
                if m and not re.search(r"\b(no|not|without)\b[^.]{0,40}" + m.group(0), s_, re.I):
                    issues.append(f"'{m.group(0)}' claimed but the protocol sets no MID for any outcome: \"{s_[:160]}\"")

    # evidence profile
    for trt, fl in profile_flags(root).items():
        if "no direct" in fl:
            near = any(
                re.search(rf"(?<![\w-]){re.escape(trt)}(?![\w-])", p) and re.search(r"(indirect|no direct|not (been )?compared directly|no head-to-head)", p, re.I)
                for p in paragraphs(text)
            )
            if not near:
                issues.append(f"{trt} has no direct trial vs the reference; the manuscript never says its estimate is indirect")
        m = re.search(r"(\d+) of (\d+) trials (\w+)", fl)
        if m and not re.search(r"applicab|generalis|generaliz|transferab", low):
            issues.append(f"{trt}: {m.group(0)}, but there is no applicability statement")

    # software and data
    soft = re.compile(r"\b(R|Stata|Python|JAGS|Stan|RevMan|package|netmeta|gemtc|metafor|multinma|meta)\b")
    if not any(soft.search(x) and re.search(r"(version\s*|\bv)\d+\.\d+|\b(R|Stata|JAGS) \d+\.\d+", x)
               for par in paragraphs(text) for x in sentences(par)):
        issues.append("software versions are not reported (e.g. 'R 4.4.1, netmeta 3.0.1')")
    body = re.sub(r"(?m)^#+.*$", "", low)  # a heading alone is not a statement
    if not re.search(r"(data (and code )?(are |is )?availab|data sharing|code (is )?availab|available (at|from|on)\b[^.]{0,60}(osf|github|zenodo|figshare|dryad|request)|osf\.io|github\.com|zenodo)", body):
        issues.append("no data/code availability statement")
    return issues


# ----------------------------------------------------------------------- driver
CHECKS = {
    "01": ("Protocol methods contract", check_protocol, lambda r: (r / "01_protocol/pico.yaml").is_file()),
    "05": ("Time points", check_extraction, lambda r: (r / "05_extraction").is_dir() and any((r / "05_extraction").rglob("*.csv"))),
    "06": ("Evidence profile, harms and meta-regression", check_analysis, lambda r: (r / "06_analysis").is_dir() and any((r / "06_analysis").rglob("*.csv"))),
    "08": ("Certainty ratings", check_certainty, lambda r: (r / "08_reviews/grade_summary.csv").is_file()),
    "07": ("Manuscript claims and reporting", check_manuscript, lambda r: bool(manuscript_files(r))),
}


def run(root: Path, stages: list[str], skip_unreached: bool) -> dict:
    protocol = load_protocol(root)
    result = {}
    for st in stages:
        title, fn, reached = CHECKS[st]
        if skip_unreached and not reached(root):
            result[st] = {"title": title, "status": "not reached", "issues": []}
            continue
        issues = fn(root, protocol) if (st == "01" or protocol) else ["01_protocol/pico.yaml missing: the contract comes first"]
        result[st] = {"title": title, "status": "FAIL" if issues else "PASS", "issues": issues}
    return result


def to_markdown(root: Path, result: dict) -> str:
    lines = [f"# Methods gate: {root.name}", ""]
    for st, r in result.items():
        lines.append(f"## Stage {st}: {r['title']} — {r['status']}")
        lines.append("")
        lines += [f"- {i}" for i in r["issues"]] or (["- all checks pass"] if r["status"] == "PASS" else ["- inputs not created yet"])
        lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", required=True, type=Path)
    ap.add_argument("--stage", action="append", choices=STAGES + ("7", "1", "5", "6", "8"), default=[])
    ap.add_argument("--all", action="store_true", help="every stage the project has reached")
    ap.add_argument("--out", help="markdown report path, relative to --root")
    ap.add_argument("--json", help="JSON report path, relative to --root")
    ap.add_argument("--advance-only", action="store_true", help="fail only if a later stage was started after a failing one")
    ap.add_argument("--quiet", action="store_true", help="print only failing stages")
    args = ap.parse_args(argv)
    if not args.root.is_dir():
        print(f"error: {args.root} is not a directory", file=sys.stderr)
        return 2
    stages = [s.zfill(2) for s in args.stage] or (list(STAGES) if args.all else [])
    if not stages:
        print("error: give --stage or --all", file=sys.stderr)
        return 2
    try:
        result = run(args.root, stages, skip_unreached=args.all)
    except (yaml.YAMLError, json.JSONDecodeError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    md = to_markdown(args.root, result)
    if args.out:
        (args.root / args.out).parent.mkdir(parents=True, exist_ok=True)
        (args.root / args.out).write_text(md, encoding="utf-8")
    if args.json:
        (args.root / args.json).parent.mkdir(parents=True, exist_ok=True)
        (args.root / args.json).write_text(json.dumps(result, indent=2), encoding="utf-8")
    if args.advance_only:
        blocking = blocking_stages(result)
        if blocking:
            print(f"Methods gate ({args.root.name}): work has moved past failing stage(s) {', '.join(blocking)}. "
                  "Fix these before continuing:")
            for st in blocking:
                for i in result[st]["issues"]:
                    print(f"- [{st}] {i}")
            return 1
        failing = [st for st, r in result.items() if r["status"] == "FAIL"]
        if failing and not args.quiet:
            print(f"Methods gate ({args.root.name}): stage(s) {', '.join(failing)} not passing yet (current work).")
        return 0
    if args.quiet:
        failing = {st: r for st, r in result.items() if r["status"] == "FAIL"}
        md = to_markdown(args.root, failing) if failing else f"Methods gate ({args.root.name}): pass"
    print(md)
    return 1 if any(r["status"] == "FAIL" for r in result.values()) else 0


def blocking_stages(result: dict) -> list[str]:
    """Failing stages that a later, already started stage depends on."""
    order = [st for st in STAGES if st in result]
    started = [st for st in order if result[st]["status"] != "not reached"]
    return [st for st in order if result[st]["status"] == "FAIL" and any(order.index(l) > order.index(st) for l in started)]


if __name__ == "__main__":
    sys.exit(main())
