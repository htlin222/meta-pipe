#!/usr/bin/env python3
"""PROSPERO public-registry client (read-only), fail-closed.

Python port of the public-discovery parts of erichuang777777/PROSPERO-MCP
(src/prospero-client.ts, search-automation.ts, retry.ts, public-cache.ts; ISC licence).
Only read-only discovery is ported: search, accession lookup, similar-records check,
paging, PICO query building, hit ranking and export. No login, no browser, no writes.

Fail-closed contract (the reason this module exists):
  * Every failure raises ProsperoError: timeout, network error, HTTP error, non-JSON,
    an unexpected response shape, or a 200 response whose `note.status` / `status` is
    not "ok". A failure is NEVER returned as an empty hit list, because callers would
    read it as "no competing registrations" (the most dangerous false negative).
  * Failures are never cached.

Findings from live testing (Dec 2026) that the code guards against:
  * `term` and `actual` must be identical; otherwise PROSPERO silently ignores the
    query and returns every recent record (~19k hits).
  * Anonymous `record/checksimilarrecords` answers HTTP 200 with
    {"status": "error", ...}; the TS original parsed that as zero similar reviews.

CLI (machine-readable JSON on stdout):
  uv run prospero_client.py health
  uv run prospero_client.py get CRD420251083802
  uv run prospero_client.py search "chemotherapy-induced thrombocytopenia" --year 2025,2026
  uv run prospero_client.py search "romiplostim" --status Ongoing --max 200 --format csv
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import html
import io
import json
import os
import re
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

import requests

DEFAULT_BASE_URL = "https://www.crd.york.ac.uk/PROSPERO/api/"
VIEW_URL = "https://www.crd.york.ac.uk/PROSPERO/view/{accession}"
RETRY_DELAYS_S = (0.35, 1.0, 2.0)
# Known live record, used as a positive control before trusting a zero-hit result.
POSITIVE_CONTROL_ACCESSION = "CRD420251083802"
# search_all() never returns more than this (20 pages of 50, the limit of the bulk search this
# client ports). A larger max_records is clamped to it, so a caller must compare the returned
# total with the number of hits and split a larger search (e.g. by first-published year).
MAX_RECORDS_PER_SEARCH = 1000
FIRST_REGISTRATION_YEAR = 2011  # PROSPERO opened in February 2011
FIELDS = {"ALL", "TI", "AN", "PA", "IV", "CM", "OP", "RQ"}
SORTS = {"title": "ti", "accession": "an", "year": "yr"}


class ProsperoError(RuntimeError):
    """A PROSPERO call failed. Callers must treat the result as UNKNOWN, never as zero."""

    def __init__(self, code: str, message: str, *, retryable: bool = False, details: dict | None = None):
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.retryable = retryable
        self.details = details or {}

    def to_dict(self) -> dict:
        return {"code": self.code, "message": str(self), "retryable": self.retryable, "details": self.details}


@dataclass
class ProsperoHit:
    accession_number: str
    title: str
    review_status: str | None = None
    record_type: str | None = None
    year_first_published: int | None = None
    record_id: str = ""
    url: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ProsperoSearchPage:
    query: str
    page: int
    page_size: int
    total_hits: int
    hits: list[ProsperoHit] = field(default_factory=list)
    aggregations: dict = field(default_factory=dict)
    cache: str = "miss"


@dataclass
class SimilarReview:
    accession_number: str
    title: str
    review_question: str
    first_published: str | None
    score: float | None
    record_id: str = ""


# --------------------------------------------------------------------------- helpers


def strip_html(raw: Any) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", str(raw or "")))).strip()


def _int_or_none(value: Any) -> int | None:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _float_or_none(value: Any) -> float | None:
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if number == number else None  # drop NaN


def tokenize(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", (text or "").lower())


def quote_term(term: str) -> str:
    escaped = term.replace('"', '\\"')
    return f'"{escaped}"' if re.search(r"\s|-", escaped) and not re.search(r"[()*?]", escaped) else escaped


def build_pico_query(
    *,
    condition: Iterable[str] = (),
    intervention: Iterable[str] = (),
    comparator: Iterable[str] = (),
    outcomes: Iterable[str] = (),
    additional: Iterable[str] = (),
    fielded: bool = False,
) -> str:
    """AND across PICO groups, OR within a group (port of buildProsperoPicoQuery)."""
    groups: list[str] = []
    for values, fld in (
        (condition, "PA"),
        (intervention, "IV"),
        (comparator, "CM"),
        (outcomes, "OP"),
        (additional, None),
    ):
        cleaned = list(dict.fromkeys(v.strip() for v in values if v and v.strip()))
        if not cleaned:
            continue
        group = "(" + " OR ".join(quote_term(v) for v in cleaned) + ")"
        groups.append(f"{group}:{fld}" if fielded and fld else group)
    return " AND ".join(groups)


def build_filters(
    *,
    record_type: Iterable[str] = (),
    review_status: Iterable[str] = (),
    year_first_published: Iterable[str | int] = (),
    date_registered: tuple[str, str] | None = None,
) -> list[dict]:
    filters: list[dict] = []
    if record_type := list(record_type):
        filters.append({"name": "recordtype", "value": record_type})
    if review_status := list(review_status):
        filters.append({"name": "reviewstatus", "value": review_status})
    if years := [str(y) for y in year_first_published]:
        filters.append({"name": "yearfirstpublished", "value": years})
    if date_registered:
        start, end = date_registered
        filters.append({"name": "dateinprospero", "value": [f"{start or end} to {end or start}"]})
    return filters


# --------------------------------------------------------------------------- cache


class PublicCache:
    """Successful public responses only, keyed by a stable hash; TTL default 6 h."""

    def __init__(self, directory: str | Path | None = None, ttl_s: float | None = None, enabled: bool | None = None):
        default_dir = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "meta-pipe" / "prospero"
        self.directory = Path(directory or os.environ.get("PROSPERO_CACHE_DIR") or default_dir)
        self.ttl_s = ttl_s if ttl_s is not None else float(os.environ.get("PROSPERO_CACHE_TTL_S", 21600))
        self.enabled = enabled if enabled is not None else os.environ.get("PROSPERO_CACHE_ENABLED", "true") != "false"

    @staticmethod
    def key(value: Any) -> str:
        return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def get(self, namespace: str, key: str) -> Any | None:
        path = self.directory / namespace / f"{key}.json"
        if not self.enabled or not path.exists():
            return None
        try:
            envelope = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if time.time() - envelope.get("created_at", 0) > self.ttl_s:
            return None
        return envelope.get("data")

    def put(self, namespace: str, key: str, data: Any) -> None:
        if not self.enabled:
            return
        path = self.directory / namespace / f"{key}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        # A temporary name of its own for each writer: two scans writing the same key shared
        # "<key>.tmp" and the second rename raised FileNotFoundError.
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f"{key}.", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"created_at": time.time(), "data": data}, handle, ensure_ascii=False)
        os.replace(tmp, path)


# --------------------------------------------------------------------------- client


class ProsperoClient:
    def __init__(
        self,
        base_url: str | None = None,
        timeout_s: float | None = None,
        session: requests.Session | None = None,
        cache: PublicCache | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        base = base_url or os.environ.get("PROSPERO_BASE_URL") or DEFAULT_BASE_URL
        self.base_url = base if base.endswith("/") else base + "/"
        self.timeout_s = timeout_s or float(os.environ.get("PROSPERO_TIMEOUT_MS", 15000)) / 1000
        self.session = session or requests.Session()
        self.cache = cache or PublicCache()
        self.sleep = sleep

    # -- transport ---------------------------------------------------------------

    def _headers(self) -> dict:
        auth = os.environ.get("PROSPERO_AUTH_TOKEN") or base64.b64encode(str(int(time.time() * 1000)).encode()).decode()
        return {
            "content-type": "application/json",
            "cache-control": "no-cache",
            "pragma": "no-cache",
            "prospero-access-token": os.environ.get("PROSPERO_ACCESS_TOKEN", ""),
            "prospero-auth-token": auth,
        }

    def _post_json(self, path: str, payload: dict) -> Any:
        last: ProsperoError | None = None
        for attempt in range(len(RETRY_DELAYS_S) + 1):
            try:
                return self._post_once(path, payload)
            except ProsperoError as error:
                last = error
                if not error.retryable or attempt >= len(RETRY_DELAYS_S):
                    raise
                self.sleep(RETRY_DELAYS_S[attempt])
        raise last  # pragma: no cover

    def _post_once(self, path: str, payload: dict) -> Any:
        url = self.base_url + path
        try:
            res = self.session.post(url, headers=self._headers(), data=json.dumps(payload), timeout=self.timeout_s)
        except requests.Timeout as exc:
            raise ProsperoError("NETWORK_TIMEOUT", f"PROSPERO timed out after {self.timeout_s}s", retryable=True, details={"path": path}) from exc
        except requests.RequestException as exc:
            raise ProsperoError("NETWORK_ERROR", f"request failed: {exc.__class__.__name__}: {exc}", retryable=True, details={"path": path}) from exc
        if res.status_code in (401, 403):
            raise ProsperoError("AUTH_REQUIRED", f"PROSPERO returned HTTP {res.status_code}", details={"path": path})
        if res.status_code == 429 or res.status_code >= 500:
            raise ProsperoError("SITE_UNAVAILABLE", f"PROSPERO returned HTTP {res.status_code}", retryable=True, details={"path": path})
        if not res.ok:
            raise ProsperoError("HTTP_ERROR", f"PROSPERO returned HTTP {res.status_code}", details={"path": path, "preview": res.text[:300]})
        try:
            return res.json()
        except ValueError as exc:
            raise ProsperoError("INVALID_RESPONSE", "PROSPERO returned non-JSON content", details={"path": path, "preview": res.text[:300]}) from exc

    # -- search ----------------------------------------------------------------

    def search(
        self,
        query: str,
        *,
        field: str = "ALL",
        page: int = 1,
        page_size: int = 50,
        sort: str = "year",
        sort_order: str = "desc",
        filters: list[dict] | None = None,
    ) -> ProsperoSearchPage:
        query = (query or "").strip()
        if not query:
            raise ProsperoError("INVALID_QUERY", "empty PROSPERO query")
        if field not in FIELDS:
            raise ProsperoError("INVALID_QUERY", f"unknown field {field!r}")
        page_size = max(1, min(50, int(page_size)))
        effective = query if field == "ALL" else f"({query}):{field}"
        payload = {
            # term and actual MUST match: a mismatch makes PROSPERO return every record.
            "term": effective,
            "actual": effective,
            "line": page,
            "page": page,
            "nperpage": page_size,
            "sort": SORTS.get(sort, sort),
            "sortorder": sort_order,
            "filters": filters or [],
            "download": False,
        }
        key = self.cache.key(payload)
        cached = self.cache.get("search", key)
        if cached is not None:
            result = parse_search_response(cached, effective, page, page_size)
            result.cache = "hit"
            return result
        raw = self._post_json("search", payload)
        result = parse_search_response(raw, effective, page, page_size)  # raises on any bad shape
        self.cache.put("search", key, raw)
        return result

    def search_all(self, query: str, *, max_records: int = 200, **kwargs: Any) -> tuple[int, list[ProsperoHit]]:
        """Page through results (port of bulkSearch). Returns (total_hits, unique hits).

        At most min(max_records, MAX_RECORDS_PER_SEARCH) hits are returned. total_hits is the
        registry's full count: total_hits > len(hits) means the result is TRUNCATED, never complete.
        """
        bounded = max(1, min(MAX_RECORDS_PER_SEARCH, int(max_records)))
        page_size = min(50, bounded)
        first = self.search(query, page=1, page_size=page_size, **kwargs)
        pages = [first]
        total_pages = min(-(-first.total_hits // page_size), -(-bounded // page_size))
        for page in range(2, total_pages + 1):
            pages.append(self.search(query, page=page, page_size=page_size, **kwargs))
        unique: dict[str, ProsperoHit] = {}
        for p in pages:
            for hit in p.hits:
                unique.setdefault(hit.accession_number or hit.record_id, hit)
        return first.total_hits, list(unique.values())[:bounded]

    def get(self, accession: str) -> ProsperoHit | None:
        accession = accession.strip().upper()
        page = self.search(accession, field="AN", page_size=10, sort="accession", sort_order="asc")
        return next((h for h in page.hits if h.accession_number.upper() == accession), None)

    def health(self, accession: str = POSITIVE_CONTROL_ACCESSION) -> dict:
        """Positive control: a known record must be retrievable before zero hits mean anything."""
        try:
            hit = self.get(accession)
        except ProsperoError as error:
            return {"ok": False, "accession": accession, "error": error.to_dict()}
        if hit is None:
            return {"ok": False, "accession": accession, "error": {"code": "POSITIVE_CONTROL_MISSING", "message": f"{accession} not returned"}}
        return {"ok": True, "accession": accession, "title": hit.title}

    def check_similar(
        self,
        *,
        title: str,
        review_question: str,
        condition: str = "",
        intervention: str = "",
        comparator: str = "",
        outcomes: str = "",
        threshold: float = 0.4,
    ) -> list[SimilarReview]:
        raw = self._post_json(
            "record/checksimilarrecords",
            {
                "recordversion": 0,
                "title": title,
                "rq": review_question,
                "condition": condition,
                "intervention": intervention,
                "comparator": comparator,
                "outcomes": outcomes,
                "threshold": threshold,
            },
        )
        return parse_similar_response(raw)


# --------------------------------------------------------------------------- parsers


def parse_search_response(raw: Any, query: str, page: int, page_size: int) -> ProsperoSearchPage:
    """PROSPERO returns a list with one entry per query line. Anything unexpected raises."""
    if not isinstance(raw, list) or not raw or not isinstance(raw[0], dict):
        raise ProsperoError("INVALID_RESPONSE", "search response is not a non-empty list", details={"type": type(raw).__name__})
    entry = raw[0]
    note = entry.get("note")
    if isinstance(note, dict) and note.get("status", "ok") != "ok":
        message = (note.get("errormessage") or {}).get("errormessage") if isinstance(note.get("errormessage"), dict) else note.get("status")
        raise ProsperoError("SEARCH_ERROR", f"PROSPERO search error: {message}", details={"note": note})
    hits_block = (entry.get("retvals") or {}).get("hits")
    if not isinstance(hits_block, dict) or not isinstance(hits_block.get("hits"), list):
        raise ProsperoError("INVALID_RESPONSE", "search response has no retvals.hits.hits list")
    total = (hits_block.get("total") or {}).get("value")
    if not isinstance(total, int):
        raise ProsperoError("INVALID_RESPONSE", "search response has no integer total")
    hits = []
    for item in hits_block["hits"]:
        src = item.get("_source") or {}
        accession = str(src.get("accessionnumber") or "")
        hits.append(
            ProsperoHit(
                accession_number=accession,
                title=strip_html(src.get("title")),
                review_status=src.get("reviewstatus"),
                record_type=src.get("recordtype"),
                year_first_published=_int_or_none(src.get("yearfirstpublished")),
                record_id=str(item.get("_id") or src.get("recordid") or ""),
                url=VIEW_URL.format(accession=accession) if accession else "",
            )
        )
    return ProsperoSearchPage(query, page, page_size, total, hits, (entry.get("retvals") or {}).get("aggs") or {})


def parse_similar_response(raw: Any) -> list[SimilarReview]:
    if not isinstance(raw, dict):
        raise ProsperoError("INVALID_RESPONSE", "similar-records response is not an object")
    if raw.get("status", "ok") != "ok":
        err = raw.get("errormessage")
        message = err.get("errormessage") if isinstance(err, dict) else err
        raise ProsperoError("SIMILAR_CHECK_ERROR", f"PROSPERO similar-records error: {message}", details={"response": raw})
    results = raw.get("results")
    if not isinstance(results, list):
        raise ProsperoError("INVALID_RESPONSE", "similar-records response has no results list")
    return [
        SimilarReview(
            accession_number=str(r.get("AccessionNumber") or ""),
            title=strip_html(r.get("Title")),
            review_question=strip_html(r.get("ReviewQ")),
            first_published=r.get("DateFirstPublished"),
            score=_float_or_none(r.get("percent")),
            record_id=str(r.get("RecordID") or ""),
        )
        for r in results
    ]


# --------------------------------------------------------------------------- triage / export


def rank_hits(hits: list[ProsperoHit], concepts: Iterable[str]) -> list[ProsperoHit]:
    """Port of rankSearchHits: title term overlap, highest first."""
    terms = [t for t in dict.fromkeys(tok for c in concepts for tok in tokenize(c)) if len(t) > 2]

    def score(hit: ProsperoHit) -> int:
        title = hit.title.lower()
        return sum(2 for t in terms if t in title)

    return sorted(hits, key=score, reverse=True)


def export_hits(hits: list[ProsperoHit], fmt: str) -> str:
    if fmt == "json":
        return json.dumps([h.to_dict() for h in hits], indent=2, ensure_ascii=False) + "\n"
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["accession_number", "title", "review_status", "year_first_published", "url"])
        for h in hits:
            writer.writerow([h.accession_number, h.title, h.review_status or "", h.year_first_published or "", h.url])
        return buf.getvalue()
    if fmt == "ris":
        blocks = []
        for h in hits:
            lines = ["TY  - RPRT", f"TI  - {h.title}", f"AN  - {h.accession_number}"]
            if h.year_first_published:
                lines.append(f"PY  - {h.year_first_published}")
            lines += [f"UR  - {h.url}", "ER  - "]
            blocks.append("\n".join(lines))
        return "\n\n".join(blocks) + ("\n" if blocks else "")
    raise ValueError(f"unknown format {fmt!r}")


# --------------------------------------------------------------------------- CLI


def _emit(obj: Any) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("health", help="positive control: fetch a known record")
    g = sub.add_parser("get", help="look up one CRD accession")
    g.add_argument("accession")
    s = sub.add_parser("search", help="search public records")
    s.add_argument("query")
    s.add_argument("--field", default="ALL", choices=sorted(FIELDS))
    s.add_argument("--year", help="comma list of first-published years, e.g. 2025,2026")
    s.add_argument("--status", action="append", default=[], help="Ongoing / Completed (repeatable)")
    s.add_argument("--max", type=int, default=50,
                   help=f"records to return (default 50; capped at {MAX_RECORDS_PER_SEARCH} per search)")
    s.add_argument("--format", default="json", choices=["json", "csv", "ris"])
    args = ap.parse_args(argv)
    client = ProsperoClient()
    try:
        if args.cmd == "health":
            result = client.health()
            _emit(result)
            return 0 if result["ok"] else 2
        if args.cmd == "get":
            hit = client.get(args.accession)
            _emit({"found": hit is not None, "record": hit.to_dict() if hit else None})
            return 0 if hit else 1
        filters = build_filters(review_status=args.status, year_first_published=(args.year.split(",") if args.year else []))
        total, hits = client.search_all(args.query, field=args.field, max_records=args.max, filters=filters)
        truncated = total > len(hits)
        if truncated:
            print(f"TRUNCATED: {len(hits)} of {total} hits returned (--max {args.max}, client cap "
                  f"{MAX_RECORDS_PER_SEARCH} per search); split the search, e.g. one --year at a time",
                  file=sys.stderr)
        if args.format == "json":
            _emit({"query": args.query, "total_hits": total, "returned": len(hits), "truncated": truncated,
                   "max_records_cap": MAX_RECORDS_PER_SEARCH, "hits": [h.to_dict() for h in hits]})
        else:
            sys.stdout.write(export_hits(hits, args.format))
        return 2 if truncated else 0      # a truncated search is not a finished one
    except ProsperoError as error:
        _emit({"ok": False, "error": error.to_dict()})
        return 2


if __name__ == "__main__":
    sys.exit(main())
