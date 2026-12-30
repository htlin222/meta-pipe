---
name: ma-search-bibliography
description: Conduct literature searches for meta-analysis using Python with uv, query PubMed and other databases, deduplicate results, and store round-based bibliographies with notes. Use when building or updating the evidence corpus.
---

# Ma Search Bibliography

## Overview

Run reproducible database searches, capture the search strategy, and produce versioned `.bib` files.

## Inputs

- `01_protocol/search-plan.md`
- `01_protocol/pico.yaml`

## Outputs

- `02_search/round-01/queries.txt`
- `02_search/round-01/results.bib`
- `02_search/round-01/dedupe.bib`
- `02_search/round-01/log.md`

## Workflow

0. **Preflight the API keys before anything else** (a delegated or new session does not inherit
   another session's `.env`):
   `uv run tooling/python/import_keys_csv.py status --require PUBMED_API_KEY,SCOPUS_API_KEY`
   prints names and statuses only, and exits 3 with the fix (import the key sheet in *this* session,
   see `.claude/skills/api-keys/SKILL.md`) when one is missing. `run_multi_db_search.py` runs the same
   check for the databases you select and stops before searching.
1. Translate PICO terms into database-specific queries and save them in `queries.txt`.
   - Read from `01_protocol/pico.yaml`: `scripts/build_queries.py --pico` accepts each PICO element as a
     plain string, a list of strings, or a mapping with `description` / `name` / `terms` (outcomes as a
     string, a list, or `primary` / `secondary`), so Stage 01 output feeds it directly
   - An item of a YAML list is one term and keeps its commas (`Receptor, ErbB-2[mh]`); a plain string is split
     on `;`, `|` and `,`. `comparator`, `interventions` and `outcome` are read like `comparison`,
     `intervention` and `outcomes`. The header of `queries.txt` lists the concepts combined with AND and those
     not in the query. The script stops when an element is filled in but gives no term, or when it holds
     a sentence instead of search terms (a description of more than 4 words, a pipeline setting, or one that
     leaves an unpaired bracket or quote when split on its commas): a sentence is searched as one exact
     phrase and finds nothing. Keep the sentence as `description:` and list the terms under `terms: [...]`;
     `expand_terms.py` reads `pico.yaml` the same way
   - Write to `02_search/round-01/queries.txt`
2. Initialize Python tooling with uv in `tooling/python/` using `uv init` and `uv add` dependencies.
3. Run search scripts with `uv run` from `tooling/python/` (avoid direct `python3` calls).
   - Use `scripts/pubmed_fetch.py`. NCBI Bookshelf records are exported as `@book`; a PMID that esearch
     counts but efetch never returns is retried by ID, then logged as `unretrievable_ids` (with
     `esearch_count`) instead of aborting the search. `--strict` restores the hard failure.
   - Use `scripts/scopus_fetch.py` for Scopus API. Each page retries timeouts, dropped connections, 429
     and 5xx with exponential backoff (`--timeout 90 --retries 4 --backoff 5`). If a page still fails, the
     records fetched so far, `scopus.log` with `complete: False`, `error` and `next_start` are written and
     the script exits non-zero; rerun later or with a smaller `--count`.
     Each record keeps its Scopus `eid`. A placeholder entry (`{"error": ...}`), a titleless record or a
     record repeated across pages is not exported and makes the search incomplete (`unusable_records`,
     `repeated_records` in `scopus.log`). Any search that is not complete exits non-zero after writing its files.
4. Use `uv tool` for any one-off CLI utilities (do not install them globally).
5. **Always search PubMed + Scopus as the mandatory minimum** (the pipeline minimum). Optionally extend to Embase and Cochrane if defined in the protocol.
6. Export results to `.bib` and record the run date, database, and query hash in `log.md`.
   - Use `scripts/pubmed_fetch.py` (L54-103: build_bib_entry function)
   - Write to `02_search/round-01/results.bib`
   - Write metadata to `02_search/round-01/log.md`
7. Deduplicate by DOI, PMID, and title, then save `dedupe.bib`.
   - Use `scripts/dedupe_bib.py`
   - Write to `02_search/round-01/dedupe.bib`
8. If running updates, increment the round folder name and record deltas.
9. **Generate PRISMA flowchart** after search completion using `generate_prisma_flowchart.R` (see below).
   - Use `scripts/generate_prisma_flowchart.R`
   - Output: `02_search/prisma-flow.png` (300 DPI minimum)

## PubMed Implementation Notes

- Use `scripts/pubmed_fetch.py` for the default PubMed pipeline with `uv run`.
- Set an email and API key, respect rate limits, and use history for batch retrieval.
- See `references/pubmed-eutils.md` for a compact tutorial and API notes.
- Read API keys from `.env` in the project root.

## Manually Searched Databases (CINAHL, CENTRAL)

Optional sources a person searches in the browser. CENTRAL adds trial records from Embase, CINAHL and
registries; CINAHL helps for nursing, symptom, quality-of-life and rehabilitation questions.
`cochrane_fetch.py` returns Cochrane *reviews*, not CENTRAL trial records.

**Check the licence before any AI step.** Read on 2026-12-15:
[EBSCO](https://legal.ebsco.com/license-agreement) bars using AI tools "with any of the content", and the
[Cochrane Library](https://www.cochranelibrary.com/help/permissions#AI-permissions) bars automated access
and AI processing without Cochrane's explicit permission. Your institution's contract may differ: ask your
library. Permission given to one institution does not cover other users of this pipeline. So:

- By default a person runs the search and the export. `cochrane_erm_fetch.py` automates the Cochrane Library
  site, so use it only if you have Cochrane's permission for automated access. Its records are not marked
  `ai_use`, so the AI-processing permission must also be in place before screening them with an LLM.
- Records are imported as `ai_use = restricted` unless you pass `--ai-use allowed --ai-permission "<who, when>"`.
  `ai_screen.py` never sends restricted records to the LLM; people fill in their reviewer columns. An agent
  must not read them either.
- If PubMed or Scopus returned the same record, dedupe keeps that copy, which is not restricted.

1. Write the exact query under `[cinahl]` or `[central]` in the round's `queries.txt` (run
   `build_queries.py` first if the file does not exist).
2. Search one database at a time. On EBSCOhost turn off "Apply equivalent subjects" and autocorrect, so the
   search can be repeated. Note the hit count and the date.
3. Export all hits as BibTeX (EBSCOhost) or RIS (Cochrane Library), then import:

   ```bash
   uv run --project tooling/python ma-search-bibliography/scripts/import_export.py \
     --root projects/<name> --round round-01 --source cinahl \
     --in-file cinahl_export.bib --search-date YYYY-MM-DD --expected <hit count>
   ```

4. Run `run_multi_db_search.py` with `--manual-source cinahl` (repeatable) to audit, merge and count it with
   the API databases.

The import is deterministic: no network, LLM or clock, and the same export gives byte-identical files
whatever its record order. It stops if the record count differs from `--expected`, a record does not parse,
has no title or is repeated, or the round already holds a different import.

EBSCOhost BibTeX has no DOI or PMID and cuts abstracts at 999 characters. The importer drops the cut
abstracts so `enrich_abstracts.py` can look for the full ones, and `multi_db_dedupe.py` matches these records
by title (five words or more) and year (within one). Titles with several candidates are kept and listed in
`dedupe.log` as `ambiguous_title_matches`; check those by hand.

## Abstract Enrichment (run this before Stage 03 screening)

`dedupe.bib` carries **titles only** — `pubmed_fetch.py` does not write an `abstract`
field. Screening on titles alone cannot apply population, design or outcome-reporting
criteria, so back-fill abstracts first:

```bash
uv run --project tooling/python ma-search-bibliography/scripts/enrich_abstracts.py \
  --in-bib  projects/<name>/02_search/round-XX/dedupe.bib \
  --out-csv projects/<name>/03_screening/enriched.csv \
  --min-coverage 0.85 --workers 16
```

### ⚠️ `--project tooling/python` is required

Without it, `uv` resolves a **different environment** and the script aborts with
`ERROR: bibtexparser not installed` **even though the dependency is present** in
`tooling/python`. The error names the wrong cause, so this costs an hour if you take it at
face value. `--with 'bibtexparser<2' --with requests` also works but pins versions by hand;
`--project tooling/python` is the correct form.

### Behaviour

- Sources are tried in order: **PubMed efetch → DOI→PMID → CrossRef → OpenAlex**.
- `--workers N` (default 16) parallelises the per-record HTTP phases. They are
  network-bound; serially they run at roughly **8 lookups/min**, so ~1,000 DOIs takes ~2h.
- `--min-coverage F` exits non-zero if coverage falls below F. **The CSV is still written**,
  so a failed gate is a signal to act on, not a lost run.
- Records with no abstract anywhere get `abstract_source = unavailable`. They must stay in
  the corpus: a missing abstract is a _retrieval_ limitation, not an eligibility judgement,
  so such records screen to **unclear → advance to full text**, never to exclude.
- **OpenAlex is unauthenticated and IP-rate-limited.** It returns
  `HTTP 429 "Insufficient budget ... shared by everyone on your network's IP address"`
  once the shared daily budget is spent, and then fills nothing. Treat its contribution as
  best-effort.

## Resources

### Python Scripts (Search & Deduplication)

- `scripts/pubmed_fetch.py` fetches PubMed records and writes BibTeX.
- `scripts/dedupe_bib.py` removes duplicate records based on DOI, PMID, or title.
- `scripts/enrich_abstracts.py` back-fills abstracts (PubMed → DOI→PMID → CrossRef → OpenAlex); **must be run with `uv run --project tooling/python`** (see above).
- `scripts/build_queries.py` builds multi-DB queries from `pico.yaml`.
- `scripts/mesh_expand.py` expands terms via the MeSH RDF lookup service.
- `scripts/expand_terms.py` expands PICO terms using MeSH and optional Emtree synonyms.
- `scripts/run_multi_db_search.py` runs multi-DB search, merge, and counts.
- `scripts/multi_db_dedupe.py` merges and deduplicates multiple BibTeX files.
- `scripts/db_counts.py` summarizes per-database counts for PRISMA.
- `scripts/search_report.py` generates a per-database query + count report.
- `scripts/search_audit.py` generates a JSON audit with query hashes and parameters.
- `scripts/scopus_fetch.py` fetches Scopus Search API results.
- `scripts/embase_fetch.py` fetches Embase Search API results.
- `scripts/cochrane_fetch.py` fetches Cochrane ReviewDB API results (reviews, not CENTRAL; public API; requires OAuth token or Basic auth).
- `scripts/cochrane_erm_fetch.py` fetches Cochrane Library results via institutional proxy using ego-browser automation. Requires `COCHRANE_LIBRARY_URL` in `.env`. No API key needed — access is IP-authenticated through your institution's proxy. Produces the same JSON/BibTeX/log outputs as `cochrane_fetch.py`, so it's a drop-in replacement. Use `--include-abstracts` to visit each review page and extract abstracts for screening.
- `scripts/import_export.py` imports hand-exported CINAHL / CENTRAL files (`.bib`, `.ris`) into a round.
- `scripts/ctgov_fetch.py` fetches ClinicalTrials.gov API v2 records (public, no API key; usable as a credential-free second source for the PRISMA ≥2-source requirement).
- `scripts/bib_subset_by_ids.py` extracts a BibTeX subset from CSV record IDs.
- `scripts/zotero_fetch.py` fetches records from a Zotero collection.
- `scripts/zotero_sync.py` syncs a `.bib` file back to a Zotero collection.
- `scripts/env_utils.py` loads `.env` credentials.

### R Scripts (PRISMA Flowchart)

- `scripts/generate_prisma_flowchart.R` generates PRISMA 2020 compliant flow diagrams in PNG/PDF/SVG/HTML formats.

### Reference Documentation

- `references/pubmed-eutils.md` summarizes the E-utilities workflow.
- `references/database-auth.md` summarizes authentication per database.
- `references/emtree-synonyms-template.csv` provides a template for Emtree synonyms.
- `references/prisma-flowchart-guide.md` provides complete PRISMA 2020 flowchart generation guide.

## Notes

- Keep all rounds. Do not overwrite prior `.bib` files.
- Add a short note in each `.bib` entry for the round (example: `note = {round-01}` ).

## PRISMA Flowchart Generation

**Preferred: computed-layout generator** `scripts/prisma2020_flow.R` (grid only, no hand placement).
Write a YAML spec of the counts (template in the script header; example:
`projects/tdxd-neoadjuvant-bc/06_analysis/prisma_spec.yaml`), then:

```bash
Rscript ma-search-bibliography/scripts/prisma2020_flow.R 06_analysis/prisma_spec.yaml 06_analysis/figures/prisma_flow
```

It sizes every box to its wrapped text, searches column widths that avoid wrapping, anchors arrows on
box edges, checks the arithmetic (exit 2 if counts do not add up) and writes `prisma_flow_qc.md`.

**Figure polish loop (always)**: open the PNG, compare it with published PRISMA 2020 diagrams, fix the
spec (wording, `font_size`, `col_weights`) and re-render until the QC checklist passes, then run the
independent figure review (`ma-publication-quality/references/figure-review-protocol.md`).

### Legacy generator

**Purpose**: Generate publication-quality PRISMA 2020 flow diagrams automatically.

**When**: After completing database searches and deduplication.

**Command**:

```bash
cd ma-search-bibliography/scripts

Rscript generate_prisma_flowchart.R \
  DB_RECORDS \
  SCREENED \
  EXCLUDED \
  FULLTEXT \
  INCLUDED \
  [PARTICIPANTS] \
  [OUTPUT_DIR]
```

**Example** (after search completion, before screening):

```bash
# Count database records
DB_RECORDS=$(wc -l < ../../projects/<project-name>/02_search/round-01/dedupe.bib | xargs)

# Generate initial flowchart (screening numbers TBD)
Rscript generate_prisma_flowchart.R $DB_RECORDS 0 0 0 0 NA ../../projects/<project-name>/figures/
```

**Outputs**:

- `prisma_flowchart.png` (300 DPI, for manuscript)
- `prisma_flowchart.pdf` (vector, for publication)
- `prisma_flowchart.svg` (scalable, for presentations)
- `prisma_flowchart_interactive.html` (interactive, for supplementary materials)

**Time**: 30 seconds to 2 minutes

**See**: `references/prisma-flowchart-guide.md` for complete documentation

## Validation

- Confirm query coverage matches the protocol scope.
- Verify dedupe retains the best metadata per record.
- **Generate PRISMA flowchart** to visualize search results and verify counts.

## Pipeline Navigation

| Step | Skill                   | Stage                       |
| ---- | ----------------------- | --------------------------- |
| Prev | `/ma-topic-intake`      | 01 Protocol & PICO          |
| Next | `/ma-screening-quality` | 03 Screening & Quality      |
| All  | `/ma-end-to-end`        | Full pipeline orchestration |

## Methods sources

`references/methods-audit.md` maps each methods choice in this module to its source in `references/methods.bib` (entries fetched from PubMed with `tooling/python/methods_bib.py`).
