#!/usr/bin/env python3
"""Import a hand-exported database file (.bib or .ris) into a search round.

For databases a person searches in the browser (CINAHL on EBSCOhost, CENTRAL on
the Cochrane Library). Deterministic by design: no network, no LLM, no clock and
no guessing. The same files and arguments give byte-identical outputs, whatever
order the database listed the records in. Anything ambiguous is an error.

Writes <round>/<source>.bib and <round>/<source>.log in the format
search_audit.py verifies. The query is read from the [<source>] section of the
round's queries.txt.

Usage:
    uv run ma-search-bibliography/scripts/import_export.py \\
        --root projects/<name> --round round-01 --source cinahl \\
        --in-file export.bib --search-date 2026-12-15 --expected 40
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import re
from pathlib import Path

from search_audit import MANUAL_SOURCES, read_query

FIELDS = (
    "title",
    "author",
    "journal",
    "year",
    "volume",
    "number",
    "pages",
    "doi",
    "pmid",
    "issn",
    "url",
    "keywords",
    "abstract",
    "ai_use",
    "note",
)
# EBSCOhost's BibTeX export cuts every abstract at this many characters.
EBSCO_ABSTRACT_LIMIT = 999
RIS_LINE = re.compile(r"^([A-Z][A-Z0-9])  -(?: (.*))?$")
DOI = re.compile(r"10\.\d{4,9}/\S+", re.I)


def clean(value: str) -> str:
    """One line, no braces or trailing backslash: safe inside a BibTeX {field}."""
    return (
        re.sub(r"\s+", " ", value.replace("{", "").replace("}", ""))
        .strip()
        .rstrip("\\")
        .strip()
    )


def clean_pages(value: str) -> str:
    """EBSCO writes a missing page as 'null' or 'N.PAG'."""
    return "-".join(
        p for p in clean(value).split("-") if p and p.lower() not in ("null", "n.pag")
    )


def parse_bib(text: str, name: str) -> list[dict[str, str]]:
    from bibtexparser import loads
    from bibtexparser.bparser import BibTexParser

    entries = loads(
        text, BibTexParser(common_strings=True, ignore_nonstandard_types=False)
    ).entries
    declared = len(
        re.findall(r"^\s*@(?!comment\b|string\b|preamble\b)\w+\s*\{", text, re.M | re.I)
    )
    if len(entries) != declared:
        raise SystemExit(
            f"{name}: {declared} BibTeX records in the file but {len(entries)} could be parsed"
        )
    return [{**{k.lower(): v for k, v in e.items()}, "key": e["ID"]} for e in entries]


def parse_ris(text: str, name: str) -> list[dict[str, str]]:
    records: list[dict[str, list[str]]] = []
    current: dict[str, list[str]] | None = None
    last = ""
    for number, line in enumerate(text.splitlines(), 1):
        match = RIS_LINE.match(line.rstrip())
        if match:
            tag, value = match.group(1), match.group(2) or ""
            if tag == "TY":
                if current is not None:
                    raise SystemExit(
                        f"{name}:{number}: new record before the previous one ended (ER)"
                    )
                current = {}
            elif current is None:
                raise SystemExit(f"{name}:{number}: {tag} outside a record")
            elif tag == "ER":
                records.append(current)
                current = None
                continue
            current.setdefault(tag, []).append(value)
            last = tag
        elif line.strip():
            if current is None:
                raise SystemExit(f"{name}:{number}: text outside a record")
            current[last][-1] += " " + line.strip()
    if current is not None:
        raise SystemExit(f"{name}: last record has no ER line (truncated export?)")

    def first(record: dict[str, list[str]], *tags: str) -> str:
        return next((v for t in tags for v in record.get(t, []) if v.strip()), "")

    out = []
    for r in records:
        pmid = re.search(
            r"\bPUBMED:?\s*(\d+)", " ".join(r.get("AN", []) + r.get("C3", [])), re.I
        )
        out.append(
            {
                "key": first(r, "AN", "ID"),
                "title": first(r, "TI", "T1"),
                "author": " and ".join(
                    a for t in ("AU", "A1") for a in r.get(t, []) if a.strip()
                ),
                "journal": first(r, "JO", "JF", "T2", "JA"),
                "year": first(r, "PY", "Y1", "DA"),
                "volume": first(r, "VL"),
                "number": first(r, "IS"),
                "pages": "-".join(p for p in (first(r, "SP"), first(r, "EP")) if p),
                "doi": first(r, "DO"),
                "pmid": pmid.group(1) if pmid else "",
                "issn": first(r, "SN"),
                "url": first(r, "UR"),
                "keywords": "; ".join(r.get("KW", [])),
                "abstract": first(r, "AB", "N2"),
            }
        )
    return out


PARSERS = {".bib": parse_bib, ".bibtex": parse_bib, ".ris": parse_ris}


def normalise(
    raw: dict[str, str], source: str, round_name: str, ai_use: str
) -> tuple[dict[str, str], bool]:
    """Return (entry, abstract_was_truncated)."""
    entry = {f: clean(raw.get(f, "")) for f in FIELDS}
    entry = {f: "" if v.lower() == "null" else v for f, v in entry.items()}
    entry["pages"] = clean_pages(raw.get("pages", ""))
    year = re.search(r"\b(?:19|20)\d{2}", entry["year"])
    entry["year"] = year.group(0) if year else ""
    doi = DOI.search(entry["doi"])
    entry["doi"] = doi.group(0).lower() if doi else ""
    truncated = len(raw.get("abstract", "")) == EBSCO_ABSTRACT_LIMIT
    if truncated:  # leave it blank so enrich_abstracts.py fetches the whole one
        entry["abstract"] = ""
    entry["ai_use"] = ai_use
    entry["note"] = f"{round_name};source={source}"
    key = re.sub(r"[^A-Za-z0-9]+", "", raw.get("key", ""))
    if not key:
        identity = "|".join(
            entry[f].lower() for f in ("doi", "title", "year", "journal", "author")
        )
        key = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]
    entry["ID"] = f"{source}_{key}"
    return entry, truncated


def render(entries: list[dict[str, str]]) -> str:
    blocks = []
    for entry in sorted(entries, key=lambda e: e["ID"]):
        lines = [f"@article{{{entry['ID']},"]
        lines += [f"  {f} = {{{entry[f]}}}," for f in FIELDS if entry[f]]
        blocks.append("\n".join(lines) + "\n}\n")
    return "\n".join(blocks)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--root", required=True, help="Project root")
    parser.add_argument("--round", default="round-01", help="Search round")
    parser.add_argument("--source", required=True, choices=MANUAL_SOURCES)
    parser.add_argument(
        "--in-file",
        action="append",
        required=True,
        type=Path,
        help="Exported .bib or .ris file (repeat for an export split in parts)",
    )
    parser.add_argument(
        "--search-date", required=True, help="Day the search was run, YYYY-MM-DD"
    )
    parser.add_argument(
        "--expected", required=True, type=int, help="Hit count the database showed"
    )
    parser.add_argument(
        "--ai-use", default="restricted",
        choices=("allowed", "restricted"),
        help="May these records be sent to an LLM? Default: restricted (screened by people only)",
    )
    parser.add_argument(
        "--ai-permission",
        default="",
        help="Who allowed AI use and when (required with --ai-use allowed)",
    )
    args = parser.parse_args()

    try:
        dt.date.fromisoformat(args.search_date)
    except ValueError:
        parser.error("--search-date must be YYYY-MM-DD")
    permission = " ".join(args.ai_permission.split())
    if args.ai_use == "allowed" and not permission:
        parser.error(
            "--ai-use allowed needs --ai-permission (who allowed it, and when)"
        )

    round_dir = Path(args.root) / "02_search" / args.round
    queries = round_dir / "queries.txt"
    query = read_query(queries, args.source) if queries.is_file() else ""
    if not query:
        raise SystemExit(
            f"Put the exact query you ran under [{args.source}] in {queries} first"
        )

    raw: list[dict[str, str]] = []
    digests = []
    for path in args.in_file:
        parse = PARSERS.get(path.suffix.lower())
        if parse is None:
            raise SystemExit(
                f"{path.name}: unsupported format, export as {', '.join(PARSERS)}"
            )
        content = path.read_bytes()
        digests.append(hashlib.sha256(content).hexdigest())
        raw += parse(content.decode("utf-8-sig"), path.name)
    if len(raw) != args.expected:
        raise SystemExit(
            f"The database showed {args.expected} hits but the export holds {len(raw)} records"
        )

    entries, truncated = [], 0
    for record in raw:
        entry, cut = normalise(record, args.source, args.round, args.ai_use)
        if not entry["title"]:
            raise SystemExit(f"Record {entry['ID']} has no title")
        entries.append(entry)
        truncated += cut
    ids = [e["ID"] for e in entries]
    repeated = sorted({i for i in ids if ids.count(i) > 1})
    if repeated:
        raise SystemExit("Records exported more than once: " + ", ".join(repeated[:5]))

    bib = render(entries)
    if len(parse_bib(bib, "output")) != len(entries):
        raise SystemExit("Internal error: the written BibTeX does not read back")
    log = (
        "\n".join(
            [
                f"database: {args.source}",
                f"query: {query}",
                f"date: {args.search_date}",
                f"total_available: {args.expected}",
                f"retrieved: {len(entries)}",
                "complete: True",
                f"with_doi: {sum(bool(e['doi']) for e in entries)}",
                f"truncated_abstracts_dropped: {truncated}",
                f"ai_use: {args.ai_use}",
                f"ai_permission: {permission or 'none'}",
                f"input_sha256: {', '.join(sorted(digests))}",
            ]
        )
        + "\n"
    )

    outputs = {
        round_dir / f"{args.source}.bib": bib,
        round_dir / f"{args.source}.log": log,
    }
    for path, text in outputs.items():
        if path.exists() and path.read_text(encoding="utf-8") != text:
            raise SystemExit(
                f"{path} exists with different content; keep the round and import into a new one"
            )
    for path, text in outputs.items():
        path.write_text(text, encoding="utf-8")
    print(
        f"{args.source}: {len(entries)} records, {truncated} truncated abstracts dropped, AI use {args.ai_use}"
    )


if __name__ == "__main__":
    main()
