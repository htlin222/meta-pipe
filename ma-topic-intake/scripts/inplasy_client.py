#!/usr/bin/env python3
"""INPLASY public-registry client (read-only), fail-closed.

INPLASY (https://inplasy.com, International Platform of Registered Systematic Review and
Meta-analysis Protocols) is the second-largest SR/MA protocol registry after PROSPERO, and
many protocols that are never on PROSPERO are registered there. A topic is not "free"
until both registries have been checked.

INPLASY has no search API of its own; it is a WordPress site where every protocol is a
page (slug `inplasy-YYYY-M-NNNN`). This client uses the public WordPress REST endpoint
`/wp-json/wp/v2/pages?search=...`, which returns the total hit count in `X-WP-Total`.

Search semantics (verified live, Dec 2026):
  * every term must appear (AND); "quoted phrases" are matched as phrases; there is no OR,
    so callers run one query per synonym combination and union the results;
  * matching is a substring match over title + excerpt + page body, i.e. accession,
    protocol title, keywords and review status;
  * bimonthly listing pages (`march-april-2026`, `published-articles`, ...) also match and
    are dropped here: only protocol pages are hits;
  * a leading "-" excludes a term, so it is stripped from user terms.

Page layouts parsed (both carry accession, title and review status):
  2020-2025  "INPLASY2021120133 / <title> / Keywords: ... / Review Status: Ongoing"
  2026-      "Registered protocol / INPLASY2026100115 / Protocol title / <title> / ...
              Current review stage / Ongoing"

Fail-closed contract: every failure (network, HTTP, non-JSON, missing X-WP-Total, a page
that cannot be identified) raises InplasyError, never an empty list, because callers would read
it as "no competing registrations". A protocol page with no title in its text (page images plus
a PDF link) is a hit with an empty title: the caller must not read it as "no overlap". A search with more hits than max_records is reported
as truncated by the caller.

CLI (JSON on stdout):
  uv run inplasy_client.py health
  uv run inplasy_client.py search "multiple myeloma" "network meta-analysis" --since 2024-01-01
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass

import requests

BASE_URL = "https://inplasy.com/wp-json/wp/v2/pages"
# Known live record, used as a positive control before trusting a zero-hit result.
POSITIVE_CONTROL_SLUG = "inplasy-2020-3-0017"
POSITIVE_CONTROL_ACCESSION = "INPLASY202030017"
PROTOCOL_SLUG = re.compile(r"^inplasy-(\d{4})-\d{1,2}-\d+$")
ACCESSION = re.compile(r"INPLASY\s?(\d{8,})")
PER_PAGE = 100
RETRY_DELAYS_S = (0.5, 1.5, 3.0)
FIELDS = "id,date,link,slug,content"
USER_AGENT = "meta-pipe-competitor-scan (read-only)"


class InplasyError(RuntimeError):
    """An INPLASY call failed. Callers must treat the result as UNKNOWN, never as zero."""

    def __init__(self, code: str, message: str, *, retryable: bool = False):
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.retryable = retryable

    def to_dict(self) -> dict:
        return {"code": self.code, "message": str(self), "retryable": self.retryable}


@dataclass
class InplasyHit:
    accession_number: str
    title: str
    review_status: str | None
    year_first_published: int | None
    date: str
    url: str
    registry: str = "INPLASY"

    def to_dict(self) -> dict:
        return asdict(self)


def _text_lines(rendered: str) -> list[str]:
    text = re.sub(r"<(script|style)\b.*?</\1>", "", rendered or "", flags=re.DOTALL | re.IGNORECASE)
    text = html.unescape(re.sub(r"<[^>]+>", "\n", text))
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


def parse_protocol_page(page: dict) -> InplasyHit:
    """Turn one WP page object into a hit; raise InplasyError if the record cannot be identified.

    A protocol page whose title is not in the page text is returned with an empty title.
    """
    slug = page.get("slug") or ""
    lines = _text_lines((page.get("content") or {}).get("rendered", ""))
    acc_idx = next((i for i, ln in enumerate(lines) if ACCESSION.search(ln)), None)
    slug_match = PROTOCOL_SLUG.match(slug)
    if acc_idx is not None:
        accession = "INPLASY" + ACCESSION.search(lines[acc_idx]).group(1)
    elif slug_match:
        # Some records (2024) are page images plus a PDF link: accession and title are not in the
        # page text. The slug is the accession (inplasy-2024-3-0009 = INPLASY202430009); the title
        # stays empty, which the competitor scan sends to adjudication instead of clearing it.
        accession = "INPLASY" + slug[len("inplasy-"):].replace("-", "")
    else:
        raise InplasyError("PARSE", f"{slug}: no INPLASY accession in page")

    title = ""
    status = None
    for i, ln in enumerate(lines):
        low = ln.lower().rstrip(":")
        if low == "protocol title" and i + 1 < len(lines):
            title = lines[i + 1]
        elif low == "current review stage" and i + 1 < len(lines):
            status = lines[i + 1]
        else:
            m = re.match(r"(?:current\s+)?review\s+status\s*:\s*(.+)", ln, re.IGNORECASE)
            if m and status is None:
                status = m.group(1).strip()
    if not title and acc_idx is not None:  # 2020-2025 layout: the title is the line after the accession
        nxt = lines[acc_idx + 1] if acc_idx + 1 < len(lines) else ""
        if nxt and not nxt.lower().startswith(("keywords", "download", "review status")):
            title = nxt
    if not title and not slug_match:
        raise InplasyError("PARSE", f"{slug}: protocol title not found")

    m = slug_match
    year = int(m.group(1)) if m else (int(accession[7:11]) if len(accession) >= 11 else None)
    return InplasyHit(accession_number=accession, title=title, review_status=status,
                      year_first_published=year, date=(page.get("date") or "")[:10],
                      url=page.get("link") or f"https://inplasy.com/{slug}/")


def build_search(terms: list[str]) -> str:
    """AND of quoted phrases; WordPress has no OR, so run one search per combination."""
    clean = [re.sub(r'["]', "", t).strip().lstrip("-").strip() for t in terms]
    return " ".join(f'"{t}"' for t in clean if t)


class InplasyClient:
    def __init__(self, session: requests.Session | None = None, sleep: Callable[[float], None] = time.sleep,
                 base_url: str = BASE_URL, interval_s: float = 0.4):
        self.session = session or requests.Session()
        self.sleep = sleep
        self.base_url = base_url
        self.interval_s = interval_s
        self._last = 0.0

    def _get(self, params: dict) -> tuple[list, int]:
        error = "no attempt"
        for delay in (*RETRY_DELAYS_S, None):
            wait = self.interval_s - (time.monotonic() - self._last)
            if wait > 0:
                self.sleep(wait)
            self._last = time.monotonic()
            try:
                res = self.session.get(self.base_url, params=params, timeout=30,
                                       headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
                if res.status_code == 429 or res.status_code >= 500:
                    error = f"HTTP {res.status_code}"
                elif not res.ok:
                    raise InplasyError("HTTP", f"HTTP {res.status_code}")
                else:
                    try:
                        data = res.json()
                    except ValueError:
                        raise InplasyError("NON_JSON", "response is not JSON") from None
                    if not isinstance(data, list):
                        raise InplasyError("SHAPE", "response is not a list of pages")
                    total = (res.headers or {}).get("X-WP-Total") or (res.headers or {}).get("x-wp-total")
                    if total is None or not str(total).isdigit():
                        raise InplasyError("SHAPE", "missing X-WP-Total header")
                    return data, int(total)
            except requests.RequestException as exc:
                error = f"{exc.__class__.__name__}: {exc}"
            if delay is None:
                break
            self.sleep(delay)
        raise InplasyError("NETWORK", error, retryable=True)

    def search_all(self, terms: list[str], *, since: dt.date | None = None,
                   max_records: int = 500) -> tuple[int, list[InplasyHit]]:
        """Return (total protocol hits, parsed hits). total > len(hits) means truncated.

        The WordPress total also counts listing pages; it is corrected for the listing
        pages seen, so it is exact once every page has been fetched.
        """
        search = build_search(terms)
        if not search:
            raise InplasyError("QUERY", "empty search")
        params = {"search": search, "per_page": PER_PAGE, "orderby": "date", "order": "desc", "_fields": FIELDS}
        if since:
            params["after"] = f"{since.isoformat()}T00:00:00"
        hits: dict[str, InplasyHit] = {}
        non_protocol = 0
        total_raw = 0
        page = 1
        while True:
            data, total_raw = self._get({**params, "page": page})
            for item in data:
                if not PROTOCOL_SLUG.match(item.get("slug") or ""):
                    non_protocol += 1
                    continue
                hit = parse_protocol_page(item)
                hits.setdefault(hit.accession_number, hit)
            fetched = (page - 1) * PER_PAGE + len(data)
            if fetched >= total_raw or not data or len(hits) >= max_records:
                break
            page += 1
        total = total_raw - non_protocol if fetched >= total_raw else max(total_raw - non_protocol, len(hits) + 1)
        return total, list(hits.values())

    def health(self, slug: str = POSITIVE_CONTROL_SLUG, accession: str = POSITIVE_CONTROL_ACCESSION) -> dict:
        try:
            data, _ = self._get({"slug": slug, "_fields": FIELDS})
            hit = parse_protocol_page(data[0]) if data else None
            ok = hit is not None and hit.accession_number == accession
            return {"ok": ok, "accession": accession, "error": None if ok else "positive control record not returned"}
        except InplasyError as error:
            return {"ok": False, "accession": accession, "error": error.to_dict()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("health")
    s = sub.add_parser("search", help="AND of the given phrases")
    s.add_argument("terms", nargs="+")
    s.add_argument("--since", type=dt.date.fromisoformat)
    s.add_argument("--max", type=int, default=500)
    args = ap.parse_args(argv)
    client = InplasyClient()
    if args.cmd == "health":
        out = client.health()
        print(json.dumps(out, indent=2))
        return 0 if out["ok"] else 2
    try:
        total, hits = client.search_all(args.terms, since=args.since, max_records=args.max)
    except InplasyError as error:
        print(json.dumps({"ok": False, "error": error.to_dict()}, indent=2))
        return 2
    print(json.dumps({"ok": total <= len(hits), "total_hits": total, "retrieved": len(hits),
                      "hits": [h.to_dict() for h in hits]}, indent=2, ensure_ascii=False))
    return 0 if total <= len(hits) else 2      # a truncated search is not a finished one


if __name__ == "__main__":
    sys.exit(main())
