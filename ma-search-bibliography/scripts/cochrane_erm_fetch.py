#!/usr/bin/env python3
"""Fetch Cochrane Library search results via an institutional proxy using ego-browser.

This script automates search and citation extraction from the Cochrane Library
web interface (CDSR — Cochrane Database of Systematic Reviews) using ego-browser
(ego-lite). It is designed for users who access Cochrane through an institutional
proxy or ERM gateway and therefore cannot use the public API endpoint.

The institutional endpoint URL is **never** hardcoded. Set it in ``.env``::

    COCHRANE_LIBRARY_URL=https://www-cochranelibrary-com.your-institution.org:8443

If you have direct access (no proxy)::

    COCHRANE_LIBRARY_URL=https://www.cochranelibrary.com

The script produces the same outputs (JSON, BibTeX, log) as ``cochrane_fetch.py``
so it can be used as a drop-in replacement in ``run_multi_db_search.py``.

Requirements
------------
* ``ego-browser`` (ego-lite) installed and available on ``$PATH``.
* ``COCHRANE_LIBRARY_URL`` set in ``.env``.
* An active browser session with institutional access (IP-authenticated proxy,
  VPN, or logged-in session).

Usage
-----
::

    uv run ma-search-bibliography/scripts/cochrane_erm_fetch.py \\
        --query "breast cancer immunotherapy" \\
        --out-json projects/myproject/02_search/round-01/cochrane.json \\
        --out-bib  projects/myproject/02_search/round-01/cochrane.bib \\
        --out-log  projects/myproject/02_search/round-01/cochrane.log

CLI is identical to ``cochrane_fetch.py`` plus a few extra options::

    --result-type   review | protocol | central | editorial | specialcollections | cca
    --max-pages     Safety cap on pagination (default 20 pages × 100 = 2000 results)
    --include-abstracts  Visit each review page to extract the abstract (slower)
"""

from __future__ import annotations

import hashlib
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path
from typing import Any
from urllib.parse import quote

from env_utils import load_dotenv

# ─── env-var help ───────────────────────────────────────────────────────────

ENV_VAR = "COCHRANE_LIBRARY_URL"

MISSING_ENV_MSG = f"""\
╔══════════════════════════════════════════════════════════════════╗
║  {ENV_VAR} is not set in .env                                ║
╠══════════════════════════════════════════════════════════════════╣
║  This script automates the Cochrane Library *web interface*      ║
║  through your institutional proxy. It does NOT use a public API. ║
║                                                                  ║
║  Add this line to your project's .env:                           ║
║                                                                  ║
║    {ENV_VAR}=https://www-cochranelibrary-com.your-inst.org:8443   ║
║                                                                  ║
║  Replace the URL with your institution's Cochrane Library proxy. ║
║  If you have direct access (no proxy):                           ║
║                                                                  ║
║    {ENV_VAR}=https://www.cochranelibrary.com                     ║
║                                                                  ║
║  The value is the base URL — no path, no query string.           ║
╚══════════════════════════════════════════════════════════════════╝
"""

# ─── constants ──────────────────────────────────────────────────────────────

DEFAULT_RESULT_TYPE = "review"
DEFAULT_PER_PAGE = 100  # Cochrane supports 10, 25, 50, 100
DEFAULT_MAX_PAGES = 20  # safety cap: 20 × 100 = 2000 results

RESULT_TYPES = {
    "review": "Cochrane Reviews (CDSR)",
    "protocol": "Cochrane Protocols",
    "central": "Trials (CENTRAL)",
    "editorial": "Editorials",
    "specialcollections": "Special Collections",
    "cca": "Clinical Answers",
}

# ─── helpers ────────────────────────────────────────────────────────────────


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


def extract_doi_from_href(href: str) -> str:
    """Extract DOI from a Cochrane review link like /cdsr/doi/10.1002/14651858.CD013448.pub2/full."""
    match = re.search(r"/(?:cdsr|central)/doi/(10\.\d+/[^/?#]+)", href)
    return match.group(1) if match else ""


