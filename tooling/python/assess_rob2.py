#!/usr/bin/env python3
"""RoB 2 assessment for randomized trials, from retrieved full text only.

A risk-of-bias judgement needs the methods section. An abstract cannot support
one: it does not say how the sequence was generated, whether allocation was
concealed, how many patients were lost, or whether the analysis was
pre-specified. So trials whose full text was not retrieved are recorded as
`no_full_text` with every domain blank -- not as "low risk" and not as "some
concerns", because neither has been assessed.

Each domain gets its own written rationale. RoB 2 is assessed for one result,
so the outcome is part of the question: it comes from `--outcome` or from the
protocol's single primary outcome (`outcomes.primary` in 01_protocol/pico.yaml),
and the run stops when neither names one. (The prompt once named pCR and
anti-HER2 trials for every project.)

Usage:
    uv run tooling/python/assess_rob2.py --project <name> [--outcome "<name>"] [--shard i/n]
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
from pathlib import Path

import llm_backend
from protocol_plan import outcome_for

COLS = [
    "record_id", "trial_name", "nctid", "outcome_assessed",
    "d1_randomization", "d1_rationale",
    "d2_deviations", "d2_rationale",
    "d3_missing_data", "d3_rationale",
    "d4_measurement", "d4_rationale",
    "d5_selective_reporting", "d5_rationale",
    "overall", "overall_rationale", "source", "source_tier",
]


DOMAINS = ["d1_randomization", "d2_deviations", "d3_missing_data", "d4_measurement", "d5_selective_reporting"]
_LEVELS = {"low": "Low", "some concerns": "Some concerns", "high": "High"}


def _level(value) -> str | None:
    """One of the three RoB 2 judgements, or None for anything else (blank, "Unclear", "N/A")."""
    v = re.sub(r"\s+", " ", str(value if value is not None else "")).strip().lower()
    v = re.sub(r"\s*risk( of bias)?$", "", v)
    return _LEVELS.get(v)


def judge(d) -> dict:
    """Check one LLM answer against the RoB 2 overall rule and return the row's cells.

    Source: [sterne2019] in ma-data-extraction/references/methods.bib.

    The overall judgement is a function of the five domain judgements: Low only
    when all five are Low, High when any is High, otherwise Some concerns; the
    assessor may raise several Some concerns to High but never lower the result.
    So the overall cell is derived here and not copied from the model. A domain
    that is missing or is not one of the three judgements has not been assessed:
    the row is an error, never "Low" by omission.
    """
    if not isinstance(d, dict):
        return {"overall": "error", "overall_rationale": "assessment error: the answer held no JSON object"}
    row = {c: str(d.get(c, ""))[:400] for c in COLS if c in d}
    levels = {k: _level(d.get(k)) for k in DOMAINS}
    bad = [k for k, v in levels.items() if v is None]
    if bad:
        row["overall"] = "error"
        row["overall_rationale"] = (
            "assessment error: no Low / Some concerns / High judgement for "
            + ", ".join(f"{k} ({str(d.get(k, 'missing'))[:30]!r})" for k in bad)
            + "; the overall judgement needs all five domains"
        )
        return row
    row.update(levels)
    n_some = sum(v == "Some concerns" for v in levels.values())
    if "High" in levels.values():
        derived = "High"
    elif n_some == 0:
        derived = "Low"
    else:
        derived = "Some concerns"
    stated = _level(d.get("overall"))
    if stated == derived or (stated == "High" and n_some >= 2):
        row["overall"] = stated
    else:
        row["overall"] = derived
        row["overall_rationale"] = (
            f"Overall set to {derived} by the RoB 2 rule from the domain judgements "
            f"(the model answered {str(d.get('overall', 'nothing'))[:30]!r}). "
            + str(d.get("overall_rationale", ""))
        )[:400]
    return row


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
    raw = re.sub(r"<(ref-list|back)\b.*?</\1>", " ", raw, flags=re.S | re.I)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw))[:limit]


PROMPT = """You are performing a Cochrane Risk of Bias 2 (RoB 2) assessment of a
randomized trial, for this outcome: {outcome}

Judge ONLY from the source text below. If the source does not describe a domain,
judge "Some concerns" and say explicitly in the rationale that the information
was not reported -- do NOT assume good practice from a journal's reputation and
do NOT judge "Low" merely because nothing bad is mentioned.

For D4, say who assessed this outcome in THIS trial and whether they knew the
allocated intervention (blinded or central assessment, or an assessor aware of
the arm). Do not carry an answer over from other trials of the same kind.

SOURCE TEXT:
{body}

Output ONLY a JSON object, no prose, no markdown fence:
{{"d1_randomization": "Low"|"Some concerns"|"High", "d1_rationale": "<= 40 words, specific to this trial",
 "d2_deviations": ..., "d2_rationale": ...,
 "d3_missing_data": ..., "d3_rationale": ...,
 "d4_measurement": ..., "d4_rationale": ...,
 "d5_selective_reporting": ..., "d5_rationale": ...,
 "overall": "Low"|"Some concerns"|"High", "overall_rationale": "<= 40 words"}}

