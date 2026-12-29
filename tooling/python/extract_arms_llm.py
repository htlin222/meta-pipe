#!/usr/bin/env python3
"""Arm-level extraction from the best available source per record.

Source preference, strongest provenance first:
    1. Europe PMC full-text XML   (tier3_epmc_fulltext)
    2. downloaded PDF             (tier3_pdf_fulltext)
    3. abstract                   (tier4_abstract)

The single rule this script exists to enforce: **a cell is copied from the
source or it is blank**. The model is instructed to answer `NR` for anything the
source does not state, and every numeric field carries a derivation label so a
Stage 06 sensitivity analysis can drop derived rows and see whether the result
moves. Percentages are never converted to counts here unless the arm N is also
present in the same source.

The outcome and the treatment nodes are the project's own: the outcome from
`--outcome` or the protocol's single primary outcome, the nodes from
`--nodes-file` or `analysis_plan.nodes` in 01_protocol/pico.yaml (`--no-nodes`
for a pairwise review). The run stops when they are not given. The event
columns keep their first project's names (`pcr_events`, `pcr_pct`,
`pcr_definition`); the `outcome` column says which outcome they hold.

Usage:
    uv run tooling/python/extract_arms_llm.py --project <name> [--outcome "<name>"]
        [--nodes-file nodes.txt | --no-nodes] [--shard i/n]
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path

import llm_backend
from protocol_plan import nodes_for, outcome_for

COLS = [
    "record_id", "trial_name", "nctid", "year", "design", "country_region",
    "arm_label", "node", "chemo_backbone", "anthracycline", "cycles",
    "n_randomized", "n_evaluable",
    "outcome", "pcr_events", "pcr_pct", "pcr_definition", "pcr_derivation",
    "efs_hr", "efs_ci", "efs_comparison", "os_hr", "os_ci", "median_followup",
    "cardiac_n", "grade3plus_ae_n", "discontinuation_ae_n",
    "hr_positive_pct", "node_positive_pct",
    "source", "source_tier", "extraction_notes",
]

OTHER_NODE = "other"  # an arm that matches none of the project's nodes


def _root() -> Path:
    env = os.environ.get("MA_PIPE_ROOT")
    r = Path(env).resolve() if env else Path(__file__).resolve().parent.parent.parent
    assert (r / "projects").is_dir()
    return r


def claude(prompt: str, timeout: int = 240) -> str:
    """One LLM call through the configured backend (MA_LLM_BACKEND; see llm_backend.py)."""
    return llm_backend.complete(prompt, timeout=timeout)


def pdf_text(pdff: Path, max_pages: int = 14, limit: int = 40000) -> tuple[str, str]:
    """(text, problem). A PDF that is on disk but cannot be read is a problem to report, not a missing full text."""
    try:
        from extract_pdf_text import extract_text_from_pdf
        res = extract_text_from_pdf(pdff, max_pages=max_pages) or {}
    except Exception as e:  # noqa: BLE001 - the reason goes into the output row
        return "", f"{type(e).__name__}: {e}"
    if res.get("error"):
        return "", str(res["error"])
    text = (res.get("text") or "")[:limit]
    if not text.strip():
        return "", "no text layer in the first pages (a scanned image?)"
    return text, ""


def xml_text(p: Path, limit: int = 40000) -> str:
    raw = p.read_text(encoding="utf-8", errors="replace")
    raw = re.sub(r"<(ref-list|back|fn-group)\b.*?</\1>", " ", raw, flags=re.S | re.I)
    txt = re.sub(r"<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", txt)[:limit]


def build_prompt(rec: dict, body: str, tier: str, outcome: str, nodes: list[tuple[str, str]]) -> str:
    if nodes:
        node_block = "TREATMENT NODES (code, then definition):\n" + "\n".join(f"{c} {d}".strip() for c, d in nodes)
        node_block += f"\n{OTHER_NODE} regimen matching none of the above"
        node_key = "one of " + ", ".join(f'"{c}"' for c, _ in nodes) + f' or "{OTHER_NODE}"'
    else:
        node_block = "TREATMENT NODES: none defined for this review."
        node_key = '"NR"'
    return f"""You are extracting arm-level data from a clinical trial report for a meta-analysis.