def build_bib_entry(entry: dict[str, Any], note: str, index: int) -> str | None:
    title = entry.get("title", "")
    journal = entry.get("journal", "") or "Cochrane Database Syst Rev"
    doi = entry.get("doi", "")
    pub_date = entry.get("date", "")
    year = extract_year(str(pub_date))

    authors = entry.get("authors", "")
    first_author = authors.split(",")[0].strip() if authors else "unknown"
    # Try to get a lastname-like key
    key_parts = re.findall(r"[A-Za-z]+", first_author)
    key = sanitize_key(f"{''.join(key_parts[:2])}{year}") + stable_suffix(index, doi, title)

    fields = {
        "title": title,
        "author": authors,
        "journal": journal,
        "year": year,
        "doi": doi,
        "note": note,
        "abstract": entry.get("abstract", ""),
    }

    bib_lines = [f"@article{{{key},"]
    for k, v in fields.items():
        if v:
            bib_lines.append(f"  {k} = {{{bib_escape(str(v))}}},")
    bib_lines.append("}\n")
    return "\n".join(bib_lines)


# ─── ego-browser JS script ──────────────────────────────────────────────────

# The JS is executed by `ego-browser nodejs`. It:
# 1. Navigates to the constructable search URL (page 1)
# 2. Extracts all result items from the DOM deterministically
# 3. Loops through remaining pages via the `cur` URL parameter
# 4. Optionally visits each review page to extract abstracts
# 5. Prints JSON to stdout

