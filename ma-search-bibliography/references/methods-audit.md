# Methods audit: search and deduplication (Stage 02)

Every methods choice below cites a key in [`methods.bib`](methods.bib), in this folder. Entries are fetched from
PubMed by PMID with `uv run tooling/python/methods_bib.py add`, never typed, and
`uv run tooling/python/methods_bib.py check` compares each one with PubMed again. A test
(`tooling/python/tests/test_silent_failures.py`) fails when code cites a PMID or a key that the bib does not hold.

| Decision | Where | Source | What the audit found and changed |
|---|---|---|---|
| Two records are one paper when they share a DOI or a PMID; title and year join the rest only when no identifier conflicts | `scripts/multi_db_dedupe.py` | [@bramer2016] | Each record had one key (`doi or pmid or title`), so a Scopus record with only a DOI and a PubMed record with only a PMID stayed two records, and `https://dx.doi.org/` or `doi:` prefixes made the same DOI differ. Duplicates inflate the PRISMA counts and are screened twice. The kept copy now carries both identifiers. |
| Search reporting | Stage 02 audit | [@rethlefsen2021] | Unchanged; reference recorded. |
