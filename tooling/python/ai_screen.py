#!/usr/bin/env python3
"""
AI-powered screening for meta-analysis projects.
Uses the configured LLM backend (llm_backend.py: claude / codex / gemini CLI,
any OpenAI-compatible endpoint, or a custom command; MA_LLM_BACKEND) to screen
studies against project eligibility criteria.

Supports two stages:
  - abstract (default): screen title/abstract from screening-database.csv
  - fulltext: re-screen included studies against full text (web/PDF) from manifest.csv

Topic-agnostic: reads eligibility.md from any project and applies generic
PICO-based exclusion codes. Outputs conform to the dual-review schema so
the result plugs directly into dual_review_agreement.py.

Usage:
    uv run tooling/python/ai_screen.py --project <name>
    uv run tooling/python/ai_screen.py --project <name> --reviewer 2
    uv run tooling/python/ai_screen.py --project <name> --stage fulltext
    uv run tooling/python/ai_screen.py --project <name> --stage fulltext --reviewer 2
"""

import argparse
import csv
import json as _json
import os
import re
import sys
from pathlib import Path

import llm_backend
from datetime import datetime, timezone
from typing import Optional, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ma-end-to-end" / "scripts"))
from validate_stage_transition import SOURCE_ABSENT, manifest_source_path, source_revision  # noqa: E402


def _resolve_meta_pipe_root() -> Path:
    """Resolve the meta-pipe repo root.

    Order: $MA_PIPE_ROOT env var → module-relative (tooling/python/../..).
    The assert guards against the script being copied outside the repo.
    """
    env_root = os.environ.get("MA_PIPE_ROOT")
    if env_root:
        root = Path(env_root).resolve()
    else:
        root = Path(__file__).resolve().parent.parent.parent
    assert (root / "projects").is_dir(), (
        f"META_PIPE_ROOT={root} does not contain a projects/ directory. "
        "Set MA_PIPE_ROOT to the repo root."
    )
    return root


META_PIPE_ROOT = _resolve_meta_pipe_root()

def _assert_llm_backend() -> None:
    """Fail fast if the configured LLM backend (MA_LLM_BACKEND) cannot run."""
    llm_backend.check_available()
    print(f"LLM backend: {llm_backend.describe()}", file=sys.stderr)


EXCLUSION_CODES = """\
- P1: Wrong population
- P2: Wrong age group
- I1: Wrong intervention
- I2: Intervention used for wrong indication
- C1: Wrong comparator
- S1: Wrong study design (review/meta-analysis/editorial/commentary)
- S2: Case report or small series below minimum sample size
- S3: Preclinical/in vitro/animal study
- S4: Study protocol without results
- O1: No relevant outcomes reported
- O2: Insufficient follow-up duration
- T1: Outside date range
- T2: Conference abstract too old without full publication
- L1: Language not meeting criteria
- D1: Duplicate or superseded publication
- NONE: No exclusion (use for INCLUDE or MAYBE decisions)"""


def _invoke_claude(prompt: str, timeout: int) -> str:
    """Send one prompt to the configured LLM backend and return the answer text.

    Name kept for compatibility; the backend is chosen by llm_backend
    (MA_LLM_BACKEND: claude, codex, gemini, openai-compatible HTTP, or any
    stdin/stdout command). See docs/AGENT_PORTABILITY.md.
    """
    try:
        return llm_backend.complete(prompt, timeout=timeout)
    except llm_backend.LLMError as e:
        raise RuntimeError(str(e)) from e


def load_eligibility_criteria(project_path: Path) -> str:
    """Load PICO criteria from project's eligibility.md."""
    eligibility_file = project_path / "01_protocol" / "eligibility.md"
    if eligibility_file.exists():
        return eligibility_file.read_text()
    return ""