JS_TEMPLATE = r"""
const BASE = "__BASE__";
const QUERY = "__QUERY__";
const RESULT_TYPE = "__RESULT_TYPE__";
const PER_PAGE = __PER_PAGE__;
const MAX_PAGES = __MAX_PAGES__;
const INCLUDE_ABSTRACTS = __INCLUDE_ABSTRACTS__;

const task = await taskSpace("cochrane-erm-fetch");
const page = task.page("p1");

// ── build search URL (Liferay portlet params included) ──────────────
function buildSearchUrl(curPage) {
  const params = new URLSearchParams({
    searchBy: "1",
    searchText: QUERY,
    isWordVariations: "",
    resultPerPage: String(PER_PAGE),
    searchType: "basic",
    forceTypeSelection: "true",
    selectedType: RESULT_TYPE,
    displayText: "",
    orderBy: "relevancy",
    p_p_id: "scolarissearchresultsportlet_WAR_scolarissearchresults",
    p_p_lifecycle: "0",
    p_p_state: "normal",
    p_p_mode: "view",
    p_p_col_id: "column-1",
    p_p_col_count: "1",
    cur: String(curPage),
  });
  return `${BASE}/en/search?${params.toString()}`;
}

// ── extract results from current page DOM ────────────────────────────
async function extractResults() {
  return await page.evaluate(() => {
    // Each result has a checkbox like input[name^="exportCD..."]
    // For CENTRAL trials (no checkboxes), fall back to result containers
    const checkboxes = [...document.querySelectorAll('input[type="checkbox"][name^="export"]')];

    // Also find all review/trial links
    const reviewLinks = [...document.querySelectorAll('a[href*="/cdsr/doi/"]')];
    const centralLinks = [...document.querySelectorAll('a[href*="/central/doi/"]')];

    // Determine the result container selector based on what's present
    if (checkboxes.length > 0) {
      // Reviews / Protocols — checkbox-based extraction
      return checkboxes.map(cb => {
        // Walk up to the result container: checkbox is inside a nested div
        let row = cb.parentElement;
        while (row && row.children.length < 2) row = row.parentElement;
        // The sibling container has the heading + metadata
        let meta = row?.nextElementSibling || row?.parentElement?.nextElementSibling;
        if (!meta) meta = row?.parentElement;

        // Title + DOI from the review link
        const titleLink = (meta || document).querySelector('a[href*="/cdsr/doi/"]') ||
                          (meta || document).querySelector('a[href*="/central/doi/"]');
        const title = titleLink ? titleLink.textContent.replace(/\s+/g, ' ').trim() : '';
        const href = titleLink ? titleLink.getAttribute('href') : '';
        const doiMatch = href && href.match(/\/(?:cdsr|central)\/doi\/(10\.\d+\/[^/?#]+)/);
        const doi = doiMatch ? doiMatch[1] : '';

        // Authors: text node after the heading
        const heading = (meta || document).querySelector('h2, h3, [class*="title"]');
        let authors = '';
        if (heading && heading.nextElementSibling) {
          authors = heading.nextElementSibling.textContent.replace(/\s+/g, ' ').trim();
        } else if (heading && heading.parentElement) {
          // authors might be the next text sibling
          const parent = heading.parentElement;
          const texts = [...parent.childNodes]
            .filter(n => n.nodeType === 3 && n.textContent.trim())
            .map(n => n.textContent.trim());
          if (texts.length) authors = texts.join(', ');
        }

        // Date and type badges
        const allText = (meta || document).textContent || '';
        const dateMatch = allText.match(/(\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4})/);
        const date = dateMatch ? dateMatch[1] : '';

        // Type badges (Intervention, Review, Protocol, etc.)
        const badges = [...(meta || document).querySelectorAll('[title]')]
          .filter(el => el.textContent.trim().length < 30 && el.getAttribute('title'))
          .map(el => el.textContent.trim())
          .filter(t => t && !t.includes('access'));

        // Access type
        const accessEl = (meta || document).querySelector('[class*="access"], .free-access, .open-access');
        const access = accessEl ? accessEl.textContent.trim() : '';

        // Extract the Cochrane ID from checkbox name (e.g., exportCD013448.PUB2 → CD013448)
        const idMatch = cb.name.match(/export(CD\d+\.PUB\d+)/);
        const cochraneId = idMatch ? idMatch[1] : cb.name.replace('export', '');

        return {
          cochrane_id: cochraneId,
          title,
          authors,
          date,
          doi,
          type: badges.join('; '),
          access,
          href,
        };
      });
    }

    // Fallback: link-based extraction (for CENTRAL or when no checkboxes)
    const allLinks = [...reviewLinks, ...centralLinks];
    return allLinks
      .filter(a => {
        const href = a.getAttribute('href') || '';
        return href.includes('/doi/') && !href.includes('/about');
      })
      .map(a => ({
        cochrane_id: '',
        title: a.textContent.replace(/\s+/g, ' ').trim(),
        authors: '',
        date: '',
        doi: (a.getAttribute('href') || '').match(/\/(?:cdsr|central)\/doi\/(10\.\d+\/[^/?#]+)/)?.[1] || '',
        type: '',
        access: '',
        href: a.getAttribute('href') || '',
      }));
  });
}

// ── extract abstract from a review page ──────────────────────────────
async function extractAbstract(doiPath) {
  try {
    await page.goto(`${BASE}${doiPath}`, { timeout: 30000 });
    await page.waitForLoadState("networkidle", { timeout: 15000 }).catch(() => {});
    return await page.evaluate(() => {
      const abstractEl = document.querySelector('.abstract, [class*="abstract"], #abstract');
      if (abstractEl) return abstractEl.textContent.replace(/\s+/g, ' ').trim();
      // Fallback: find the section after "Abstract" heading
      const headings = [...document.querySelectorAll('h2, h3')];
      for (const h of headings) {
        if (h.textContent.toLowerCase().includes('abstract')) {
          let next = h.nextElementSibling;
          if (next) return next.textContent.replace(/\s+/g, ' ').trim();
        }
      }
      return '';
    });
  } catch (e) {
    return '';
  }
}

// ── main loop: paginate through results ──────────────────────────────
const allResults = [];
let curPage = 1;
let totalPages = 1;

for (let p = 0; p < MAX_PAGES; p++) {
  const url = buildSearchUrl(curPage);
  await page.goto(url, { timeout: 30000 });
  await page.waitForLoadState("networkidle", { timeout: 15000 }).catch(() => {});

  const pageResults = await extractResults();
  if (pageResults.length === 0) break;

  allResults.push(...pageResults);

  // Check for pagination to determine total pages
  if (p === 0) {
    const pageInfo = await page.evaluate(() => {
      const links = [...document.querySelectorAll('.pagination a, .pagination-page-list a')];
      const pageNumbers = links
        .map(a => parseInt(a.textContent.trim(), 10))
        .filter(n => !isNaN(n));
      return pageNumbers.length ? Math.max(...pageNumbers) : 1;
    });
    totalPages = pageInfo;
  }

  if (curPage >= totalPages) break;
  curPage++;
}

// ── optionally fetch abstracts ───────────────────────────────────────
if (INCLUDE_ABSTRACTS && allResults.length > 0) {
  for (let i = 0; i < allResults.length; i++) {
    if (allResults[i].href) {
      allResults[i].abstract = await extractAbstract(allResults[i].href);
    }
  }
}

// ── output ───────────────────────────────────────────────────────────
console.log(JSON.stringify({
  query: QUERY,
  result_type: RESULT_TYPE,
  retrieved: allResults.length,
  total_pages: totalPages,
  timestamp: new Date().toISOString(),
  endpoint: BASE,
  entries: allResults,
}));
"""


