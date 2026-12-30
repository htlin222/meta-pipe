#!/usr/bin/env python3
"""Resolve dual-review conflicts into Final_Decision, then emit included.bib.

Resolution rules, in order:

1. **abstract_missing == TRUE  ->  unclear (advance to full text).**
   A record whose abstract could not be retrieved is screened on its title
   alone. That is a RETRIEVAL limitation, not an eligibility judgement, so it
   may never be excluded at title/abstract stage. This rule wins over both
   reviewers: even two concordant EXCLUDEs are overridden, because neither
   reviewer had the evidence to exclude on.

2. **Registry records (RecordTrack startswith 'registry')** are not
   bibliographic records and are not screened as studies. `registry_linked`
   annotates its publication; `registry_unlinked` is a separate Stage 04 track.

3. **Agreement** -> that decision.

4. **Disagreement** -> the more inclusive of the two, i.e. any INCLUDE or MAYBE
   beats EXCLUDE. Standard conservative practice at title/abstract stage: the
   cost of a false include is one full text read, the cost of a false exclude is
   a missed study that never resurfaces.

0. **A documented adjudication wins over every rule.** Add the columns
   `Adjudicated_Decision` and `Adjudication_Reason` to decisions.csv and fill both
   for a record a third reviewer decided (the same convention as the full-text
   stage's FT_Adjudicated_Decision). Without them this script recomputes
   Final_Decision from the two reviewers on every run, so a final decision typed
   into the file by hand was replaced without a word; it now reports how many
   final decisions on file it changed.

Usage:
    uv run tooling/python/resolve_screening_conflicts.py --project <name> [--round round-01]
"""

from __future__ import annotations

import argparse
import csv
import os
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List

RANK = {"include": 3, "maybe": 2, "unclear": 2, "exclude": 1, "": 0}


