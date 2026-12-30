#!/usr/bin/env python3
"""Create a JSON search audit with query hashes and parameters."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import bibtexparser
import yaml


def parse_kv(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    data: dict[str, str] = {}
    for line in path.read_text().splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if key:
            data[key] = value
    return data


def read_query(path: Path, section: str) -> str:
    content = path.read_text().splitlines()
    start = None
    for i, line in enumerate(content):
        if line.strip().lower() == f"[{section}]":
            start = i + 1
            break
    if start is None:
        return ""
    query_lines = []
    for line in content[start:]:
        if line.strip().startswith("["):
            break
        if line.strip().startswith("#"):
            continue
        if line.strip():
            query_lines.append(line.strip())
    return " ".join(query_lines)


def hash_query(query: str, params: dict[str, str]) -> str:
    payload = json.dumps({"query": query, "params": params}, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


SOURCES = {
    "pubmed": ("log.md", "results.bib", "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"),
    "scopus": ("scopus.log", "scopus.bib", "https://api.elsevier.com/content/search/scopus"),
    "embase": ("embase.log", "embase.bib", "https://api.elsevier.com/content/embase/article"),
    "cochrane": ("cochrane.log", "cochrane.bib", "https://api.cochrane.org/reviews"),
    "ctgov": ("ctgov_log.txt", "ctgov.bib", "https://clinicaltrials.gov/api/v2/studies"),
    "zotero": ("zotero.log", "zotero.bib", "https://api.zotero.org"),
    "cinahl": ("cinahl.log", "cinahl.bib", "https://research.ebsco.com (manual export)"),
    "central": ("central.log", "central.bib", "https://www.cochranelibrary.com/central (manual export)"),
}
# Searched by a person in the browser and brought in with import_export.py.
MANUAL_SOURCES = ("cinahl", "central")


def evidence_for_source(round_dir: Path, db: str, query: str) -> dict:
    log_name, bib_name, endpoint = SOURCES[db]
    path = round_dir / bib_name
    params = parse_kv(round_dir / log_name)
    reported_query = params.get("query", "")
    if db == "ctgov" and not reported_query:
        try:
            reported_query = " ".join(str(value) for key, value in json.loads(params.get("params", "{}")).items()
                                      if key.startswith("query.") and value)
        except (ValueError, AttributeError):
            reported_query = ""
    if db == "zotero" and params.get("collection_key"):
        reported_query = "collection " + params["collection_key"]
    query = query or reported_query
    status, issue, digest = "not_run", "Missing search log or export", None
    if params and path.is_file():
        content = path.read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        entries = bibtexparser.loads(content.decode("utf-8")).entries
        identifiers = [
            next((str(entry.get(key)).strip().lower() for key in ("pmid", "eid", "doi", "ID") if entry.get(key)), "")
            for entry in entries
        ]
        retrieved = params.get("retrieved", params.get("fetched_entries", params.get("count", "")))
        expected = params.get("total_available", params.get("total_count", params.get("total_results", "")))
        if not query or not reported_query or not params.get("date"):
            status, issue = "unverified", "Missing executed query or search date"
        elif " ".join(query.split()) != " ".join(reported_query.split()):
            status, issue = "unverified", "Executed query differs from the recorded strategy"
        elif not retrieved.isdecimal() or len(entries) != int(retrieved):
            status, issue = "partial", "Retrieval log and parsed export disagree"
        elif len(set(identifiers)) != len(identifiers) or "" in identifiers:
            status, issue = "partial", "Repeated or blank record identifier within the source export"
        elif expected.isdecimal() and int(expected) != len(entries):
            status, issue = "partial", "Reported hit total and export disagree"
        elif params.get("complete", "").lower() != "true" and not expected.isdecimal():
            status, issue = "unverified", "End of pagination was not verified"
        elif params.get("complete", "").lower() == "false":
            status, issue = "partial", "Pagination was incomplete"
        else:
            status, issue = "complete", ""
            if params.get("unretrievable_ids"):
                issue = ("Source counted but never returned these IDs (logged, not exported): "
                         + params["unretrievable_ids"])
    return {
        "database": db,
        "endpoint": endpoint,
        "status": status,
        "issue": issue,
        "query": query,
        "query_hash": hash_query(query, params),
        "params": params,
        "log_path": log_name,
        "export": bib_name,
        "export_sha256": digest,
    }


def audit_issues(round_dir: Path, required: set[str] | None = None) -> list[str]:
    """Verify that the recorded sources still correspond to the archived exports."""
    try:
        audit = json.loads((round_dir / "search_audit.json").read_text())
        entries = audit["databases"]
        selected = audit["selected_sources"]
        if (not isinstance(selected, list) or not selected or not all(isinstance(db, str) for db in selected)
                or len(set(selected)) != len(selected) or set(selected) - SOURCES.keys()):
            raise ValueError("missing or unknown selected sources")
        by_source = {entry["database"]: entry for entry in entries}
        if len(by_source) != len(entries):
            raise ValueError("duplicate source entries")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        return [f"{round_dir.name}: invalid search audit ({exc})"]
    issues = [f"{round_dir.name}: required source {db} not selected" for db in sorted((required or set()) - set(selected))]
    counts = {}
    try:
        with (round_dir / "db_counts.csv").open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                source = row["database"].strip()
                if source in counts:
                    raise ValueError(f"duplicate count for {source}")
                counts[source] = row["retrieved"].strip()
    except (OSError, TypeError, ValueError, KeyError, AttributeError) as exc:
        issues.append(f"{round_dir.name}: invalid database counts ({exc})")
    total = 0
    for db in selected:
        recorded = by_source.get(db, {})
        try:
            current = evidence_for_source(round_dir, db, recorded.get("query", ""))
        except (OSError, UnicodeError, TypeError, ValueError) as exc:
            issues.append(f"{round_dir.name}: could not verify {db}: {exc}")
            continue
        if current != recorded or current["status"] != "complete":
            issues.append(f"{round_dir.name}: {db} search is incomplete or changed ({current['issue'] or 'audit mismatch'})")
            continue
        params = current["params"]
        retrieved = params.get("retrieved", params.get("fetched_entries", params.get("count", "")))
        total += int(retrieved)
        if counts.get(db) != retrieved:
            issues.append(f"{round_dir.name}: {db} count does not match the archived export")
    if counts.get("total") != str(total):
        issues.append(f"{round_dir.name}: total retrieval count does not reconcile")
    return issues


def executed_search_rounds(root: Path) -> tuple[list[Path], list[str]]:
    """Return the active rounds and validate any documented replacement runs."""
    run_filenames = {"search_audit.json", "dedupe.bib", "db_counts.csv"}
    run_filenames.update(name for log_name, bib_name, _ in SOURCES.values() for name in (log_name, bib_name))
    executed = {
        path.name: path for path in sorted((root / "02_search").glob("round-*"))
        if path.is_dir() and any((path / name).is_file() for name in run_filenames)
    }
    protocol_path = root / "01_protocol/pico.yaml"
    if not protocol_path.is_file():
        return list(executed.values()), []
    try:
        protocol = yaml.safe_load(protocol_path.read_text())
    except (OSError, yaml.YAMLError):
        return list(executed.values()), ["Unreadable protocol when resolving search rounds"]
    if not isinstance(protocol, dict):
        return list(executed.values()), []
    superseded = protocol.get("superseded_search_rounds", {})
    if not isinstance(superseded, dict):
        return list(executed.values()), ["superseded_search_rounds must be a round-to-replacement mapping"]
    issues = []
    for name, details in superseded.items():
        replacement = details.get("replacement") if isinstance(details, dict) else None
        reason = details.get("reason") if isinstance(details, dict) else None
        if name not in executed:
            issues.append(f"Unknown superseded search round: {name}")
        elif (not isinstance(replacement, str) or replacement not in executed or replacement in superseded
              or not isinstance(reason, str) or not reason.strip()):
            issues.append(f"{name}: superseding a search requires a distinct active replacement and a reason")
    return [path for name, path in executed.items() if name not in superseded], issues


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate and validate a search audit.")
    parser.add_argument("--root", default=".", help="Project root")
    parser.add_argument("--round", default="round-01", help="Search round")
    parser.add_argument("--queries", help="queries.txt path")
    parser.add_argument("--source", action="append", choices=SOURCES, help="Source executed in this round (repeatable)")
    parser.add_argument("--out", help="Output JSON path")
    args = parser.parse_args()

    round_dir = Path(args.root).resolve() / "02_search" / args.round
    queries_path = Path(args.queries) if args.queries else round_dir / "queries.txt"
    selected = args.source or [db for db, (log, _, _) in SOURCES.items() if (round_dir / log).is_file()]
    selected = list(dict.fromkeys(selected))
    audit = {"round": args.round, "selected_sources": selected, "databases": []}
    for db in SOURCES:
        query = read_query(queries_path, db) if queries_path.is_file() else ""
        entry = evidence_for_source(round_dir, db, query)
        if db not in selected:
            entry.update(status="not_run", issue="Source not selected for this round")
        audit["databases"].append(entry)

    out_path = Path(args.out) if args.out else round_dir / "search_audit.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(audit, indent=2) + "\n")
    failures = [entry["database"] for entry in audit["databases"]
                if entry["database"] in selected and entry["status"] != "complete"]
    if not selected or failures:
        raise SystemExit("Search audit incomplete: " + (", ".join(failures) or "no searches executed"))


if __name__ == "__main__":
    main()