def build_js(
    base_url: str,
    query: str,
    result_type: str,
    per_page: int,
    max_pages: int,
    include_abstracts: bool,
) -> str:
    """Fill in the JS template with the given parameters."""
    js = JS_TEMPLATE
    js = js.replace("__BASE__", base_url.rstrip("/"))
    js = js.replace("__QUERY__", query.replace('"', '\\"'))
    js = js.replace("__RESULT_TYPE__", result_type)
    js = js.replace("__PER_PAGE__", str(per_page))
    js = js.replace("__MAX_PAGES__", str(max_pages))
    js = js.replace("__INCLUDE_ABSTRACTS__", "true" if include_abstracts else "false")
    return js


def run_ego_browser(js: str, timeout: int = 600) -> str:
    """Run ego-browser nodejs with the given JS and return stdout.

    The JS is piped via stdin (heredoc style) to avoid shell-escaping issues
    with large scripts that contain both single and double quotes.
    """
    result = subprocess.run(
        ["ego-browser", "nodejs"],
        input=js,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if result.returncode != 0:
        sys.stderr.write(f"ego-browser failed (exit {result.returncode}):\n{result.stderr}\n")
        raise SystemExit(1)

    # ego-browser routes console.log to stderr in some setups.
    # Check both stdout and stderr for the JSON payload.
    for stream in (result.stdout, result.stderr):
        for line in reversed(stream.splitlines()):
            stripped = line.strip()
            if stripped.startswith("{") and '"entries"' in stripped:
                try:
                    json.loads(stripped)
                    return stripped
                except json.JSONDecodeError:
                    continue
    # If no single-line JSON, try the whole stdout/stderr
    for stream in (result.stdout.strip(), result.stderr.strip()):
        if not stream:
            continue
        try:
            json.loads(stream)
            return stream
        except json.JSONDecodeError:
            continue
    sys.stderr.write(
        f"Could not parse ego-browser output as JSON.\n"
        f"Return code: {result.returncode}\n"
        f"Stderr:\n{result.stderr[:1000]}\n"
        f"Stdout (first 500 chars):\n{result.stdout[:500]}\n"
    )
    raise SystemExit(1)


# ─── main ───────────────────────────────────────────────────────────────────


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(
        description="Fetch Cochrane Library results via institutional proxy using ego-browser automation.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            Environment:
              COCHRANE_LIBRARY_URL   Base URL of your Cochrane Library endpoint (required)

            Example:
              uv run cochrane_erm_fetch.py \\
                --query "immune checkpoint inhibitors breast cancer" \\
                --out-json cochrane.json --out-bib cochrane.bib --out-log cochrane.log
        """),
    )
    parser.add_argument("--query", required=True, help="Cochrane search query string")
    parser.add_argument("--result-type", default=DEFAULT_RESULT_TYPE, choices=list(RESULT_TYPES.keys()),
                        help=f"Result type to fetch (default: {DEFAULT_RESULT_TYPE})")
    parser.add_argument("--page", type=int, default=1, help="Starting page (default: 1)")
    parser.add_argument("--per-page", type=int, default=DEFAULT_PER_PAGE,
                        help=f"Results per page: 10, 25, 50, 100 (default: {DEFAULT_PER_PAGE})")
    parser.add_argument("--max-pages", type=int, default=DEFAULT_MAX_PAGES,
                        help=f"Max pages to fetch (default: {DEFAULT_MAX_PAGES})")
    parser.add_argument("--include-abstracts", action="store_true",
                        help="Visit each review page to extract the abstract (slower)")
    parser.add_argument("--note", default="round-01;source=cochrane-erm", help="Note for BibTeX entries")
    parser.add_argument("--out-json", required=True, help="Output JSON path")
    parser.add_argument("--out-bib", required=True, help="Output BibTeX path")
    parser.add_argument("--out-log", required=True, help="Output log path")
    args = parser.parse_args()

    # ── check env var ──────────────────────────────────────────────────
    base_url = os.environ.get(ENV_VAR, "").strip()
    if not base_url:
        sys.stderr.write(MISSING_ENV_MSG + "\n")
        raise SystemExit(2)

    # ── build and run JS ───────────────────────────────────────────────
    js = build_js(
        base_url=base_url,
        query=args.query,
        result_type=args.result_type,
        per_page=args.per_page,
        max_pages=args.max_pages,
        include_abstracts=args.include_abstracts,
    )

    sys.stderr.write(f"[cochrane-erm] Searching: query={args.query!r}, type={args.result_type}\n")
    sys.stderr.write(f"[cochrane-erm] Endpoint: {base_url}\n")
    sys.stderr.write(f"[cochrane-erm] Launching ego-browser...\n")

    json_str = run_ego_browser(js)
    data = json.loads(json_str)

    entries = data.get("entries", [])

    # ── write JSON ─────────────────────────────────────────────────────
    out_json = Path(args.out_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(data, indent=2, ensure_ascii=False))

    # ── write BibTeX ───────────────────────────────────────────────────
    bib_entries = []
    for idx, entry in enumerate(entries, start=1):
        bib_entry = build_bib_entry(entry, args.note, idx)
        if bib_entry:
            bib_entries.append(bib_entry)

    out_bib = Path(args.out_bib)
    out_bib.parent.mkdir(parents=True, exist_ok=True)
    out_bib.write_text("\n".join(bib_entries))

    # ── write log ──────────────────────────────────────────────────────
    out_log = Path(args.out_log)
    out_log.parent.mkdir(parents=True, exist_ok=True)
    timestamp = dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "") + "Z"
    log_lines = [
        f"date: {timestamp}",
        f"query: {args.query}",
        f"result_type: {args.result_type} ({RESULT_TYPES.get(args.result_type, '')})",
        f"endpoint: {base_url}",
        f"retrieved: {len(entries)}",
        f"total_pages: {data.get('total_pages', 1)}",
        f"per_page: {args.per_page}",
        f"max_pages: {args.max_pages}",
        f"include_abstracts: {args.include_abstracts}",
        f"complete: {len(entries) > 0}",
        f"method: ego-browser",
    ]
    out_log.write_text("\n".join(log_lines) + "\n")

    sys.stderr.write(
        f"[cochrane-erm] Done: {len(entries)} entries → {out_bib}\n"
    )


if __name__ == "__main__":
    main()
