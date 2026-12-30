#!/usr/bin/env python3
"""OSF Registries client (read-only), fail-closed.

OSF Registries (https://osf.io/registries) is, with PROSPERO and INPLASY, one of the three
places SR/MA protocols are commonly registered (it is where PROSPERO sends scoping
reviews, and many teams preregister NMAs there). A topic is not "free" until all three
have been checked.

Uses the public JSON:API at https://api.osf.io/v2/registrations/ (no login).

Search semantics (verified live, Dec 2026):
  * `filter[title]` is a case-insensitive substring match on ONE string; repeating it
    does not AND (the last value wins), so the scan runs one search per condition synonym;
  * `filter[date_registered]` is not filterable, `filter[date_created]` is; a
    registration's node is created at or before registration, so the window is widened
    by a year on `date_created` and recency is judged on `date_registered` afterwards;
  * the total count is `links.meta.total`; titles are HTML-escaped (`&amp;`).

OSF has no review-status field (nothing like PROSPERO's "Ongoing"). A registration that is
not withdrawn is reported as status `registered`; the scan treats a recent one as live,
i.e. it can block a topic (fail-closed). Registrations of primary studies are common on
OSF, so `is_review` marks SR/MA registrations (by title or registration template).
Embargoed registrations are not public and cannot be found by anyone.

Fail-closed contract: every failure (network, HTTP, non-JSON, unexpected shape, missing
total) raises OsfError, never an empty list.

CLI (JSON on stdout):
  uv run osf_client.py health
  uv run osf_client.py search "chemotherapy-induced thrombocytopenia" --since 2024-01-01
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

BASE_URL = "https://api.osf.io/v2/registrations/"
# Known live SR/NMA registration (ANIMALiA, 2019), used as a positive control.
POSITIVE_CONTROL_ID = "apwef"
PAGE_SIZE = 100
RETRY_DELAYS_S = (0.5, 1.5, 3.0)
USER_AGENT = "meta-pipe-competitor-scan (read-only)"
REVIEW_TITLE = re.compile(r"systematic[- ]review|meta[- ]?analy|scoping review|umbrella review|"
                          r"evidence synthesis|rapid review|pooled analysis|living review", re.IGNORECASE)
REVIEW_TEMPLATE = re.compile(r"systematic review|meta[- ]?analy|scoping|prisma", re.IGNORECASE)


class OsfError(RuntimeError):
    """An OSF call failed. Callers must treat the result as UNKNOWN, never as zero."""

    def __init__(self, code: str, message: str, *, retryable: bool = False):
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.retryable = retryable

    def to_dict(self) -> dict:
        return {"code": self.code, "message": str(self), "retryable": self.retryable}


@dataclass
class OsfHit:
    accession_number: str          # "OSF:<id>"
    title: str
    review_status: str             # "registered" | "withdrawn"
    year_first_published: int | None
    date: str
    template: str
    is_review: bool
    url: str
    registry: str = "OSF"

    def to_dict(self) -> dict:
        return asdict(self)


def parse_registration(item: dict) -> OsfHit:
    try:
        rid, attrs = item["id"], item["attributes"]
        title = html.unescape(attrs["title"] or "").strip()
    except (KeyError, TypeError):
        raise OsfError("SHAPE", "registration without id/attributes/title") from None
    if not title:
        raise OsfError("SHAPE", f"registration {rid} has no title")
    registered = (attrs.get("date_registered") or "")[:10]
    template = attrs.get("registration_supplement") or ""
    return OsfHit(
        accession_number=f"OSF:{rid}", title=title,
        review_status="withdrawn" if attrs.get("withdrawn") else "registered",
        year_first_published=int(registered[:4]) if registered[:4].isdigit() else None,
        date=registered, template=template,
        is_review=bool(REVIEW_TITLE.search(title) or REVIEW_TEMPLATE.search(template)),
        url=((item.get("links") or {}).get("html")) or f"https://osf.io/{rid}/",
    )


class OsfClient:
    def __init__(self, session: requests.Session | None = None, sleep: Callable[[float], None] = time.sleep,
                 base_url: str = BASE_URL, interval_s: float = 0.4):
        self.session = session or requests.Session()
        self.sleep = sleep
        self.base_url = base_url
        self.interval_s = interval_s
        self._last = 0.0

    def _get(self, url: str, params: dict | None = None) -> dict:
        error = "no attempt"
        for delay in (*RETRY_DELAYS_S, None):
            wait = self.interval_s - (time.monotonic() - self._last)
            if wait > 0:
                self.sleep(wait)
            self._last = time.monotonic()
            try:
                res = self.session.get(url, params=params, timeout=30,
                                       headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.api+json"})
                if res.status_code == 429 or res.status_code >= 500:
                    error = f"HTTP {res.status_code}"
                elif not res.ok:
                    raise OsfError("HTTP", f"HTTP {res.status_code}")
                else:
                    try:
                        data = res.json()
                    except ValueError:
                        raise OsfError("NON_JSON", "response is not JSON") from None
                    if not isinstance(data, dict) or "data" not in data:
                        raise OsfError("SHAPE", "response has no data")
                    if data.get("errors"):
                        raise OsfError("API", str(data["errors"])[:300])
                    return data
            except requests.RequestException as exc:
                error = f"{exc.__class__.__name__}: {exc}"
            if delay is None:
                break
            self.sleep(delay)
        raise OsfError("NETWORK", error, retryable=True)

    def search_all(self, title: str, *, since: dt.date | None = None,
                   max_records: int = 500) -> tuple[int, list[OsfHit]]:
        """Registrations whose title contains `title`. (total, hits); total > len(hits) = truncated.

        With `since`, only registrations created from a year before `since` are fetched;
        callers judge recency on the hit's registration date.
        """
        title = (title or "").strip()
        if not title:
            raise OsfError("QUERY", "empty title filter")
        params = {"filter[title]": title, "page[size]": PAGE_SIZE, "sort": "-date_created"}
        if since:
            # 366 days, not replace(year=...): that raises on 29 February.
            params["filter[date_created][gte]"] = (since - dt.timedelta(days=366)).isoformat()
        hits: dict[str, OsfHit] = {}
        url, total = self.base_url, None
        while url:
            data = self._get(url, params)
            params = None  # the `next` link carries the query
            meta = ((data.get("links") or {}).get("meta") or {})
            if not isinstance(meta.get("total"), int):
                raise OsfError("SHAPE", "missing links.meta.total")
            total = meta["total"]
            if not isinstance(data["data"], list):
                raise OsfError("SHAPE", "data is not a list")
            for item in data["data"]:
                hit = parse_registration(item)
                hits.setdefault(hit.accession_number, hit)
            if len(hits) >= max_records:
                break
            url = (data.get("links") or {}).get("next")
        return total or 0, list(hits.values())

    def health(self, rid: str = POSITIVE_CONTROL_ID) -> dict:
        try:
            data = self._get(f"{self.base_url}{rid}/")
            hit = parse_registration(data["data"]) if isinstance(data.get("data"), dict) else None
            ok = hit is not None and hit.accession_number == f"OSF:{rid}"
            return {"ok": ok, "accession": f"OSF:{rid}", "error": None if ok else "positive control record not returned"}
        except OsfError as error:
            return {"ok": False, "accession": f"OSF:{rid}", "error": error.to_dict()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("health")
    s = sub.add_parser("search", help="registrations whose title contains the phrase")
    s.add_argument("title")
    s.add_argument("--since", type=dt.date.fromisoformat)
    s.add_argument("--max", type=int, default=500)
    s.add_argument("--reviews-only", action="store_true")
    args = ap.parse_args(argv)
    client = OsfClient()
    if args.cmd == "health":
        out = client.health()
        print(json.dumps(out, indent=2))
        return 0 if out["ok"] else 2
    try:
        total, hits = client.search_all(args.title, since=args.since, max_records=args.max)
    except OsfError as error:
        print(json.dumps({"ok": False, "error": error.to_dict()}, indent=2))
        return 2
    shown = [h for h in hits if h.is_review] if args.reviews_only else hits
    print(json.dumps({"ok": total <= len(hits), "total_hits": total, "retrieved": len(hits),
                      "hits": [h.to_dict() for h in shown]}, indent=2, ensure_ascii=False))
    return 0 if total <= len(hits) else 2      # a truncated search is not a finished one


if __name__ == "__main__":
    sys.exit(main())
