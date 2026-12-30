#!/usr/bin/env python3
"""Fetch Embase Search API results and write raw JSON + best-effort BibTeX."""

from __future__ import annotations

import hashlib
import argparse
import datetime as dt
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import requests

from env_utils import load_dotenv

EMBASE_ENDPOINT = "https://api.elsevier.com/content/embase/article"


def sanitize_key(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "", text)
    return cleaned[:40] or "key"


def stable_suffix(index: int, *identity: object) -> str:
    """Last part of a record key: taken from the record itself, not from its place in the results.

    The key used to end in the record's position in the result list, so the same paper got
    another RecordID whenever the search was run again or a new record sorted in front of it,
    and screening decisions keyed on RecordID no longer matched their records.
    """
    for value in identity:
        text = str(value or "").strip().lower()
        if text:
            return hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]
    return str(index)


def bib_escape(text: str) -> str:
    if text is None:
        return ""
    text = text.replace("\n", " ").replace("\r", " ").strip()
    text = text.replace("{", "\\{").replace("}", "\\}")
    return text


def extract_year(value: str) -> str:
    if not value:
        return ""
    match = re.search(r"(19|20)\d{2}", value)
    return match.group(0) if match else ""


RESULT_KEYS = ("search-results", "embase-articles", "entries", "records")


def extract_entries(payload: Dict[str, Any]) -> Optional[List[Dict[str, Any]]]:
    """The page's records, or None when the payload holds none of the known result lists.

    None is not an empty page: an error object or a changed response format used to
    be read as "no more records", which ended the search as complete.
    """
    if not isinstance(payload, dict):
        return None
    for key in RESULT_KEYS:
        if key in payload:
            value = payload.get(key)
            if isinstance(value, dict) and ("entry" in value or reported_total(payload) is not None):
                entries = value.get("entry", [])
                return entries if isinstance(entries, list) else None
            if isinstance(value, list):
                return value
    return None


def reported_total(payload: Dict[str, Any]) -> Optional[int]:
    """The hit total the response states (Elsevier: search-results.opensearch:totalResults), or None."""
    if not isinstance(payload, dict):
        return None
    places = [payload] + [v for v in payload.values() if isinstance(v, dict)]
    for place in places:
        for key in ("opensearch:totalResults", "totalResults", "total_results", "totalCount"):
            value = str(place.get(key, "")).strip()
            if value.isdecimal():
                return int(value)
    return None


def build_bib_entry(entry: Dict[str, Any], note: str, index: int) -> Optional[str]:
    title = entry.get("dc:title", "") or entry.get("title", "")
    journal = entry.get("prism:publicationName", "") or entry.get("publicationName", "")
    doi = entry.get("prism:doi", "") or entry.get("doi", "")
    cover_date = entry.get("prism:coverDate", "") or entry.get("coverDate", "")
    year = extract_year(str(cover_date))

    creator = entry.get("dc:creator", "")
    if isinstance(creator, list):
        authors = " and ".join([str(a) for a in creator if a])
    else:
        authors = str(creator) if creator else ""

    first_author = authors.split(" and ")[0] if authors else "unknown"
    key = sanitize_key(f"{first_author}{year}") + stable_suffix(
        index, entry.get("eid"), entry.get("dc:identifier"), doi, title)

    fields = {
        "title": title,
        "author": authors,
        "journal": journal,
        "year": year,
        "doi": doi,
        "note": note,
    }

    bib_lines = [f"@article{{{key},"]
    for k, v in fields.items():
        if v:
            bib_lines.append(f"  {k} = {{{bib_escape(str(v))}}},")
    bib_lines.append("}\n")
    return "\n".join(bib_lines)


