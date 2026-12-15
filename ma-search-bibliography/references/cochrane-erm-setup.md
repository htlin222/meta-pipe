# Cochrane Library — Institutional Proxy (ERM) Integration

## When to use this

Use `cochrane_erm_fetch.py` when you access the Cochrane Library through an
institutional proxy or ERM (Electronic Resource Management) gateway — i.e.,
you **do not** have a Cochrane ReviewDB API token, but you **do** have
web access through your institution (university, hospital, research centre).

If you have a Cochrane ReviewDB API token (OAuth or Basic auth), use
`cochrane_fetch.py` instead — it's faster and doesn't need a browser.

> **Permission needed.** Cochrane's [AI permissions](https://www.cochranelibrary.com/help/permissions#AI-permissions)
> (read 2026-12-15) bar automated access and AI processing without its explicit permission. Institutional login
> alone does not grant that; check with your library first. Without it, export by hand and use `import_export.py`
> (see "Manually Searched Databases" in [SKILL.md](../SKILL.md)).

## Setup

### 1. Find your Cochrane Library URL

This is the URL you normally type into your browser to reach the Cochrane
Library through your institution. Common patterns:

| Access method              | URL pattern                                          |
| -------------------------- | ---------------------------------------------------- |
| Institutional proxy (ERM)  | `https://www-cochranelibrary-com.your-inst.org:8443` |
| VPN / IP-authenticated     | `https://www.cochranelibrary.com`                    |
| OpenAthens / SAML          | (the URL after authentication completes)             |

**How to find it**: Open the Cochrane Library in your browser. Copy the URL
from the address bar once you can see the search page. Remove any path or
query string after the domain/port.

### 2. Add to `.env`

```bash
echo 'COCHRANE_LIBRARY_URL=https://www-cochranelibrary-com.your-inst.org:8443' >> .env
```

### 3. Install ego-browser

```bash
# macOS
brew install ego-browser

# Or see the ego-browser skill for other platforms
```

The script calls `ego-browser nodejs` to automate the web interface.

## Usage

### Standalone

```bash
uv run ma-search-bibliography/scripts/cochrane_erm_fetch.py \
  --query "immune checkpoint inhibitors breast cancer" \
  --out-json projects/myproject/02_search/round-01/cochrane.json \
  --out-bib  projects/myproject/02_search/round-01/cochrane.bib \
  --out-log  projects/myproject/02_search/round-01/cochrane.log
```

### With the multi-DB search pipeline

```bash
uv run ma-search-bibliography/scripts/run_multi_db_search.py \
  --root projects/myproject \
  --email you@example.com \
  --cochrane-erm \
  --cochrane-abstracts
```

`--cochrane-erm` switches from `cochrane_fetch.py` (API) to
`cochrane_erm_fetch.py` (browser). `--cochrane-abstracts` additionally
visits each review page to extract the abstract text for screening.

## What the script does

1. Reads `COCHRANE_LIBRARY_URL` from `.env`.
2. Constructs a search URL with the query and Liferay portlet parameters.
3. Uses `ego-browser nodejs` to:
   - Navigate to the search results page (100 results per page).
   - Extract all result items from the DOM deterministically:
     - Cochrane ID (e.g., CD013448)
     - Title
     - Authors
     - Publication date
     - DOI
     - Review type (Intervention, Review, Protocol, etc.)
   - Paginate through all result pages (up to `--max-pages`).
   - Optionally visit each review page to extract the abstract.
4. Writes JSON, BibTeX, and log files compatible with the rest of the pipeline.

## Result types

| Flag value              | Cochrane content                          |
| ----------------------- | ----------------------------------------- |
| `review` (default)      | Cochrane Database of Systematic Reviews   |
| `protocol`              | Cochrane Protocols                        |
| `central`               | CENTRAL (trials register)                 |
| `editorial`             | Editorials                                |
| `specialcollections`    | Special Collections                       |
| `cca`                   | Clinical Answers                          |

For meta-analysis screening, use `review` (default) to find existing
systematic reviews on your topic, or `central` to search the trials
register.

## Why not just use the API?

The Cochrane ReviewDB API (`api.cochrane.org/reviews`) requires an OAuth
token or Basic auth credentials that are not freely available. Many
institutions provide web access through a proxy but do not distribute API
credentials. This script bridges that gap by automating the web interface
that the user already has access to.

## Security notes

- The institutional endpoint URL is **never** committed to the repository.
- It lives only in `.env` (git-ignored).
- The script never sends credentials to the repo or any third party.
- ego-browser uses the user's own browser profile, so existing sessions
  (OpenAthens, SAML, VPN) work transparently.

## Troubleshooting

| Problem                          | Fix                                             |
| -------------------------------- | ----------------------------------------------- |
| `COCHRANE_LIBRARY_URL not set`   | Add it to `.env` (see Setup above)              |
| `ego-browser: command not found` | Install ego-browser (see ego-browser skill)     |
| Blank results                    | Check that your browser has Cochrane access     |
| Stale session                    | Open Cochrane in your browser, log in, retry    |
| SSL certificate errors           | Your proxy may use a self-signed cert; ego-browser trusts the system keychain |
