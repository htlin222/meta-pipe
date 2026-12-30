#!/usr/bin/env python3
"""Merge multiple BibTeX files and deduplicate records."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Dict, Tuple


def norm_doi(value: str) -> str:
    if not value:
        return ""
    value = value.strip().lower()
    value = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", value)
    return value.rstrip(". ")


def norm_pmid(value: str) -> str:
    """Digits only: 'PMID: 123', '123 ' and '123' are one record."""
    digits = re.sub(r"\D", "", value or "")
    return digits.lstrip("0")


def norm_title(value: str) -> str:
    if not value:
        return ""
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def score_entry(entry: Dict[str, str]) -> Tuple[int, int]:
    fields = [v for v in entry.values() if isinstance(v, str) and v.strip()]
    has_doi = 1 if entry.get("doi") else 0
    return (len(fields), has_doi)


def ai_restricted(entry: Dict[str, str]) -> bool:
    return entry.get("ai_use", "").strip().lower() == "restricted"


def rank(entry: Dict[str, str]) -> Tuple[bool, int, int]:
    """A copy from an unrestricted source beats a fuller copy that may not be sent to an LLM."""
    return (not ai_restricted(entry), *score_entry(entry))


def has_identifier(entry: Dict[str, str]) -> bool:
    return bool(norm_doi(entry.get("doi", "")) or norm_pmid(entry.get("pmid", "")))


def same_year(a: Dict[str, str], b: Dict[str, str]) -> bool:
    """Online-first and print years may differ by one; an unknown year never matches."""
    years = [e.get("year", "").strip() for e in (a, b)]
    return all(re.fullmatch(r"\d{4}", y) for y in years) and abs(int(years[0]) - int(years[1])) <= 1


def merge_copies(copies: list) -> Dict[str, str]:
    """Keep the best-ranked copy and give it the identifiers the other copies carry."""
    best = max(copies, key=rank)
    for other in copies:
        for field in ("doi", "pmid"):
            if not best.get(field, "").strip() and other.get(field, "").strip():
                best[field] = other[field]
    return best


def group_by_identifier(entries: list) -> list:
    """Group records that share a DOI or a PMID (either one is enough).

    One key per record (`doi or pmid`) misses a pair in which one database exported
    the DOI and the other exported both DOI and PMID under a different first key, and
    never joins a third copy that shares only the PMID. Union-find over both
    identifiers joins every such chain. Records with neither stay alone.
    """
    parent = list(range(len(entries)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seen: Dict[str, int] = {}
    for i, entry in enumerate(entries):
        keys = []
        doi, pmid = norm_doi(entry.get("doi", "")), norm_pmid(entry.get("pmid", ""))
        if doi:
            keys.append("doi:" + doi)
        if pmid:
            keys.append("pmid:" + pmid)
        if not keys:
            title = norm_title(entry.get("title", ""))
            keys.append("title:" + title if title else "id:" + str(entry.get("ID")))
        for key in keys:
            if key in seen:
                parent[find(i)] = find(seen[key])
            else:
                seen[key] = i
    groups: Dict[int, list] = {}
    for i, entry in enumerate(entries):
        groups.setdefault(find(i), []).append(entry)
    return list(groups.values())


def compatible(a: Dict[str, str], b: Dict[str, str]) -> bool:
    """Two records can be one paper only if no identifier they both carry differs."""
    for norm, field in ((norm_doi, "doi"), (norm_pmid, "pmid")):
        x, y = norm(a.get(field, "")), norm(b.get(field, ""))
        if x and y and x != y:
            return False
    return True


def match_by_title(records: list) -> Tuple[list, int, list]:
    """Join records that title and year say are one paper but no shared identifier links.

    Two cases. A record with no DOI and no PMID (EBSCOhost BibTeX), and a pair in which
    one database gave only the DOI and the other only the PMID. Both are joined to the
    single record with the same normalised title, a year within one, and no conflicting
    identifier. Titles under five words, or with several candidates, stay separate and
    are listed for a check by hand (Bramer et al. 2016, PMID: 27366130).
    """
    by_title: Dict[str, list] = {}
    for idx, entry in enumerate(records):
        by_title.setdefault(norm_title(entry.get("title", "")), []).append(idx)

    def candidates(idx: int) -> list:
        entry = records[idx]
        title = norm_title(entry.get("title", ""))
        if len(title.split()) < 5:
            return []
        return [c for c in by_title.get(title, [])
                if c != idx and same_year(entry, records[c]) and compatible(entry, records[c])]

    cands = {idx: candidates(idx) for idx in range(len(records))}
    gone: set = set()
    matched = 0
    ambiguous = [records[idx].get("ID", "") for idx, c in cands.items() if len(c) > 1]
    for idx, c in cands.items():
        # A pair is joined only when each is the other's single candidate: a record that
        # could be either of two papers is joined to neither.
        if len(c) != 1 or idx in gone or c[0] in gone or cands[c[0]] != [idx]:
            continue
        other = c[0]
        keep, drop = (idx, other) if rank(records[idx]) >= rank(records[other]) else (other, idx)
        records[keep] = merge_copies([records[keep], records[drop]])
        gone.add(drop)
        matched += 1
    return [r for i, r in enumerate(records) if i not in gone], matched, ambiguous


def drop_known(records: list, known: list) -> Tuple[list, list]:
    """Remove records an earlier search round already holds (they are screened there).

    Same rule as inside a round: a shared DOI or PMID, or the same title (five words or
    more), a year within one and no conflicting identifier. Without this a paper found by
    two rounds was screened twice, could get two different decisions, and was counted
    twice in the PRISMA flow.
    """
    ids = {k for e in known for k in (("doi:" + norm_doi(e.get("doi", ""))) if norm_doi(e.get("doi", "")) else "",
                                      ("pmid:" + norm_pmid(e.get("pmid", ""))) if norm_pmid(e.get("pmid", "")) else "") if k}
    titles: Dict[str, list] = {}
    for e in known:
        titles.setdefault(norm_title(e.get("title", "")), []).append(e)
    kept, dropped = [], []
    for r in records:
        doi, pmid, title = norm_doi(r.get("doi", "")), norm_pmid(r.get("pmid", "")), norm_title(r.get("title", ""))
        hit = ("doi:" + doi in ids if doi else False) or ("pmid:" + pmid in ids if pmid else False)
        if not hit and len(title.split()) >= 5:
            hit = any(same_year(r, k) and compatible(r, k) for k in titles.get(title, []))
        (dropped if hit else kept).append(r)
    return kept, dropped


def main() -> None:
    parser = argparse.ArgumentParser(description="Merge and deduplicate BibTeX files.")
    parser.add_argument("--known-bib", action="append", default=[],
                        help="dedupe.bib of an earlier search round (repeatable): records it holds are removed here")
    parser.add_argument("--in-bib", action="append", required=True, help="Input .bib (repeatable)")
    parser.add_argument("--out-bib", required=True, help="Output deduped .bib")
    parser.add_argument("--out-log", required=True, help="Output log file")
    parser.add_argument("--out-merged", default=None, help="Optional merged .bib output")
    args = parser.parse_args()

    from bibtexparser import loads
    from bibtexparser.bwriter import BibTexWriter

    all_entries = []
    counts = []
    for bib_path in args.in_bib:
        text = Path(bib_path).read_text(encoding="utf-8")
        db = loads(text)
        counts.append((bib_path, len(db.entries)))
        all_entries.extend(db.entries)

    merged_count = len(all_entries)

    groups = group_by_identifier(all_entries)
    records = [merge_copies(g) for g in groups]
    collisions = merged_count - len(records)

    records, title_matches, ambiguous = match_by_title(records)
    collisions += title_matches

    known = [e for path in args.known_bib for e in loads(Path(path).read_text(encoding="utf-8")).entries]
    records, in_earlier_rounds = drop_known(records, known)

    writer = BibTexWriter()
    writer.indent = "  "
    writer.order_entries_by = None

    out_db = loads("")
    out_db.entries = records
    Path(args.out_bib).write_text(writer.write(out_db), encoding="utf-8")

    if args.out_merged:
        merged_db = loads("")
        merged_db.entries = all_entries
        Path(args.out_merged).write_text(writer.write(merged_db), encoding="utf-8")

    log_lines = ["inputs:"]
    for path, count in counts:
        log_lines.append(f"- {path}: {count}")
    log_lines.extend(
        [
            f"merged_records: {merged_count}",
            f"deduped_records: {len(out_db.entries)}",
            f"collisions: {collisions}",
            f"title_only_matches: {title_matches}",
            f"already_in_earlier_rounds: {len(in_earlier_rounds)}",
            f"ai_restricted_records: {sum(ai_restricted(e) for e in records)}",
        ]
    )
    if in_earlier_rounds:
        log_lines.append("removed, held by an earlier round (" + ", ".join(args.known_bib) + "): "
                         + ", ".join(sorted(e.get("ID", "") for e in in_earlier_rounds)))
    if ambiguous:
        log_lines.append("ambiguous_title_matches (kept, check by hand): " + ", ".join(sorted(ambiguous)))
    Path(args.out_log).write_text("\n".join(log_lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