def screen_fulltext_one(
    title: str,
    record_id: str,
    doi: str,
    pmid: str,
    eligibility_criteria: str,
    pdf_path: Optional[Path] = None,
    abstract: str = "",
    retrieval_status: str = "",
) -> dict:
    """
    Call the LLM backend to re-screen a study at the full-text stage.
    Uses local PDF text. Missing or unparseable source text requires review.
    Returns dict with decision, reason, confidence, exclusion_code.
    """
    pdf_text = ""
    if pdf_path and pdf_path.exists():
        print(f"   (Extracting text from {pdf_path.name}...)")
        try:
            # The module is extract_pdf_text.py and the function is
            # extract_text_from_pdf. The previous `from llm_extract import
            # extract_pdf_text` named a module that does not exist in this repo,
            # so every downloaded PDF was silently ignored and full-text
            # screening degraded to a web search for every record.
            from extract_pdf_text import extract_text_from_pdf

            _res = extract_text_from_pdf(pdf_path, max_pages=10)
            # returns a dict with metadata, not a bare string
            pdf_text = _res.get("text", "") if isinstance(_res, dict) else str(_res)
            if isinstance(_res, dict) and _res.get("error"):
                print(f"   (PDF extraction reported: {_res['error']})")
        except Exception as e:
            print(f"   (PDF extraction failed: {e})")
            pdf_text = ""

    prompt_context = f"STUDY TO SCREEN:\nRecord ID: {record_id}\nTitle: {title}\nDOI: {doi}\nPMID: {pmid}\n"
    if pdf_text.strip():
        prompt_context += f"\nFULL TEXT CONTENT (first 10 pages):\n{pdf_text[:15000]}\n"
        search_instruction = (
            "2. EVIDENCE AVAILABLE: the full text is provided above. Evaluate ALL "
            "eligibility criteria against it. Reserve UNCLEAR for genuine ambiguity "
            "in the document, not for extraction difficulty."
        )
    else:
        return {
            "decision": "unclear",
            "reason": "No readable full-text content. Retrieve or inspect the report manually.",
            "confidence": "LOW",
            "exclusion_code": "NONE",
        }

    prompt = f"""You are an expert systematic reviewer performing FULL-TEXT eligibility screening for a meta-analysis.

This study was previously INCLUDED at the title/abstract stage. Your task is to re-evaluate
its eligibility using the FULL TEXT of the article. Be more stringent than abstract screening —
at this stage, the study must clearly satisfy ALL eligibility criteria.

ELIGIBILITY CRITERIA (from the project protocol -- read carefully):
{eligibility_criteria}

{prompt_context}

INSTRUCTIONS:
{search_instruction}
3. Pay special attention to: study design details, exact population definitions,
   intervention/comparator specifics, outcome measurement methods, and follow-up duration.
4. Use UNCLEAR when the available excerpt does not establish the protocol criteria.
5. Document the specific reason with reference to which criterion failed.

Respond in this EXACT format (one line each, no markdown, no extra text):
DECISION: [INCLUDE/EXCLUDE/UNCLEAR]
REASON: [Brief explanation referencing specific full-text content]
CONFIDENCE: [HIGH/MEDIUM/LOW]
EXCLUSION_CODE: [code or NONE]

Exclusion codes:
{EXCLUSION_CODES}
"""

    # 180s: tool use / long full-text prompts need more than the default 120s
    text = _invoke_claude(prompt, timeout=180)

    # Default to UNCLEAR, never to exclude.
    # A parse failure, a timeout, or a full text the model could not reach is a
    # RETRIEVAL/TOOLING outcome, not an eligibility judgement. Defaulting such a
    # record to "exclude" silently converts an infrastructure failure into a
    # PRISMA exclusion-with-reason and drops eligible trials: in a pilot, 6 of 8
    # records defaulted this way, including a neoadjuvant T-DM1 + pertuzumab
    # trial that plainly meets the criteria. Unclear records advance to human
    # adjudication instead.
    parsed = {
        "decision": "unclear",
        "reason": "Unable to determine from available full text — advanced for adjudication",
        "confidence": "LOW",
        "exclusion_code": "NONE",
    }
    fields_seen = set()
    for line in text.strip().split("\n"):
        line = line.strip()
        if line.startswith("DECISION:"):
            parsed["decision"] = line.split(":", 1)[1].strip().lower()
        elif line.startswith("REASON:"):
            fields_seen.add("reason")
            parsed["reason"] = line.split(":", 1)[1].strip()
        elif line.startswith("CONFIDENCE:"):
            parsed["confidence"] = line.split(":", 1)[1].strip()
        elif line.startswith("EXCLUSION_CODE:"):
            parsed["exclusion_code"] = line.split(":", 1)[1].strip()

    # Anything that is not a clean include/exclude becomes `unclear`, which
    # advances the record rather than silently excluding it.
    if parsed["decision"] not in ("include", "exclude") or "reason" not in fields_seen or not parsed["reason"]:
        parsed["decision"] = "unclear"

    return parsed


NEEDS_REVIEW = "NEEDS HUMAN REVIEW"


def read_decision(value) -> Optional[str]:
    """The one title/abstract label an answer names (include, exclude, maybe), or None.

    "[EXCLUDE]", "Exclude." and "exclude - wrong design" name one label. "INCLUDE/EXCLUDE",
    "probably not relevant" and an empty answer name none: they are not a decision.
    """
    found = set(re.findall(r"\b(include|exclude|maybe)d?\b", str(value or "").lower()))
    return found.pop() if len(found) == 1 else None


def settle_abstract_decision(raw_decision, reason: str, confidence: str, code: str, abstract: str) -> dict:
    """Turn what the model answered into a decision that is safe to write.

    Two pipeline settings, both failing towards a person and never towards exclusion
    (the same stance as rule 1 of resolve_screening_conflicts.py):
    - an answer with no readable decision is "maybe", marked for human review; it is
      not copied into the decisions file as a label nothing downstream knows;
    - a record with no abstract is not excluded by the model on its title alone: the
      exclusion is kept in the reason and the record is "maybe", marked for human review.
    """
    decision = read_decision(raw_decision)
    reason = (reason or "").strip()
    code = (code or "NONE").strip() or "NONE"
    if decision is None:
        said = str(raw_decision or "").strip()[:60]
        return {
            "decision": "maybe",
            "reason": f"{NEEDS_REVIEW}: the AI answer gave no readable decision ({said!r})."
                      + (f" It said: {reason}" if reason else ""),
            "confidence": "LOW",
            "exclusion_code": "NONE",
        }
    if decision == "exclude" and not (abstract or "").strip():
        return {
            "decision": "maybe",
            "reason": f"{NEEDS_REVIEW}: no abstract, so the AI's exclusion on the title alone is not applied. "
                      f"It said: {code}: {reason}",
            "confidence": "LOW",
            "exclusion_code": "NONE",
        }
    if decision != "exclude":
        code = "NONE"
    return {"decision": decision, "reason": reason or "No reason given",
            "confidence": (confidence or "LOW").strip().upper() or "LOW", "exclusion_code": code}


def resolve_fulltext_decision(record: dict) -> None:
    """Finalize agreeing decisions or a documented adjudication."""
    decisions = [
        (record.get(f"FT_Reviewer{reviewer}_Decision") or "").strip().lower()
        for reviewer in (1, 2)
    ]
    adjudicated = (record.get("FT_Adjudicated_Decision") or "").strip().lower()
    reason = (record.get("FT_Adjudication_Reason") or "").strip()
    code = (record.get("FT_Adjudication_Code") or "").strip()
    if adjudicated == "include" and reason:
        final, code = "include", "NONE"
    elif adjudicated == "exclude" and reason and code and code != "NONE":
        final = "exclude"
    elif decisions == ["include", "include"]:
        final, code = "include", "NONE"
    elif decisions == ["exclude", "exclude"]:
        reasons = [(record.get(f"FT_Reviewer{n}_Reason") or "").partition(":") for n in (1, 2)]
        codes = [prefix.strip() if detail.strip() else "" for prefix, _, detail in reasons]
        final, code = ("exclude", codes[0]) if codes[0] == codes[1] and codes[0] not in ("", "NONE") else ("pending", "")
    else:
        final, code = "pending", ""
    record["FT_Final_Decision"] = final
    record["FT_Exclusion_Code"] = code