ABSOLUTE RULE: copy numbers from the SOURCE TEXT below. If the source does not
state a value, output "NR". Never estimate, infer from another trial, or recall
it from memory. A blank cell is correct; an invented cell is a serious error.

OUTCOME TO EXTRACT: {outcome}
(the keys pcr_events, pcr_pct and pcr_definition below hold THIS outcome, whatever their names)

{node_block}

SOURCE TYPE: {tier}
TITLE: {rec.get('title','')}
NCT: {rec.get('nctid','')}

SOURCE TEXT:
{body}

TASK: identify EVERY randomized arm and output one JSON object per arm.
Output ONLY a JSON array, no prose, no markdown fence.

Each object must have exactly these keys:
{{"arm_label": str, "node": {node_key},
 "chemo_backbone": str or "NR", "anthracycline": "yes"/"no"/"NR", "cycles": str or "NR",
 "n_randomized": int or "NR", "n_evaluable": int or "NR",
 "pcr_events": int or "NR", "pcr_pct": float or "NR",
 "pcr_definition": the outcome's definition in the source's words (and time point), or "not_stated",
 "efs_hr": str or "NR", "efs_ci": str or "NR", "efs_comparison": str or "NR",
 "os_hr": str or "NR", "os_ci": str or "NR", "median_followup": str or "NR",
 "cardiac_n": int or "NR", "grade3plus_ae_n": int or "NR",
 "discontinuation_ae_n": int or "NR",
 "hr_positive_pct": float or "NR", "node_positive_pct": float or "NR",
 "source_locator": str}}

RULES:
- pcr_events: the number of patients with the outcome named above, and no other
  outcome. Give the COUNT only if the source states a count. If the source
  gives only a percentage, put the percentage in pcr_pct and "NR" in pcr_events.
  Do NOT multiply it out yourself.
- grade3plus_ae_n must be the number of PATIENTS with at least one grade >=3
  event. Do NOT sum individual adverse-event terms - one patient can have
  several. If only per-term counts exist, answer "NR".
- cardiac_n: patients with symptomatic cardiac dysfunction or a protocol-defined
  LVEF decline. If only asymptomatic LVEF data exist, still report it and say so
  in source_locator.
- source_locator: where in the source each arm's numbers came from, e.g.
  "Table 2" / "Results, para 3" / "abstract".
- If the source is an abstract and does not break results down by arm, output
  one object per arm with "NR" for the values you cannot attribute to a specific
  arm. Do NOT assign an unattributed number to an arm.
