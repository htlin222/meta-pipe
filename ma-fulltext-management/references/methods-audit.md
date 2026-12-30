# Methods audit: full-text retrieval (Stage 04)

This module has no `methods.bib` yet: every row below is a software fault with no methods choice behind it
(source "—"). When a row needs a source, create `methods.bib` here with
`uv run tooling/python/methods_bib.py add ma-fulltext-management/references/methods.bib key=PMID` (entries are
fetched from PubMed, never typed) and cite it as in the other modules' audits.

Audit of 2026-12-29 (round 4): each row was a script that ran without an error while the result was wrong, was
never computed, or a check passed on input it should have refused. Tests:
`tooling/python/tests/test_round4_extraction_retrieval.py`.

| Decision | Where | Source | What the audit found and changed |
|---|---|---|---|
| A download is a retrieved full text only if its bytes are a PDF (`%PDF-` within the first 1024 bytes) | `scripts/download_oa_pdfs.py` | — | The bytes were checked only when the URL did not end in `.pdf` and the Content-Type did not contain "pdf". A login or "access denied" page served with status 200 from a `.pdf` URL, or labelled `application/pdf`, was written to `<record>.pdf`, logged `SUCCESS` and counted: in the fixture, 4 URLs of which 2 served HTML gave "Success: 3, Failed: 0", 4 files and exit 0 (one HTML file was already on disk and skipped as existing). The bytes now decide; nothing is saved for a page, the log says what came back, the script exits 1, and `--skip-existing` moves an existing non-PDF aside (`.not-a-pdf`) and downloads again. `tooling/python/validate_pdfs.py` still checks the folder afterwards. |
| A PDF on disk is a retrieved full text only if it yields at least `--min-text-chars` characters of text (default 500, a pipeline setting) | `tooling/python/validate_pdfs.py` | — | (Round 5, test `tooling/python/tests/test_round5_search_retrieval.py`.) The docstring said a file counts only if it "yields extractable text" and the option was accepted, but the file was never opened: a scanned image of 18 kB and a one-line cookie-wall page saved as a PDF were `retrieved_pdf` and counted as assessable. The text is now extracted and counted; such a file is kept on disk (OCR can rescue it), the row's `access_notes` says why it is not usable, and the record falls back to `abstract_only`, `registry_only` or `unavailable`. |
