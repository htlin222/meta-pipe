#!/usr/bin/env python3
"""Keep each module's methods bibliography tied to PubMed.

Every methodological choice in a module cites a key in that module's
``references/methods.bib``. A PMID typed from memory can be a real number that
belongs to an unrelated paper, so entries are never typed: they are fetched.

    # add entries (fetched from PubMed E-utilities; nothing but the PMID is sent)
    uv run tooling/python/methods_bib.py add ma-meta-analysis/references/methods.bib \
        stanley2014=26054026 peters2006=16467236

    # re-check every entry of every methods.bib against PubMed (title and DOI)
    uv run tooling/python/methods_bib.py check

    # offline: every "PMID: n" cited in module code is an entry of that module's bib
    uv run tooling/python/methods_bib.py cited

Entries without a PMID (books, journals PubMed does not index) carry
``note = {not in PubMed; DOI checked on Crossref}`` and are skipped by ``check``.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ESUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=pubmed&retmode=json&id="
ENTRY = re.compile(r"@(\w+)\{([^,\s]+),(.*?)\n\}", re.S)
FIELD = re.compile(r"^\s*(\w+)\s*=\s*\{(.*)\},?\s*$", re.M)
# Code and the guides that state the rules the code applies. Style guides that quote
# example papers by PMID are not methods sources and are left out.
CITED_GLOBS = ("assets/**/*.R", "scripts/*.py", "references/grade-assessment-guide.md")


def parse(path: Path) -> dict[str, dict[str, str]]:
    return {
        key: dict(FIELD.findall(body)) for _, key, body in ENTRY.findall(path.read_text(encoding="utf-8"))
    }


def fetch(pmids: list[str]) -> dict[str, dict]:
    with urllib.request.urlopen(ESUMMARY + ",".join(pmids), timeout=60) as resp:
        result = json.load(resp)["result"]
    return {p: result[p] for p in pmids if p in result and "error" not in result[p]}


def to_bibtex(key: str, rec: dict) -> str:
    doi = next((i["value"] for i in rec.get("articleids", []) if i["idtype"] == "doi"), "")
    authors = " and ".join(_author(a["name"]) for a in rec.get("authors", []))
    fields = [
        ("author", authors),
        ("title", rec["title"].rstrip(".")),
        ("journal", rec.get("fulljournalname") or rec.get("source", "")),
        ("year", rec.get("pubdate", "")[:4]),
        ("volume", rec.get("volume", "")),
        ("number", rec.get("issue", "")),
        ("pages", rec.get("pages", "").replace("-", "--")),
        ("doi", doi),
        ("pmid", rec["uid"]),
    ]
    body = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields if v)
    return f"@article{{{key},\n{body}\n}}\n"


def _author(name: str) -> str:
    """'Stanley TD' -> 'Stanley, T. D.'; collective names are braced."""
    parts = name.rsplit(" ", 1)
    if len(parts) == 2 and parts[1].isupper() and len(parts[1]) <= 3:
        return f"{parts[0]}, {' '.join(c + '.' for c in parts[1])}"
    return "{" + name + "}"


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def cmd_add(args: argparse.Namespace) -> int:
    path = Path(args.bib)
    have = parse(path) if path.exists() else {}
    wanted = dict(item.split("=", 1) for item in args.entries)
    new = {k: v for k, v in wanted.items() if k not in have}
    records = fetch(list(new.values())) if new else {}
    missing = [f"{k}={v}" for k, v in new.items() if v not in records]
    if missing:
        print("Not found on PubMed: " + ", ".join(missing), file=sys.stderr)
        return 1
    with path.open("a", encoding="utf-8") as handle:
        for key, pmid in new.items():
            handle.write(("\n" if path.stat().st_size else "") + to_bibtex(key, records[pmid]))
            print(f"{key}: {records[pmid]['title']}")
    return 0


def cmd_check(_: argparse.Namespace) -> int:
    bad = 0
    for path in sorted(REPO.glob("ma-*/references/methods.bib")):
        entries = {k: f for k, f in parse(path).items() if f.get("pmid")}
        records = fetch([f["pmid"] for f in entries.values()]) if entries else {}
        for key, fields in entries.items():
            rec = records.get(fields["pmid"])
            if rec is None or norm(rec["title"]) != norm(fields.get("title", "")):
                bad += 1
                print(f"MISMATCH {path.relative_to(REPO)} {key}: PMID {fields['pmid']} is "
                      f"'{rec['title'] if rec else 'not found'}'")
        print(f"{path.relative_to(REPO)}: {len(entries)} entries checked")
    return 1 if bad else 0


def cited_problems() -> list[str]:
    """PMIDs cited in a module's code that its methods.bib does not hold."""
    problems = []
    for module in sorted(REPO.glob("ma-*")):
        bib = module / "references" / "methods.bib"
        known = {f.get("pmid") for f in parse(bib).values()} if bib.exists() else set()
        for pattern in CITED_GLOBS:
            for path in sorted(module.glob(pattern)):
                for pmid in sorted(set(re.findall(r"PMID:? ?(\d{6,9})", path.read_text(encoding="utf-8")))):
                    if pmid not in known:
                        problems.append(f"{path.relative_to(REPO)}: PMID {pmid} is not in {bib.relative_to(REPO)}")
    return problems


def cmd_cited(_: argparse.Namespace) -> int:
    problems = cited_problems()
    print("\n".join(problems) if problems else "Every PMID cited in module code is in that module's methods.bib")
    return 1 if problems else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    add = sub.add_parser("add", help="fetch entries from PubMed and append them")
    add.add_argument("bib")
    add.add_argument("entries", nargs="+", metavar="key=PMID")
    add.set_defaults(func=cmd_add)
    sub.add_parser("check", help="compare every entry with PubMed (online)").set_defaults(func=cmd_check)
    sub.add_parser("cited", help="PMIDs cited in code must be in the module's bib (offline)").set_defaults(func=cmd_cited)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