def screen_batch(records: List[dict], eligibility_criteria: str) -> Dict[int, dict]:
    """Screen several studies in one LLM call.

    One call per record is the most faithful method but is dominated by CLI
    startup (~14s wall for a ~10s model turn), so a large corpus becomes
    infeasible. Batching amortises that startup across K records while still
    requiring a separate, explicitly-keyed judgement per record.

    Returns {position_index: parsed_dict} for whichever records the model
    returned. The caller is responsible for any record missing from the reply --
    it must never be silently dropped.
    """
    blocks = []
    for i, rec in enumerate(records, 1):
        abstract = (rec.get("Abstract") or "").strip()
        blocks.append(
            f"### RECORD {i}\n"
            f"Title: {rec.get('Title', '')}\n"
            f"Authors: {rec.get('Authors', '')}\n"
            f"Journal: {rec.get('Journal', '')}\n"
            f"Year: {rec.get('Year', '')}\n"
            f"Abstract: {abstract[:1200] if abstract else 'NO ABSTRACT AVAILABLE'}"
        )
    joined = "\n\n".join(blocks)

    prompt = f"""You are an expert systematic reviewer screening studies for a meta-analysis.

ELIGIBILITY CRITERIA (from the project protocol -- read carefully):
{eligibility_criteria}

You will screen {len(records)} studies. Judge EACH ONE INDEPENDENTLY on its own
title and abstract. Do not let one record influence another.

{joined}

TASK:
For each record, decide:
1. INCLUDE - clearly meets all eligibility criteria
2. EXCLUDE - clearly violates one or more eligibility criteria
3. MAYBE - uncertain, needs full-text review

When in doubt, prefer MAYBE over EXCLUDE (liberal screening at title/abstract stage).
If a record has no abstract, judge on the title alone and prefer MAYBE unless the
title clearly violates a criterion.

Output EXACTLY one line per record, in this format, no markdown, no extra text:
RECORD <n> | DECISION: <INCLUDE|EXCLUDE|MAYBE> | REASON: <one sentence> | CONFIDENCE: <HIGH|MEDIUM|LOW> | EXCLUSION_CODE: <code or NONE>

You must output exactly {len(records)} lines, numbered 1 to {len(records)}.

Exclusion codes:
{EXCLUSION_CODES}
"""

    timeout = max(120, 25 * len(records))
    text = _invoke_claude(prompt, timeout=timeout)

    out: Dict[int, dict] = {}
    line_re = re.compile(r"RECORD\s*(\d+)\s*\|(.*)", re.I)
    for line in text.strip().splitlines():
        m = line_re.search(line.strip())
        if not m:
            continue
        idx = int(m.group(1))
        if not (1 <= idx <= len(records)) or idx in out:
            continue
        rest = m.group(2)

        def field(name: str, default: str) -> str:
            fm = re.search(rf"{name}\s*:\s*([^|]*)", rest, re.I)
            return fm.group(1).strip() if fm else default

        out[idx] = settle_abstract_decision(
            field("DECISION", ""), field("REASON", ""), field("CONFIDENCE", "LOW"),
            field("EXCLUSION_CODE", "NONE"), records[idx - 1].get("Abstract") or "",
        )
    return out


def screen_one(title, abstract, year, authors, journal, eligibility_criteria) -> dict:
    """
    Call the LLM backend to screen a single study.
    Returns dict with decision, reason, confidence, exclusion_code.
    """
    prompt = f"""You are an expert systematic reviewer screening studies for a meta-analysis.

ELIGIBILITY CRITERIA (from the project protocol -- read carefully):
{eligibility_criteria}

STUDY TO SCREEN:
Title: {title}
Authors: {authors}
Journal: {journal}
Year: {year}
Abstract: {abstract[:1500] if abstract else "No abstract available"}

TASK:
Based on ONLY the title and abstract, decide if this study should be:
1. INCLUDE - clearly meets all eligibility criteria
2. EXCLUDE - clearly violates one or more eligibility criteria
3. MAYBE - uncertain, needs full-text review

When in doubt, prefer MAYBE over EXCLUDE (liberal screening at title/abstract stage).

Respond in this EXACT format (one line each, no markdown, no extra text):
DECISION: [INCLUDE/EXCLUDE/MAYBE]
REASON: [Brief explanation in one sentence]
CONFIDENCE: [HIGH/MEDIUM/LOW]
EXCLUSION_CODE: [code or NONE]

Exclusion codes:
{EXCLUSION_CODES}
"""

    text = _invoke_claude(prompt, timeout=60)

    got = {"DECISION": "", "REASON": "", "CONFIDENCE": "LOW", "EXCLUSION_CODE": "NONE"}
    seen = set()
    for line in text.strip().split("\n"):
        # "DECISION: x", "**Decision:** x", "- DECISION: x"; the first line of each kind counts
        m = re.match(r"[\s*#>_-]*(DECISION|REASON|CONFIDENCE|EXCLUSION_CODE)[\s*_]*:[\s*_]*(.*)", line, re.I)
        if m and m.group(1).upper() not in seen:
            seen.add(m.group(1).upper())
            got[m.group(1).upper()] = m.group(2).strip().strip("*_ ")
    if "DECISION" not in seen:
        got["REASON"] = got["REASON"] or text.strip()[:120]
    return settle_abstract_decision(got["DECISION"], got["REASON"], got["CONFIDENCE"], got["EXCLUSION_CODE"], abstract)


def ai_restricted(record: dict) -> bool:
    """The source's licence forbids sending this record to an LLM; people screen it."""
    return (record.get("AIUse") or "").strip().lower() == "restricted"


def _apply(
    record: dict, res: dict, decision_col: str, reason_col: str, reviewer: int
) -> None:
    record[decision_col] = res["decision"]
    record[reason_col] = (
        f"{res['exclusion_code']}: {res['reason']}"
        if res["exclusion_code"] != "NONE"
        else res["reason"]
    )
    record["Notes"] = (
        record.get("Notes", "") + f" | AI-R{reviewer} confidence={res['confidence']}"
    ).strip(" |")