RoB 2 overall rule: High if ANY domain is High; Low only if ALL domains are Low;
otherwise Some concerns.
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--project", required=True)
    ap.add_argument("--outcome", default=None,
                    help="outcome whose result is assessed (default: the protocol's one primary outcome)")
    ap.add_argument("--shard", default=None)
    ap.add_argument("--workers", type=int, default=None,
                    help="parallel LLM calls (default MA_LLM_CONCURRENCY, else 6; 1 = serial)")
    args = ap.parse_args()

    proj = _root() / "projects" / args.project
    outcome = outcome_for(proj, args.outcome)
    print(f"Outcome assessed: {outcome}")
    ft = {r["record_id"]: r for r in csv.DictReader(open(proj / "04_fulltext/fulltext_decisions.csv", encoding="utf-8"))}
    man = {r["record_id"]: r for r in csv.DictReader(open(proj / "04_fulltext/manifest.csv", encoding="utf-8"))}
    inc = sorted([r for r in ft.values() if r["FT_Final_Decision"] == "include"], key=lambda r: r["record_id"])

    out_dir = proj / "08_reviews" / "rob2_shards"
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.shard:
        i, n = (int(x) for x in args.shard.split("/"))
        inc = inc[i - 1::n]
        out_csv = out_dir / f"rob2.shard-{i:03d}-of-{n:03d}.csv"
    else:
        out_csv = proj / "08_reviews" / "rob2_assessment.csv"

    epmc = proj / "05_extraction/sources/epmc"
    def _one(item):
        """Everything for one record; independent of every other record, so safe in a thread."""
        k, rec = item
        out = []
        pdf_problem = ""
        rid = rec["record_id"]
        m = man.get(rid, {})
        base = {c: "" for c in COLS} | {
            "record_id": rid, "trial_name": (rec.get("title") or "")[:90],
            "nctid": m.get("nctid", ""), "outcome_assessed": outcome,
        }
        xmlf = epmc / f"{rid}.xml"
        pdff = proj / "04_fulltext" / (m.get("file_path") or "")
        if xmlf.exists():
            body, tier, src = xml_text(xmlf), "tier3_epmc_fulltext", f"EuropePMC fullTextXML {rid}"
        elif m.get("file_path") and pdff.exists():
            body, pdf_problem = pdf_text(pdff)
            tier, src = "tier3_pdf_fulltext", str(pdff.relative_to(proj))
        else:
            body, tier, src = "", "no_full_text", ""

        if pdf_problem:
            # The full text was retrieved and could not be read. That is a failure to
            # fix (replace the file, OCR it), not a trial without a full text.
            base["source"], base["source_tier"] = src, tier
            base["overall"] = "error"
            base["overall_rationale"] = f"assessment error: {src} could not be read: {pdf_problem}"[:300]
            out.append(base)
            llm_backend.say(f"[{k}/{len(inc)}] {rid}: ERROR (unreadable PDF)")
            return out
        if not body.strip():
            base["source_tier"] = "no_full_text"
            base["overall"] = "not_assessable"
            base["overall_rationale"] = (
                "No full text retrieved. RoB 2 needs the methods section; an abstract "
                "cannot support a judgement, so no domain is rated."
            )
            out.append(base)
            llm_backend.say(f"[{k}/{len(inc)}] {rid}: not assessable (no full text)")
            return out
        try:
            txt = claude(PROMPT.format(body=body, outcome=outcome))
            mm = re.search(r"\{.*\}", txt, re.S)
            d = json.loads(mm.group(0)) if mm else None
        except Exception as e:
            base["source_tier"] = tier
            base["overall"] = "error"
            base["overall_rationale"] = f"assessment error: {e}"[:150]
            out.append(base)
            llm_backend.say(f"[{k}/{len(inc)}] {rid}: ERROR")
            return out
        base.update(judge(d))
        base["source"], base["source_tier"] = src, tier
        out.append(base)
        llm_backend.say(f"[{k}/{len(inc)}] {rid}: overall={base.get('overall','')}")
        return out

    # One independent LLM call per record, run concurrently (--workers /
    # MA_LLM_CONCURRENCY); rows are collected in input order, so the CSV is
    # identical to a serial run's.
    rows = []
    for out, err in llm_backend.map_ordered(_one, list(enumerate(inc, 1)), args.workers, label="trials"):
        if err is not None:
            raise err
        rows.extend(out)

    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    print(f"\nwrote {len(rows)} rows -> {out_csv}")
    failed = [r["record_id"] for r in rows if r["overall"] == "error"]
    # The AI-use log counts the trials the model assessed, not the ones it failed on.
    assessed = sum(r["overall"] not in ("error", "not_assessable") for r in rows)  # not_assessable: no model call
    llm_backend.record_use(proj, "risk-of-bias assessment (RoB 2)", assessed, str(out_csv), n_failed=len(failed))
    if failed:
        raise SystemExit(f"ERROR: {len(failed)} of {len(rows)} trial(s) have no RoB 2 assessment "
                         f"(overall = error): {', '.join(failed[:10])}. Rerun or assess them by hand.")


if __name__ == "__main__":
    main()
