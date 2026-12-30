#!/usr/bin/env python3
"""Fetch Scopus Search API results and write raw JSON + best-effort BibTeX."""

from __future__ import annotations

import hashlib
import argparse
import datetime as dt
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import requests

from env_utils import load_dotenv

SCOPUS_ENDPOINT = "https://api.elsevier.com/content/search/scopus"

# eid / dc:identifier are the stable Scopus record identifiers: they are what tells a repeated
# record (a pagination shift) from a new one when a record has no DOI.
DEFAULT_FIELDS = "dc:title,dc:creator,prism:publicationName,prism:coverDate,dc:description,prism:doi,eid,dc:identifier"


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


def record_id(entry: Dict[str, Any]) -> str:
    """Stable Scopus identifier of a search entry: the EID, else dc:identifier (SCOPUS_ID:...)."""
    return str(entry.get("eid") or "").strip() or str(entry.get("dc:identifier") or "").strip()


def is_usable(entry: Any) -> bool:
    """False for a placeholder such as {"error": "Record unavailable"} or a record without a title."""
    if not isinstance(entry, dict) or entry.get("error"):
        return False
    return bool(str(entry.get("dc:title") or entry.get("title") or "").strip())


def build_bib_entry(entry: Dict[str, Any], note: str, index: int) -> Optional[str]:
    if not is_usable(entry):
        return None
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
        "eid": record_id(entry),
        "note": note,
    }

    bib_lines = [f"@article{{{key},"]
    for k, v in fields.items():
        if v:
            bib_lines.append(f"  {k} = {{{bib_escape(str(v))}}},")
    bib_lines.append("}\n")
    return "\n".join(bib_lines)


RETRYABLE_STATUS = {429, 500, 502, 503, 504}
SCOPUS_HOST = "api.elsevier.com"


def _proxy_reason(exc: Exception) -> str:
    """The proxy's own words (e.g. "Tunnel connection failed: 403 Forbidden"), without the URL."""
    found = re.search(r"Tunnel connection failed: [^'\")]+|\b407\b[^'\")]*", str(exc))
    return found.group(0).strip() if found else "ProxyError"


class FetchFailed(Exception):
    """A page could not be fetched after every retry."""