def _run_batched(
    records: List[dict],
    batch_size: int,
    eligibility: str,
    decision_col: str,
    reason_col: str,
    reviewer: int,
    workers: int | None = None,
) -> None:
    """Screen in batches, falling back to one-by-one for anything not returned.

    A record the model omits is NEVER left undecided or dropped: it is retried
    individually, and only if that also fails is it recorded as 'maybe' with the
    error captured in the reason column.
    """
    pending = [r for r in records if not r.get(decision_col, "").strip() and not ai_restricted(r)]
    print(f"Batched screening: {len(pending)} records, batch size {batch_size}")

    chunks = [pending[i : i + batch_size] for i in range(0, len(pending), batch_size)]
    # Batches are independent LLM calls: run them concurrently. Results come back
    # in input order, so decisions are applied exactly as in a serial run.
    batch_results = llm_backend.map_ordered(
        lambda chunk: screen_batch(chunk, eligibility), chunks, workers, label="batches"
    )
    missing = []
    for chunk, (results, exc) in zip(chunks, batch_results):
        if exc is not None:  # one bad batch must not abort the run
            print(f"   batch error: {exc}")
        results = results or {}
        for idx, record in enumerate(chunk, 1):
            res = results.get(idx)
            if res is None:
                missing.append(record)
            else:
                _apply(record, res, decision_col, reason_col, reviewer)

    # Anything the model omitted is retried individually (also concurrently).
    repairs = llm_backend.map_ordered(
        lambda r: screen_one(r.get("Title", ""), r.get("Abstract", ""), r.get("Year", ""),
                             r.get("Authors", ""), r.get("Journal", ""), eligibility),
        missing, workers, label="individual repairs",
    )
    for record, (res, exc) in zip(missing, repairs):
        if exc is None:
            _apply(record, res, decision_col, reason_col, reviewer)
        else:
            record[decision_col] = "maybe"
            record[reason_col] = f"AI error: {exc}"
    print(f"   {len(pending)}/{len(pending)} screened (individual repairs: {len(missing)})")

    undecided = [r for r in pending if not r.get(decision_col, "").strip()]
    if undecided:
        raise RuntimeError(
            f"{len(undecided)} records left undecided — refusing to write a partial "
            "decisions file (a missing decision corrupts the PRISMA flow)"
        )