def _resolve_meta_pipe_root() -> Path:
    env_root = os.environ.get("MA_PIPE_ROOT")
    root = Path(env_root).resolve() if env_root else Path(__file__).resolve().parent.parent.parent
    assert (root / "projects").is_dir(), f"MA_PIPE_ROOT={root} has no projects/ directory"
    return root


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--project", required=True)
    ap.add_argument("--round", default="round-01")
    ap.add_argument("--in-bib", default=None,
                    help="corpus .bib for included.bib extraction (default: 02_search/<round>/dedupe.bib)")
    args = ap.parse_args()

    root = _resolve_meta_pipe_root()
    proj = root / "projects" / args.project
    round_dir = proj / "03_screening" / args.round
    dec_csv = round_dir / "decisions.csv"
    if not dec_csv.exists():
        sys.exit(f"ERROR: {dec_csv} not found -- run merge_screening_shards.py first")

    # The corpus is the dedupe.bib of the round being resolved, never another
    # round's. Check it before decisions.csv is rewritten, so a missing corpus
    # leaves the screening data untouched.
    in_bib = Path(args.in_bib) if args.in_bib else proj / "02_search" / args.round / "dedupe.bib"
    if not in_bib.is_file():
        sys.exit(
            f"ERROR: corpus bib not found: {in_bib} -- pass --in-bib if the corpus "
            f"of {args.round} lives elsewhere; decisions.csv was not changed"
        )

    with open(dec_csv, encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        fields = list(reader.fieldnames or [])
        rows = list(reader)

    # A label this script does not know is not a decision it can resolve. Before this
    # check, two reviewers who both wrote "included" agreed on a Final_Decision that
    # the advance list below does not hold (the record never reached full text), and
    # "yes" against "exclude" ranked below exclude and lost. Stop before anything is
    # written; registry-track rows are not screened and are not checked.
    unknown = [
        (r.get("RecordID", ""), col, (r.get(col) or "").strip())
        for r in rows
        if not (r.get("RecordTrack") or "").strip().startswith("registry")
        for col in ("Reviewer1_Decision", "Reviewer2_Decision")
        if (r.get(col) or "").strip().lower() not in RANK
    ]
    if unknown:
        shown = "; ".join(f"{rid} {col}={val!r}" for rid, col, val in unknown[:10])
        sys.exit(
            f"ERROR: {len(unknown)} decision(s) in {dec_csv} are not one of include, exclude, maybe, unclear "
            f"(or blank): {shown}{' ...' if len(unknown) > 10 else ''}. Correct them; decisions.csv was not changed."
        )

    # A documented adjudication: both cells or neither, and a decision this script knows.
    half = [r.get("RecordID", "") for r in rows
            if bool((r.get("Adjudicated_Decision") or "").strip()) != bool((r.get("Adjudication_Reason") or "").strip())
            or (r.get("Adjudicated_Decision") or "").strip().lower() not in RANK]
    if half:
        sys.exit(f"ERROR: {len(half)} row(s) in {dec_csv} have an Adjudicated_Decision that is not include, exclude, "
                 f"maybe or unclear, or lack one of Adjudicated_Decision / Adjudication_Reason: "
                 f"{', '.join(half[:10])}. decisions.csv was not changed.")

    n_in = len(rows)
    stats = Counter()
    on_file = {id(r): (r.get("Final_Decision") or "").strip().lower() for r in rows}
    for r in rows:
        adjudicated = (r.get("Adjudicated_Decision") or "").strip().lower()
        if adjudicated:
            r["Final_Decision"] = adjudicated
            r["Final_Reason"] = f"Adjudicated: {(r.get('Adjudication_Reason') or '').strip()}"
            stats[f"adjudicated:{adjudicated}"] += 1
            continue
        r1 = (r.get("Reviewer1_Decision") or "").strip().lower()
        r2 = (r.get("Reviewer2_Decision") or "").strip().lower()
        track = (r.get("RecordTrack") or "").strip()
        missing = (r.get("abstract_missing") or "").strip().upper() == "TRUE"

        if track.startswith("registry"):
            r["Final_Decision"] = "registry_track"
            r["Final_Reason"] = f"Not screened as a study; handled on the {track} track (D-028)"
            stats[f"registry:{track}"] += 1
            continue

        if missing:
            r["Final_Decision"] = "unclear"
            r["Final_Reason"] = (
                "abstract_missing=TRUE: screened on title alone; advanced to full text. "
                "A missing abstract is a retrieval artefact, never an exclusion (D-027)."
            )
            stats["rule:abstract_missing->unclear"] += 1
            if "exclude" in (r1, r2):
                stats["rule:override_of_exclude"] += 1
            continue

        if r1 and r1 == r2:
            r["Final_Decision"] = r1
            r["Final_Reason"] = f"Both reviewers agreed: {r1}"
            stats[f"agree:{r1}"] += 1
        elif not r1 or not r2:
            r["Final_Decision"] = "unclear"
            r["Final_Reason"] = "Missing a reviewer decision; advanced to full text"
            stats["incomplete->unclear"] += 1
        else:
            winner = r1 if RANK.get(r1, 0) >= RANK.get(r2, 0) else r2
            r["Final_Decision"] = winner
            r["Final_Reason"] = f"Conflict ({r1} vs {r2}) resolved to the more inclusive: {winner}"
            stats[f"conflict->{winner}"] += 1

    # ---- included.bib must hold every record that advances ----
    # A record that advances and has no entry in the corpus used to be left out of
    # included.bib under a one-line WARNING and exit 0: full-text retrieval then
    # never saw it, and nothing downstream counts it. Check before anything is
    # written.
    advance = {r["RecordID"] for r in rows if (r.get("Final_Decision") or "") in ("include", "unclear", "maybe")}
    out_bib = round_dir / "included.bib"

    import bibtexparser

    with open(in_bib, encoding="utf-8") as fh:
        entries = bibtexparser.load(fh).entries
    keep = [e for e in entries if e.get("ID", "") in advance]
    kept_ids = [e.get("ID", "") for e in keep]
    absent = sorted(advance - set(kept_ids))
    twice = sorted({i for i in kept_ids if kept_ids.count(i) > 1})
    if absent or twice:
        parts = []
        if absent:
            parts.append(f"{len(absent)} record(s) that advance to full text have no entry in {in_bib}: "
                         f"{', '.join(absent[:10])}{' ...' if len(absent) > 10 else ''}")
        if twice:
            parts.append(f"{len(twice)} advancing RecordID(s) appear more than once in {in_bib}: {', '.join(twice[:10])}")
        sys.exit(
            "ERROR: " + "; ".join(parts) + ". included.bib would not hold exactly the records that advance. "
            "Is this the corpus the decisions were made on (--in-bib, --round)? decisions.csv and included.bib "
            "were not changed."
        )

    with open(dec_csv, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    assert len(rows) == n_in, "row count changed during resolution"

    print(f"Resolved {len(rows)} records -> {dec_csv}")
    replaced = [r.get("RecordID", "") for r in rows
                if on_file[id(r)] and on_file[id(r)] != (r.get("Final_Decision") or "").strip().lower()]
    if replaced:
        print(f"NOTE: {len(replaced)} Final_Decision value(s) that were on file were replaced by the rules above "
              f"({', '.join(replaced[:10])}{' ...' if len(replaced) > 10 else ''}). To keep a third reviewer's "
              "decision, record it in Adjudicated_Decision and Adjudication_Reason and run this again.")
    for k, v in sorted(stats.items()):
        print(f"  {k:36s} {v}")
    final = Counter((r.get("Final_Decision") or "").lower() for r in rows)
    print("\nFinal_Decision distribution:")
    for k, v in final.most_common():
        print(f"  {k or '(blank)':20s} {v}")

    # ---- included.bib: everything advancing to full text (checked above) ----
    from bibtexparser.bwriter import BibTexWriter
    from bibtexparser import loads

    writer = BibTexWriter()
    writer.indent = "  "
    writer.order_entries_by = None
    db = loads("")
    db.entries = keep
    out_bib.write_text(writer.write(db), encoding="utf-8")

    print(f"\nincluded.bib: {len(keep)} records advancing to full text -> {out_bib}")


if __name__ == "__main__":
    main()