def fetch_page(
    api_key: str,
    inst_token: Optional[str],
    auth_token: Optional[str],
    query: str,
    start: int,
    count: int,
) -> Dict[str, Any]:
    headers = {
        "X-ELS-APIKey": api_key,
        "Accept": "application/json",
    }
    if inst_token:
        headers["X-ELS-Insttoken"] = inst_token
    if auth_token:
        headers["X-ELS-Authtoken"] = auth_token

    params = {
        "query": query,
        "start": start,
        "count": count,
    }

    resp = requests.get(EMBASE_ENDPOINT, headers=headers, params=params, timeout=60)
    resp.raise_for_status()
    return resp.json()


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Fetch Embase records and write JSON + BibTeX.")
    parser.add_argument("--query", required=True, help="Embase query string")
    parser.add_argument("--api-key", default=None, help="Embase API key (or EMBASE_API_KEY env)")
    parser.add_argument("--inst-token", default=None, help="Institution token (or EMBASE_INST_TOKEN env)")
    parser.add_argument("--auth-token", default=None, help="Auth token (or EMBASE_AUTH_TOKEN env)")
    parser.add_argument("--count", type=int, default=25, help="Records per page")
    parser.add_argument("--start", type=int, default=1, help="Start index (1-based)")
    parser.add_argument("--max-records", type=int, default=None, help="Max records to fetch")
    parser.add_argument("--note", default="round-01;source=embase", help="Note for BibTeX")
    parser.add_argument("--out-json", required=True, help="Output JSON path")
    parser.add_argument("--out-bib", required=True, help="Output BibTeX path")
    parser.add_argument("--out-log", required=True, help="Output log path")
    args = parser.parse_args()

    api_key = args.api_key or os.getenv("EMBASE_API_KEY")
    inst_token = args.inst_token or os.getenv("EMBASE_INST_TOKEN")
    auth_token = args.auth_token or os.getenv("EMBASE_AUTH_TOKEN")

    if not api_key:
        raise SystemExit("Missing EMBASE_API_KEY")

    start = args.start
    total_fetched = 0
    total_available: Optional[int] = None
    entries: List[Dict[str, Any]] = []
    ended = False
    error = ""

    while True:
        data = fetch_page(api_key, inst_token, auth_token, args.query, start, args.count)
        page_entries = extract_entries(data)
        if page_entries is None:
            keys = ", ".join(sorted(map(str, data))[:8]) if isinstance(data, dict) else type(data).__name__
            error = f"response at start={start} held no result list (got: {keys})"
            break
        if total_available is None:
            total_available = reported_total(data)
        if not page_entries:
            ended = True
            break
        if entries and page_entries == entries[-len(page_entries):]:
            error = f"the page at start={start} repeats the page before it (the start index was ignored?)"
            break
        entries.extend(page_entries)
        total_fetched += len(page_entries)

        if args.max_records and total_fetched >= args.max_records:
            break
        # With a stated total, a short page is not the end (a server may cap the page
        # size below --count): keep asking until the total is reached.
        if total_available is not None and total_fetched >= total_available:
            ended = True
            break
        if total_available is None and len(page_entries) < args.count:
            ended = True
            break
        start += len(page_entries) if total_available is not None else args.count

    out_json = Path(args.out_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(
        json.dumps(
            {
                "query": args.query,
                "retrieved": total_fetched,
                "timestamp": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "") + "Z",
                "entries": entries,
            },
            indent=2,
        )
    )

    bib_entries = []
    for idx, entry in enumerate(entries, start=1):
        bib_entry = build_bib_entry(entry, args.note, idx)
        if bib_entry:
            bib_entries.append(bib_entry)

    out_bib = Path(args.out_bib)
    out_bib.parent.mkdir(parents=True, exist_ok=True)
    out_bib.write_text("\n".join(bib_entries))

    complete = (not error and args.start == 1 and ended and len(bib_entries) == total_fetched
                and (total_available is None or len(bib_entries) == total_available))
    out_log = Path(args.out_log)
    out_log.parent.mkdir(parents=True, exist_ok=True)
    log_lines = [
        f"date: {dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "")}Z",
        f"query: {args.query}",
        f"total_available: {'' if total_available is None else total_available}",
        f"retrieved: {total_fetched}",
        f"start: {args.start}",
        f"count: {args.count}",
        f"max_records: {args.max_records or ''}",
        # Complete only when the search ran from the first record to its end without an
        # error and, where the response states a hit total, the export holds that many.
        f"complete: {complete}",
    ]
    if error:
        log_lines.append(f"error: {error}")
    out_log.write_text("\n".join(log_lines) + "\n")
    if error:
        raise SystemExit(f"Embase retrieval stopped after {total_fetched} records: {error}. "
                         "The partial export and the log (complete: False) were written.")
    if not complete:
        print(f"WARNING: Embase search is not complete: {len(bib_entries)} exported"
              + (f" of {total_available} reported" if total_available is not None else "") + ".")


if __name__ == "__main__":
    main()
