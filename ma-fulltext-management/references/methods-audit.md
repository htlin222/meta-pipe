# Methods audit: full-text retrieval (Stage 04)

Every methods choice below cites a key in [`methods.bib`](methods.bib), in this folder. Entries are fetched from
PubMed by PMID with `uv run tooling/python/methods_bib.py add`, never typed, and
`uv run tooling/python/methods_bib.py check` compares each one with PubMed again. Rows whose source is "—" are
software faults with no methods choice behind them; the bib is empty until a row needs a source.

Audit of 2026-12-29 (round 4): each row was a script that ran without an error while the result was wrong, was
never computed, or a check passed on input it should have refused. Tests:
`tooling/python/tests/test_round4_extraction_retrieval.py`.

| Decision | Where | Source | What the audit found and changed |
|---|---|---|---|
| A download is a retrieved full text only if its bytes are a PDF (`%PDF-` within the first 1024 bytes) | `scripts/download_oa_pdfs.py` | — | The bytes were checked only when the URL did not end in `.pdf` and the Content-Type did not contain "pdf". A login or "access denied" page served with status 200 from a `.pdf` URL, or labelled `application/pdf`, was written to `<record>.pdf`, logged `SUCCESS` and counted: in the fixture, 4 URLs of which 2 served HTML gave "Success: 3, Failed: 0", 4 files and exit 0 (one HTML file was already on disk and skipped as existing). The bytes now decide; nothing is saved for a page, the log says what came back, the script exits 1, and `--skip-existing` moves an existing non-PDF aside (`.not-a-pdf`) and downloads again. `tooling/python/validate_pdfs.py` still checks the folder afterwards. |