"""


def parse(text: str) -> list:
    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        return []
    try:
        data = json.loads(m.group(0))
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []


COUNT_COLS = ["n_randomized", "n_evaluable", "pcr_events", "cardiac_n", "grade3plus_ae_n", "discontinuation_ae_n"]
PCT_COLS = ["pcr_pct", "hr_positive_pct", "node_positive_pct"]
EVENT_COLS = ["pcr_events", "cardiac_n", "grade3plus_ae_n", "discontinuation_ae_n"]


def _number(text: str) -> float | None:
    t = text.replace(",", "").strip().rstrip("%").strip()
    try:
        return float(t)
    except ValueError:
        return None


def clean_numbers(r: dict) -> list[str]:
    """Blank every numeric cell that cannot be the number it claims to be; return what was blanked.

    "A cell is copied from the source or it is blank": a count must be a
    non-negative whole number (22.5 is a percentage multiplied out, "not
    reported" is not a count), a percentage lies in 0-100, and nobody can have
    more events than the arm has patients. Such a cell is not corrected, it is
    left blank and named, so Stage 06 never pools it as a reported count.
    """
    notes = []
    for c in COUNT_COLS:
        if r.get(c):
            x = _number(r[c])
            if x is None or x < 0 or x != int(x):
                notes.append(f"{c} {r[c]!r} is not a count")
                r[c] = ""
            else:
                r[c] = str(int(x))
    for c in PCT_COLS:
        if r.get(c):
            x = _number(r[c])
            if x is None or not 0 <= x <= 100:
                notes.append(f"{c} {r[c]!r} is not a percentage")
                r[c] = ""
            else:
                r[c] = f"{x:g}"
    sizes = [int(r[c]) for c in ("n_randomized", "n_evaluable") if r.get(c)]
    for c in EVENT_COLS:
        if r.get(c) and sizes and int(r[c]) > max(sizes):
            notes.append(f"{c} {r[c]} exceeds the arm size {max(sizes)}")
            r[c] = ""
    return notes


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--project", required=True)
    ap.add_argument("--outcome", default=None,
                    help="outcome to extract (default: the protocol's one primary outcome)")
    ap.add_argument("--nodes-file", default=None,
                    help='treatment nodes, one "CODE definition" per line (default: analysis_plan.nodes in pico.yaml)')
    ap.add_argument("--no-nodes", action="store_true", help="the review has no treatment nodes (pairwise)")
    ap.add_argument("--shard", default=None)
    ap.add_argument("--workers", type=int, default=None,
                    help="parallel LLM calls (default MA_LLM_CONCURRENCY, else 6; 1 = serial)")
    args = ap.parse_args()

    proj = _root() / "projects" / args.project
    outcome = outcome_for(proj, args.outcome)
    nodes = nodes_for(proj, args.nodes_file, args.no_nodes)
    codes = {c.lower(): c for c, _ in nodes} | {OTHER_NODE: OTHER_NODE}
    print(f"Outcome extracted: {outcome}")
    print("Treatment nodes: " + (", ".join(c for c, _ in nodes) if nodes else "none (--no-nodes)"))
    ft = {r["record_id"]: r for r in csv.DictReader(open(proj / "04_fulltext/fulltext_decisions.csv", encoding="utf-8"))}
    man = {r["record_id"]: r for r in csv.DictReader(open(proj / "04_fulltext/manifest.csv", encoding="utf-8"))}
    sdb = {r["RecordID"]: r for r in csv.DictReader(open(proj / "03_screening/screening-database.csv", encoding="utf-8"))}
    inc = [r for r in ft.values() if r["FT_Final_Decision"] == "include"]
    inc.sort(key=lambda r: r["record_id"])

    out_dir = proj / "05_extraction" / "llm_shards"
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.shard:
        i, n = (int(x) for x in args.shard.split("/"))
        inc = inc[i - 1::n]
        out_csv = out_dir / f"arms.shard-{i:03d}-of-{n:03d}.csv"
    else:
        out_csv = proj / "05_extraction" / "arms_llm.csv"

    epmc = proj / "05_extraction/sources/epmc"
    def _one(item):
        """Everything for one record; independent of every other record, so safe in a thread."""
        k, rec = item
        out = []
        pdf_problem = ""
        rid = rec["record_id"]
        m = man.get(rid, {})
        s = sdb.get(rid, {})
        xmlf = epmc / f"{rid}.xml"
        pdff = proj / "04_fulltext" / (m.get("file_path") or "")
        if xmlf.exists():
            body, tier, src = xml_text(xmlf), "tier3_epmc_fulltext", f"EuropePMC fullTextXML {rid}"
        elif m.get("file_path") and pdff.exists():
            body, pdf_problem = pdf_text(pdff)
            tier, src = "tier3_pdf_fulltext", str(pdff.relative_to(proj))
        else:
            # A licence-restricted database abstract never goes to the LLM (AIUse, ai_screen.py).
            restricted = (s.get("AIUse") or "").strip().lower() == "restricted"
            body, tier, src = "" if restricted else (s.get("Abstract") or "")[:8000], "tier4_abstract", f"abstract ({m.get('source','')})"

        base = {c: "" for c in COLS} | {
            "record_id": rid, "trial_name": (rec.get("title") or "")[:90],
            "nctid": m.get("nctid", ""), "year": m.get("year", ""),
            "country_region": "", "outcome": outcome, "source": src, "source_tier": tier,
        }
        if pdf_problem:
            # The full text was retrieved and could not be read: a failure, not "no source".
            base["extraction_notes"] = f"extraction error: {src} could not be read: {pdf_problem}"[:300]
            out.append(base)
            llm_backend.say(f"[{k}/{len(inc)}] {rid}: ERROR (unreadable PDF)")
            return out
        if not body.strip():
            base["extraction_notes"] = "no source text available"
            out.append(base)
            llm_backend.say(f"[{k}/{len(inc)}] {rid}: NO SOURCE")
            return out
        try:
            arms = parse(claude(build_prompt({**base, "title": rec.get("title", "")}, body, tier, outcome, nodes)))
        except Exception as e:
            base["extraction_notes"] = f"extraction error: {e}"
            out.append(base)
            llm_backend.say(f"[{k}/{len(inc)}] {rid}: ERROR {e}")
            return out
        if not arms:
            base["extraction_notes"] = "model returned no parsable arms"
            out.append(base)
            llm_backend.say(f"[{k}/{len(inc)}] {rid}: no arms parsed")
            return out
        for a in arms:
            r = dict(base)
            for c in COLS:
                v = a.get(c)
                if v is not None and str(v).strip().upper() != "NR":
                    r[c] = str(v).strip()
            r["outcome"] = outcome  # set by the run, never by the model
            blanked = clean_numbers(r)
            if r["node"]:
                known = codes.get(r["node"].lower()) if nodes else None
                if known is None:
                    blanked.append(f"node {r['node']!r} is not a node of this project")
                r["node"] = known or ""
            r["pcr_derivation"] = (
                "reported_count" if r["pcr_events"] else
                ("pct_only_no_count" if r["pcr_pct"] else "unavailable")
            )
            r["extraction_notes"] = str(a.get("source_locator", ""))[:120]
            if blanked:
                r["extraction_notes"] = ("LEFT BLANK, check the source: " + "; ".join(blanked) + ". " + r["extraction_notes"]).strip()
            out.append(r)
        llm_backend.say(f"[{k}/{len(inc)}] {rid}: {len(arms)} arms ({tier})")
        return out

    # One independent LLM call per record, run concurrently (--workers /
    # MA_LLM_CONCURRENCY); rows are collected in input order, so the CSV is
    # identical to a serial run's.
    rows = []
    for out, err in llm_backend.map_ordered(_one, list(enumerate(inc, 1)), args.workers, label="reports"):
        if err is not None:
            raise err
        rows.extend(out)

    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    print(f"\nwrote {len(rows)} rows -> {out_csv}")
    failed = sorted({r["record_id"] for r in rows
                     if r["extraction_notes"].startswith(("extraction error", "model returned no parsable arms"))})
    # The AI-use log counts reports with extracted arms: not arm rows, and not the reports that failed.
    no_source = {r["record_id"] for r in rows if r["extraction_notes"] == "no source text available"}  # no model call
    llm_backend.record_use(proj, "arm-level data extraction",
                           len({r["record_id"] for r in rows} - set(failed) - no_source),
                           str(out_csv), n_failed=len(failed))
    if failed:
        raise SystemExit(f"ERROR: {len(failed)} report(s) were not extracted (see extraction_notes): "
                         f"{', '.join(failed[:10])}. Rerun or extract them by hand.")


if __name__ == "__main__":
    main()