def fetch_page(
    api_key: str,
    inst_token: Optional[str],
    query: str,
    start: int,
    count: int,
    fields: str,
    timeout: float = 90.0,
    retries: int = 4,
    backoff: float = 5.0,
    session: Any = requests,
    sleep: Any = time.sleep,
) -> Dict[str, Any]:
    """One Scopus page, retrying timeouts, dropped connections, 429 and 5xx with backoff (#110)."""
    headers = {
        "X-ELS-APIKey": api_key,
        "Accept": "application/json",
    }
    if inst_token:
        headers["X-ELS-Insttoken"] = inst_token

    params = {
        "query": query,
        "start": start,
        "count": count,
        "field": fields,
    }

    last_error = ""
    for attempt in range(retries + 1):
        if attempt:
            wait = backoff * 2 ** (attempt - 1)
            print(f"Scopus page start={start}: {last_error}; retry {attempt}/{retries} in {wait:g}s")
            sleep(wait)
        try:
            resp = session.get(SCOPUS_ENDPOINT, headers=headers, params=params, timeout=timeout)
        except requests.exceptions.ProxyError as exc:
            # The proxy refused the tunnel before Elsevier saw the request, so the key was never
            # checked and a retry cannot help (#132).
            raise FetchFailed(
                f"the network proxy refused the connection to {SCOPUS_HOST} ({_proxy_reason(exc)}). This is the "
                f"outbound network policy of this environment, not the API key: allow {SCOPUS_HOST} in its "
                "network settings") from None
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            continue
        if resp.status_code in RETRYABLE_STATUS:
            last_error = f"HTTP {resp.status_code}"
            continue
        if resp.status_code in (401, 403):
            raise FetchFailed(
                f"Elsevier answered HTTP {resp.status_code}: " + (
                    "the API key is missing or not valid" if resp.status_code == 401 else
                    "the key is not entitled to Scopus Search from this network (an institutional "
                    "token, SCOPUS_INST_TOKEN, may be needed)"))
        resp.raise_for_status()
        return resp.json()
    raise FetchFailed(f"Scopus page start={start} failed after {retries + 1} attempts ({last_error})"
                      + ("; HTTP 429 is Elsevier's rate limit or weekly quota" if last_error == "HTTP 429" else ""))


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Fetch Scopus records and write JSON + BibTeX.")
    parser.add_argument("--query", required=True, help="Scopus query string")
    parser.add_argument("--api-key", default=None, help="Scopus API key (or SCOPUS_API_KEY env)")
    parser.add_argument("--inst-token", default=None, help="Institution token (or SCOPUS_INST_TOKEN env)")
    parser.add_argument("--count", type=int, default=25, help="Records per page (max 100)")
    parser.add_argument("--sleep", type=float, default=0.5, help="Seconds between requested pages")
    parser.add_argument("--start", type=int, default=0, help="Start index")
    parser.add_argument("--timeout", type=float, default=90.0, help="Read timeout per request, seconds")
    parser.add_argument("--retries", type=int, default=4, help="Retries per page on timeout, 429 or 5xx")
    parser.add_argument("--backoff", type=float, default=5.0, help="First retry wait, doubling each retry")
    parser.add_argument("--max-records", type=int, default=None, help="Max records to fetch")
    parser.add_argument("--fields", default=DEFAULT_FIELDS, help="Comma-separated field list")
    parser.add_argument("--note", default="round-01;source=scopus", help="Note for BibTeX")
    parser.add_argument("--out-json", required=True, help="Output JSON path")
    parser.add_argument("--out-bib", required=True, help="Output BibTeX path")
    parser.add_argument("--out-log", required=True, help="Output log path")
    parser.add_argument(
        "--strict-cap",
        action="store_true",
        help="Kept for existing commands: an incomplete search now always exits non-zero",
    )
    args = parser.parse_args()
    if not 0 <= args.sleep < float("inf"):
        parser.error("--sleep must be a finite, nonnegative number")
    if args.retries < 0 or not 0 < args.timeout < float("inf") or not 0 <= args.backoff < float("inf"):
        parser.error("--retries, --timeout and --backoff must be finite and nonnegative (timeout > 0)")

    api_key = args.api_key or os.getenv("SCOPUS_API_KEY")
    inst_token = args.inst_token or os.getenv("SCOPUS_INST_TOKEN")

    if not api_key:
        raise SystemExit("Missing SCOPUS_API_KEY")

    # The EID is always requested: without it a repeated record cannot be told from a new one.
    fields = args.fields if "eid" in [f.strip() for f in args.fields.split(",")] else args.fields + ",eid"
    start = args.start
    total_fetched = 0
    total_available = None
    entries: List[Dict[str, Any]] = []
    error = ""

    while True:
        try:
            data = fetch_page(api_key, inst_token, args.query, start, args.count, fields,
                              timeout=args.timeout, retries=args.retries, backoff=args.backoff)
        except FetchFailed as exc:
            # Keep what was fetched and say where to resume, instead of writing nothing.
            error = str(exc)
            print(f"ERROR: {error}")
            break
        search_results = data.get("search-results", {})
        if total_available is None:
            try:
                total_available = int(search_results["opensearch:totalResults"])
            except (KeyError, TypeError, ValueError):
                raise SystemExit("Scopus response did not contain a valid hit total") from None
            if total_available == 0:
                break
            if total_available:
                target = min(total_available, args.max_records or total_available)
                print(
                    f"Scopus reports {total_available} total results; "
                    f"fetching {target}."
                )
        page_entries = search_results.get("entry", [])
        if not page_entries:
            break
        entries.extend(page_entries)
        total_fetched += len(page_entries)

        if args.max_records and total_fetched >= args.max_records:
            break
        if len(page_entries) < args.count:
            break
        start += args.count
        time.sleep(args.sleep)

    if error and total_available is None:
        total_available = ""
    cap_hit = bool(
        args.max_records
        and total_available
        and total_available > args.max_records
    )
    if cap_hit:
        print(
            f"WARNING: --max-records={args.max_records} left "
            f"{total_available - args.max_records} records unfetched. "
            f"Re-run with a larger cap."
        )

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

    # Only usable, distinct records are exported. A placeholder, a record repeated across pages or a
    # record without a stable identifier means the hit total is not reconciled: the search is incomplete.
    bib_entries = []
    seen_ids = set()
    unusable = repeated = unidentified = 0
    for idx, entry in enumerate(entries, start=1):
        bib_entry = build_bib_entry(entry, args.note, idx)
        if not bib_entry:
            unusable += 1
            continue
        identifier = record_id(entry)
        if not identifier:
            unidentified += 1
        elif identifier in seen_ids:
            repeated += 1
            continue
        seen_ids.add(identifier)
        bib_entries.append(bib_entry)
    problems = [f"{n} {label}" for n, label in ((unusable, "unusable (placeholder or titleless)"),
                                                (repeated, "repeated"),
                                                (unidentified, "without a Scopus identifier")) if n]
    complete = (not error and args.start == 0 and not cap_hit and not problems
                and len(bib_entries) == total_available)

    out_bib = Path(args.out_bib)
    out_bib.parent.mkdir(parents=True, exist_ok=True)
    out_bib.write_text("\n".join(bib_entries))

    out_log = Path(args.out_log)
    out_log.parent.mkdir(parents=True, exist_ok=True)
    log_lines = [
        f"date: {dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "")}Z",
        f"query: {args.query}",
        f"total_available: {total_available}",
        f"retrieved: {total_fetched}",
        f"cap_hit: {cap_hit}",
        f"exported: {len(bib_entries)}",
        f"unusable_records: {unusable}",
        f"repeated_records: {repeated}",
        f"unidentified_records: {unidentified}",
        f"complete: {complete}",
        f"start: {args.start}",
        f"count: {args.count}",
        f"max_records: {args.max_records or ''}",
        f"fields: {fields}",
    ]
    if error:
        log_lines += [f"error: {error}", f"next_start: {start}"]
    out_log.write_text("\n".join(log_lines) + "\n")

    if problems:
        print(f"WARNING: Scopus returned {', '.join(problems)} record(s); the search is not complete.")
    if error:
        raise SystemExit(
            f"Scopus retrieval stopped after {total_fetched} records: {error}. Partial export and log "
            f"written; rerun later (or with a smaller --count / larger --timeout)."
        )
    if not complete:
        raise SystemExit(
            f"Incomplete Scopus retrieval: {len(bib_entries)} of {total_available} "
            f"records exported (start={args.start}, max_records={args.max_records})"
            + (f"; {', '.join(problems)} record(s)." if problems else ".")
        )


if __name__ == "__main__":
    main()