def _column_fill_counts(path: Path, fieldnames: List[str]) -> Dict[str, int]:
    """How many non-empty cells each column currently has on disk."""
    if not path.exists():
        return {}
    counts: Dict[str, int] = {c: 0 for c in fieldnames}
    try:
        with open(path, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                for col in counts:
                    if (row.get(col) or "").strip():
                        counts[col] += 1
    except Exception:  # noqa: BLE001 - an unreadable prior file just means no guard data
        return {}
    return counts


def _assert_no_column_regression(
    records: List[dict],
    fieldnames: List[str],
    prior_counts: Dict[str, int],
    owned: set,
) -> None:
    """Refuse to write if this pass would blank out a column it does not own.

    Guards the dual-review invariant: a reviewer-2 run must never reduce the
    number of populated Reviewer1_* cells (or Final_*, or any other column).
    Shrinking a column you do not own means data loss, not an update.
    """
    if not prior_counts:
        return
    regressions = []
    for col in fieldnames:
        if col in owned:
            continue
        before = prior_counts.get(col, 0)
        after = sum(1 for r in records if (r.get(col) or "").strip())
        if after < before:
            regressions.append(f"{col}: {before} -> {after} ({before - after} lost)")
    if regressions:
        raise RuntimeError(
            "refusing to write: this pass would reduce populated cells in "
            "column(s) it does not own -- that is data loss, not an update:\n  "
            + "\n  ".join(regressions)
        )


def _report_needs_review(records: List[dict], reason_col: str) -> None:
    n = sum((r.get(reason_col) or "").startswith(NEEDS_REVIEW) for r in records)
    if n:
        print(f"{n} record(s) are 'maybe' because the AI gave no usable decision or there was no abstract: "
              f"a person must screen them (reason starts with '{NEEDS_REVIEW}').")


def _write_and_summarise(
    records, fieldnames, output_csv, decision_col, args, round_dir, prior_counts=None
) -> None:
    owned = {
        f"Reviewer{args.reviewer}_Decision",
        f"Reviewer{args.reviewer}_Reason",
        "Notes",
    }
    _assert_no_column_regression(records, fieldnames, prior_counts or {}, owned)

    with open(output_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)

    decisions = [r.get(decision_col, "").lower() for r in records]
    total = len(records) or 1
    print(f"\n{'=' * 60}")
    print(f"SCREENING SUMMARY (Reviewer {args.reviewer} = AI)")
    print(f"{'=' * 60}")
    print(f"Total:    {len(records)}")
    for label in ("include", "exclude", "maybe"):
        n = decisions.count(label)
        print(f"  {label}: {n} ({n / total * 100:.1f}%)")
    print(f"{'=' * 60}")
    _report_needs_review(records, f"Reviewer{args.reviewer}_Reason")
    print(f"\nOutput: {output_csv}")
    ai_errors = sum((r.get(f"Reviewer{args.reviewer}_Reason") or "").startswith("AI error") for r in records)
    llm_backend.record_use(
        Path(round_dir).parent.parent,
        f"title/abstract screening, reviewer {args.reviewer}",
        sum(not ai_restricted(r) for r in records) - ai_errors,
        str(output_csv),
        n_failed=ai_errors,
    )


def run_abstract_screening(args, project_path: Path) -> None:
    """Run title/abstract screening (original Stage 03 behavior)."""
    round_dir = project_path / "03_screening" / args.round
    # A project with several search rounds screens each round against that round's own records
    # (the stage checks compare <round>/decisions.csv with 02_search/<round>/dedupe.bib), so a
    # database inside the round directory takes precedence over the project-wide one.
    screening_db = round_dir / "screening-database.csv"
    if not screening_db.exists():
        screening_db = project_path / "03_screening" / "screening-database.csv"

    shard_i = getattr(args, "shard_index", None)
    shard_n = getattr(args, "shard_total", None)
    sharded = shard_i is not None

    if sharded:
        # Shard output is per-shard AND per-reviewer, so concurrent shards and
        # the two reviewers never write the same file. decisions.csv is produced
        # later by merge_screening_shards.py.
        output_csv = (
            round_dir
            / "shards"
            / f"decisions.r{args.reviewer}.shard-{shard_i:03d}-of-{shard_n:03d}.csv"
        )
    else:
        output_csv = round_dir / "decisions.csv"

    if not screening_db.exists():
        print(f"ERROR: {screening_db} not found. Run search stage first.")
        sys.exit(1)

    eligibility = load_eligibility_criteria(project_path)
    if not eligibility:
        print("WARNING: No eligibility.md found. AI will use basic heuristics.")

    output_csv.parent.mkdir(parents=True, exist_ok=True)

    with open(screening_db, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames)
        records = list(reader)

    # MERGE, DO NOT REPLACE.
    # The screening database's reviewer columns are empty by construction. If a
    # reviewer pass always started from it, running --reviewer 2 after
    # --reviewer 1 would write a decisions.csv in which Reviewer1_* is blank,
    # silently destroying half of an independent dual review -- exactly what the
    # kappa is meant to measure. So when the output already exists, seed from it
    # and overlay only the column this pass owns.
    key_col = "RecordID" if "RecordID" in fieldnames else None
    prior_counts = _column_fill_counts(output_csv, fieldnames)
    if output_csv.exists() and key_col:
        with open(output_csv, "r", encoding="utf-8") as f:
            existing = {r.get(key_col, ""): r for r in csv.DictReader(f)}
        merged = 0
        for i, rec in enumerate(records):
            prev = existing.get(rec.get(key_col, ""))
            if prev:
                records[i] = {**rec, **{k: v for k, v in prev.items() if v}}
                if "AIUse" in rec:  # the database, not an earlier run, says what the licence allows
                    records[i]["AIUse"] = rec["AIUse"]
                merged += 1
        if merged:
            print(
                f"Merging into existing {output_csv.name}: {merged} prior rows carried forward"
            )

    if sharded:
        total_in = len(records)
        # Round-robin (stride) assignment: shard i takes positions i-1, i-1+n, ...
        # Every record lands in exactly one shard, so the shards partition the
        # corpus exactly and merging cannot lose or duplicate a record.
        records = records[shard_i - 1 :: shard_n]
        print(
            f"Shard {shard_i}/{shard_n}: {len(records)} of {total_in} records"
            f" (stride assignment)"
        )

    print(f"Loaded {len(records)} records from {screening_db.name}")
    print(f"Filling Reviewer{args.reviewer} columns (AI screening)")
    if held := sum(ai_restricted(r) for r in records):
        print(f"{held} AI-restricted records are NOT sent to the LLM: fill their reviewer columns by hand")

    decision_col = f"Reviewer{args.reviewer}_Decision"
    reason_col = f"Reviewer{args.reviewer}_Reason"

    batch_size = getattr(args, "batch", 1) or 1
    if batch_size > 1:
        _run_batched(
            records, batch_size, eligibility, decision_col, reason_col, args.reviewer,
            getattr(args, "workers", None),
        )
        _write_and_summarise(
            records, fieldnames, output_csv, decision_col, args, round_dir, prior_counts
        )
        return

    pending = [r for r in records if not r.get(decision_col, "").strip() and not ai_restricted(r)]
    skipped = sum(bool(r.get(decision_col, "").strip()) for r in records)
    screened = 0
    # One independent LLM call per record, run concurrently; results are applied
    # in input order, so the output file is identical to a serial run's.
    outcomes = llm_backend.map_ordered(
        lambda r: screen_one(r.get("Title", ""), r.get("Abstract", ""), r.get("Year", ""),
                             r.get("Authors", ""), r.get("Journal", ""), eligibility),
        pending, getattr(args, "workers", None), label="records",
    )
    for i, (record, (result, err)) in enumerate(zip(pending, outcomes), 1):
        print(f"\n[{i}/{len(pending)}] PMID {record.get('PMID', '')}")
        print(f"   {record.get('Title', '')[:80]}...")

        try:
            if err is not None:
                raise err
            record[decision_col] = result["decision"]
            record[reason_col] = (
                f"{result['exclusion_code']}: {result['reason']}"
                if result["exclusion_code"] != "NONE"
                else result["reason"]
            )
            record["Notes"] = (
                record.get("Notes", "")
                + f" | AI-R{args.reviewer} confidence={result['confidence']}"
            ).strip(" |")
            screened += 1

            print(f"   -> {result['decision']} ({result['confidence']})")
            if result["exclusion_code"] != "NONE":
                print(f"      {result['exclusion_code']}: {result['reason']}")

        except Exception as e:
            print(f"   ERROR: {e}")
            record[decision_col] = "maybe"
            record[reason_col] = f"AI error: {e}"
            screened += 1

    _assert_no_column_regression(
        records,
        fieldnames,
        prior_counts,
        {decision_col, reason_col, "Notes"},
    )
    with open(output_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)

    decisions = [r.get(decision_col, "").lower() for r in records]
    inc = decisions.count("include")
    exc = decisions.count("exclude")
    may = decisions.count("maybe")
    total = len(records)

    print(f"\n{'=' * 60}")
    print(f"SCREENING SUMMARY (Reviewer {args.reviewer} = AI)")
    print(f"{'=' * 60}")
    print(f"Total:    {total}")
    print(f"Screened: {screened}  (skipped {skipped} already decided)")
    print(f"  include: {inc} ({inc / total * 100:.1f}%)")
    print(f"  exclude: {exc} ({exc / total * 100:.1f}%)")
    print(f"  maybe:   {may} ({may / total * 100:.1f}%)")
    print(f"{'=' * 60}")
    _report_needs_review(records, reason_col)
    print(f"\nOutput: {output_csv}")
    ai_errors = sum((r.get(reason_col) or "").startswith("AI error") for r in records)
    llm_backend.record_use(
        project_path, f"title/abstract screening, reviewer {args.reviewer}", max(screened - ai_errors, 0),
        str(output_csv), n_failed=ai_errors,
    )

    if args.reviewer == 1:
        print(
            f"\nNext: run with --reviewer 2 for dual review, or have a human fill Reviewer2 columns."
        )
        print(f"Then: uv run ma-screening-quality/scripts/dual_review_agreement.py \\")
        print(
            f"        --file {output_csv} --col-a Reviewer1_Decision --col-b Reviewer2_Decision \\"
        )
        print(f"        --out {round_dir}/agreement.md")


ADJUDICATION_COLS = ("FT_Adjudicated_Decision", "FT_Adjudication_Reason", "FT_Adjudication_Code")


def supersede_stale_votes(record: dict, revision: str) -> Optional[dict]:
    """Drop votes that were made on another revision of the full text.

    A vote is bound to the SHA-256 of the file it was made on
    (FT_Reviewer<n>_Source_SHA256). When the file at the manifest path is replaced,
    the vote says nothing about the new report: it is cleared so the reviewer
    screens again, and any adjudication of those votes is set aside with them.
    Returns the row as it was (for the superseded log), or None if nothing was stale.
    A vote recorded before revisions were tracked is bound to the current file.
    A file that is not on disk (git-ignored PDFs in a fresh clone) was not replaced: its votes stay.
    """
    stale = []
    for n in (1, 2):
        vote = (record.get(f"FT_Reviewer{n}_Decision") or "").strip()
        reviewed = (record.get(f"FT_Reviewer{n}_Source_SHA256") or "").strip()
        if not vote:
            continue
        if not reviewed:
            record[f"FT_Reviewer{n}_Source_SHA256"] = revision
        elif reviewed != revision and revision != SOURCE_ABSENT:
            stale.append(n)
    if not stale:
        return None
    before = dict(record)
    for n in stale:
        for col in ("Decision", "Reason", "Source_SHA256"):
            record[f"FT_Reviewer{n}_{col}"] = ""
    for col in ADJUDICATION_COLS:
        record[col] = ""
    return before


def run_fulltext_screening(args, project_path: Path) -> None:
    """Run full-text eligibility screening (Stage 04b).

    Reads manifest.csv from Stage 04, re-applies eligibility criteria against
    the full text of each included study, and outputs fulltext_decisions.csv.
    This implements PRISMA 2020 item 16 (full-text exclusion with reasons).
    """
    manifest_csv = project_path / "04_fulltext" / "manifest.csv"

    shard_i = getattr(args, "shard_index", None)
    shard_n = getattr(args, "shard_total", None)
    ft_sharded = shard_i is not None
    if ft_sharded:
        output_csv = (
            project_path
            / "04_fulltext"
            / "shards"
            / f"fulltext_decisions.r{args.reviewer}.shard-{shard_i:03d}-of-{shard_n:03d}.csv"
        )
        output_csv.parent.mkdir(parents=True, exist_ok=True)
    else:
        output_csv = project_path / "04_fulltext" / "fulltext_decisions.csv"

    if not manifest_csv.exists():
        print(
            f"ERROR: {manifest_csv} not found. Complete Stage 04 (fulltext retrieval) first."
        )
        sys.exit(1)

    eligibility = load_eligibility_criteria(project_path)
    if not eligibility:
        print("WARNING: No eligibility.md found. AI will use basic heuristics.")

    # Abstracts for records with no retrievable full text: without these the
    # reviewer has nothing to judge and returns "unable to determine".
    abstracts: Dict[str, str] = {}
    restricted: set = set()
    from validate_pdfs import screening_rows  # the project-wide database and each round's

    for row in screening_rows(project_path):
        rid = row.get("RecordID", "")
        abstracts[rid] = (row.get("Abstract") or "").strip() or abstracts.get(rid, "")
        if ai_restricted(row):
            restricted.add(rid)

    # Read manifest
    with open(manifest_csv, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        manifest_records = list(reader)

    m_by_id = {m.get("record_id", ""): m for m in manifest_records}
    print(f"Loaded {len(manifest_records)} studies from {manifest_csv.name}")
    print(f"Filling FT_Reviewer{args.reviewer} columns (AI full-text screening)")

    # Build or load existing fulltext_decisions.csv
    ft_fieldnames = [
        "record_id",
        "title",
        "doi",
        "pmid",
        "FT_Reviewer1_Decision",
        "FT_Reviewer1_Reason",
        "FT_Reviewer2_Decision",
        "FT_Reviewer2_Reason",
        "FT_Adjudicated_Decision",
        "FT_Adjudication_Reason",
        "FT_Adjudication_Code",
        "FT_Final_Decision",
        "FT_Exclusion_Code",
        "FT_Reviewer1_Source_SHA256",
        "FT_Reviewer2_Source_SHA256",
    ]

    # Load existing decisions if re-running
    existing: dict[str, dict] = {}
    if output_csv.exists():
        with open(output_csv, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                rid = row.get("record_id", "").strip()
                if rid:
                    existing[rid] = row

    # Build records list from manifest.
    # Records whose full text could not be retrieved are NOT screened: you cannot
    # assess the eligibility of a paper you cannot read. PRISMA 2020 counts these
    # in the "reports not retrieved" box, which is distinct from "excluded with
    # reasons". Marking them not_retrieved here keeps that distinction intact and
    # avoids spending a web search per record on paper we know is unavailable.
    NOT_RETRIEVABLE = {"unavailable", "registry_only", "pdf_invalid"}
    skipped_unretrieved = 0
    records = []
    unretrieved = []
    for m in manifest_records:
        rid = m.get("record_id", "").strip()
        if not rid:
            continue
        status = (m.get("retrieval_status") or "").strip()
        # A row that names a saved source is a retrieved report whatever its status says: a study
        # known only from its registry record (status registry_only) has that record as its report.
        source = manifest_source_path(project_path, m.get("file_path") or "")
        if status in NOT_RETRIEVABLE and not (source and source.is_file()):
            row = existing.get(rid) or {k: "" for k in ft_fieldnames}
            row.update(
                {
                    "record_id": rid,
                    "title": m.get("title", ""),
                    "doi": m.get("doi", ""),
                    "pmid": m.get("pmid", ""),
                    "FT_Final_Decision": "not_retrieved",
                    "FT_Exclusion_Code": "NOT_RETRIEVED",
                }
            )
            if not row.get("FT_Reviewer1_Reason"):
                row["FT_Reviewer1_Reason"] = f"full text not retrieved ({status})"
            unretrieved.append(row)
            skipped_unretrieved += 1
            continue
        if rid in existing:
            records.append(existing[rid])
        else:
            records.append(
                {
                    "record_id": rid,
                    "title": m.get("title", ""),
                    "doi": m.get("doi", ""),
                    "pmid": m.get("pmid", ""),
                    "FT_Reviewer1_Decision": "",
                    "FT_Reviewer1_Reason": "",
                    "FT_Reviewer2_Decision": "",
                    "FT_Reviewer2_Reason": "",
                    "FT_Final_Decision": "",
                    "FT_Exclusion_Code": "",
                }
            )

    if skipped_unretrieved:
        print(
            f"{skipped_unretrieved} records marked not_retrieved (no full text to assess); "
            f"{len(records)} assessable records will be screened"
        )

    if ft_sharded:
        total_in = len(records)
        # Same stride partition as the abstract stage: shard i takes positions
        # i-1, i-1+n, ... so the shards partition the corpus exactly.
        records = records[shard_i - 1 :: shard_n]
        print(f"Shard {shard_i}/{shard_n}: {len(records)} of {total_in} records")

    decision_col = f"FT_Reviewer{args.reviewer}_Decision"
    reason_col = f"FT_Reviewer{args.reviewer}_Reason"
    revision_col = f"FT_Reviewer{args.reviewer}_Source_SHA256"

    # Bind every vote to the full text it was made on. Votes on a replaced file are
    # cleared here (and so screened again below); the rows as they were are appended
    # to a superseded log, never overwritten.
    pdf_paths = {
        rid: manifest_source_path(project_path, (m.get("file_path") or ""))
        for rid, m in m_by_id.items()
    }
    revisions = {r["record_id"]: source_revision(pdf_paths.get(r["record_id"])) for r in records}
    superseded = []
    for record in records:
        before = supersede_stale_votes(record, revisions[record["record_id"]])
        if before is None:
            continue
        superseded.append({
            **before,
            "superseded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "superseded_reason": "full text at the manifest path changed after the vote",
            "current_source_sha256": revisions[record["record_id"]],
        })
        print(f"   {record['record_id']}: full text changed since it was screened; earlier votes set aside")
        if any((before.get(col) or "").strip() for col in ADJUDICATION_COLS):
            print(
                f"   {record['record_id']}: its adjudication ({before.get('FT_Adjudicated_Decision')}) was made "
                "on the earlier full text and is set aside too; adjudicate again if the reviewers disagree"
            )
    if superseded:
        log_csv = output_csv.with_name(output_csv.stem + "_superseded.csv")
        log_fields = ft_fieldnames + ["superseded_at", "superseded_reason", "current_source_sha256"]
        new_log = not log_csv.exists()
        with open(log_csv, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=log_fields, extrasaction="ignore")
            if new_log:
                writer.writeheader()
            writer.writerows(superseded)
        print(f"{len(superseded)} records had votes on an earlier full text; kept in {log_csv.name}")

    screened = 0
    skipped = 0
    jobs = []  # (index, record, kwargs) for every record this reviewer still has to decide
    for i, record in enumerate(records, 1):
        # Skip if this reviewer already decided
        if (record.get(decision_col) or "").strip().lower() in ("include", "exclude", "unclear") and not (record.get(reason_col) or "").startswith("AI error"):
            skipped += 1
            continue

        rid = record["record_id"]
        if rid in restricted:
            print(f"   {rid}: AI-restricted, fill {decision_col} by hand")
            continue
        title = record.get("title", "")
        doi = record.get("doi", "")
        pmid = record.get("pmid", "")

        # Find matching manifest record for file_path
        manifest_record = next(
            (m for m in manifest_records if m.get("record_id") == rid), {}
        )
        # manifest file_path may be relative to the project root or to 04_fulltext/
        pdf_path = manifest_source_path(project_path, manifest_record.get("file_path", ""))

        jobs.append((i, record, dict(
            title=title, rid=rid, doi=doi, pmid=pmid, pdf_path=pdf_path,
            abstract=abstracts.get(rid, ""),
            retrieval_status=(m_by_id.get(rid, {}) or {}).get("retrieval_status", ""),
        )))

    # Each full text is an independent LLM call: run them concurrently and apply
    # the results in input order (identical output to a serial run).
    outcomes = llm_backend.map_ordered(
        lambda j: screen_fulltext_one(
            j[2]["title"], j[2]["rid"], j[2]["doi"], j[2]["pmid"], eligibility, j[2]["pdf_path"],
            abstract=j[2]["abstract"], retrieval_status=j[2]["retrieval_status"],
        ),
        jobs, getattr(args, "workers", None), label="full texts",
    )
    for (i, record, kw), (result, err) in zip(jobs, outcomes):
        print(f"\n[{i}/{len(records)}] {kw['rid']}")
        print(f"   {kw['title'][:80]}...")

        try:
            if err is not None:
                raise err
            record[decision_col] = result["decision"]
            record[revision_col] = revisions[kw["rid"]]
            record[reason_col] = (
                f"{result['exclusion_code']}: {result['reason']}"
                if result["exclusion_code"] != "NONE"
                else result["reason"]
            )
            screened += 1

            print(f"   -> {result['decision']} ({result['confidence']})")
            if result["exclusion_code"] != "NONE":
                print(f"      {result['exclusion_code']}: {result['reason']}")

        except Exception as e:
            print(f"   ERROR: {e}")
            record[decision_col] = "error"
            record[revision_col] = ""
            record[reason_col] = f"AI error (retry required): {e}"
            screened += 1

    for record in records:
        resolve_fulltext_decision(record)

    # Keep only the current manifest's records. Removed reports cannot retain
    # a stale inclusion when a revised manifest is screened.
    out_rows = records
    if not ft_sharded:
        out_rows = records + unretrieved
    with open(output_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=ft_fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(out_rows)
    ai_errors = sum((r.get(reason_col) or "").startswith("AI error") for r in records)
    llm_backend.record_use(
        project_path, f"full-text eligibility, reviewer {args.reviewer}",
        sum(r["record_id"] not in restricted for r in records) - ai_errors, str(output_csv), n_failed=ai_errors,
    )

    # Summary
    decisions = [r.get(decision_col, "").lower() for r in records]
    inc = decisions.count("include")
    exc = decisions.count("exclude")
    total = len(records)

    print(f"\n{'=' * 60}")
    print(f"FULL-TEXT SCREENING SUMMARY (Reviewer {args.reviewer} = AI)")
    print(f"{'=' * 60}")
    print(f"Total:    {total}")
    print(f"Screened: {screened}  (skipped {skipped} already decided)")
    print(f"  include: {inc} ({inc / total * 100:.1f}%)" if total else "  include: 0")
    print(f"  exclude: {exc} ({exc / total * 100:.1f}%)" if total else "  exclude: 0")
    print(f"{'=' * 60}")
    print(f"\nOutput: {output_csv}")

    # Check if both reviewers are done
    final_decisions = [r.get("FT_Final_Decision", "").strip() for r in records]
    resolved = sum(1 for d in final_decisions if d in ("include", "exclude"))

    if resolved == total and total > 0:
        ft_included = sum(1 for d in final_decisions if d.lower() == "include")
        ft_excluded = sum(1 for d in final_decisions if d.lower() == "exclude")
        print(f"\nFinal decisions resolved: {resolved}/{total}")
        print(f"  -> {ft_included} INCLUDE (proceed to Stage 05 extraction)")
        print(f"  -> {ft_excluded} EXCLUDE (with reasons for PRISMA flow diagram)")
        agreement_out = project_path / "04_fulltext" / "ft_agreement.md"
        print(f"\nNext: compute full-text inter-rater agreement:")
        print(f"  uv run ma-screening-quality/scripts/dual_review_agreement.py \\")
        print(f"    --file {output_csv} \\")
        print(f"    --col-a FT_Reviewer1_Decision --col-b FT_Reviewer2_Decision \\")
        print(f"    --out {agreement_out}")
    elif args.reviewer == 2:
        print(f"Pending: {total - resolved} reports require a retry or documented adjudication.")
    elif args.reviewer == 1:
        print(f"\nNext: run with --reviewer 2 for dual review:")
        print(
            f"  uv run tooling/python/ai_screen.py --project {args.project} --stage fulltext --reviewer 2"
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="AI-powered screening for meta-analysis projects (abstract or full-text)"
    )
    parser.add_argument("--project", required=True, help="Project name under projects/")
    parser.add_argument(
        "--stage",
        choices=["abstract", "fulltext"],
        default="abstract",
        help="Screening stage: 'abstract' (default, Stage 03) or 'fulltext' (Stage 04b)",
    )
    parser.add_argument(
        "--reviewer",
        type=int,
        choices=[1, 2],
        default=1,
        help="Which reviewer column to fill (1 or 2, default: 1)",
    )
    parser.add_argument(
        "--round",
        default="round-01",
        help="Screening round directory name (default: round-01)",
    )
    parser.add_argument(
        "--shard",
        default=None,
        metavar="i/n",
        help=(
            "Screen only shard i of n (1-based), e.g. --shard 3/16. Records are "
            "assigned round-robin by position, so every shard sees a comparable "
            "mix. Each shard writes its own file under <round>/shards/ and never "
            "touches <round>/decisions.csv, so N shards can run concurrently. "
            "Each process already runs --workers calls in parallel; shard on "
            "top of that for very large corpora or several machines, then merge "
            "with merge_screening_shards.py."
        ),
    )
    parser.add_argument(
        "--batch",
        type=int,
        default=1,
        metavar="K",
        help=(
            "Screen K records per LLM call instead of one (default: 1). "
            "Each record still gets its own explicitly-keyed decision; batching "
            "only amortises CLI startup, which dominates single-record cost "
            "(~14s wall for a ~10s model turn). Any record the model omits is "
            "retried individually, and the run aborts rather than write a "
            "decisions file with a missing decision. Use with --shard on large "
            "corpora; K=10-15 is a reasonable range."
        ),
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        metavar="N",
        help=(
            "LLM calls run in parallel (default: MA_LLM_CONCURRENCY, else 6; 1 = "
            "serial). Results are applied in input order, so the output is the "
            "same as a serial run; transient errors are retried (MA_LLM_RETRIES)."
        ),
    )
    args = parser.parse_args()

    if args.batch < 1:
        parser.error(f"--batch must be >= 1 (got {args.batch})")

    if args.shard is not None:
        try:
            _i, _n = (int(x) for x in args.shard.split("/", 1))
        except ValueError:
            parser.error(f"--shard must look like i/n (got {args.shard!r})")
        if _n < 1 or not (1 <= _i <= _n):
            parser.error(
                f"--shard i/n requires 1 <= i <= n and n >= 1 (got {args.shard!r})"
            )
        args.shard_index, args.shard_total = _i, _n
    else:
        args.shard_index, args.shard_total = None, None

    _assert_llm_backend()

    project_path = META_PIPE_ROOT / "projects" / args.project

    if args.stage == "fulltext":
        run_fulltext_screening(args, project_path)
    else:
        run_abstract_screening(args, project_path)


if __name__ == "__main__":
    main()
