# Methods audit: data extraction and risk of bias (Stage 05)

Every methods choice below cites a key in [`methods.bib`](methods.bib), in this folder. Entries are fetched from
PubMed by PMID with `uv run tooling/python/methods_bib.py add`, never typed, and
`uv run tooling/python/methods_bib.py check` compares each one with PubMed again. Rows whose source is "—" are
software faults with no methods choice behind them.

Audit of 2026-12-29 (round 3): each row was a script that ran without an error while the result was wrong, was
never computed, or a check passed on input it should have refused. Tests:
`tooling/python/tests/test_round3_extraction_dta.py`.

| Decision | Where | Source | What the audit found and changed |
|---|---|---|---|
| The RoB 2 overall judgement is derived from the five domain judgements: Low only when all are Low, High when any is High, otherwise Some concerns; several Some concerns may be raised to High, and nothing lowers it | `tooling/python/assess_rob2.py` | [@sterne2019] | The model's "overall" cell was copied as written: Low with a High domain, Low with a domain missing, and an answer with no JSON became a blank row that looked assessed. The overall cell is now derived, a missing or unreadable domain makes the row `overall = error`, and the script exits 1 after writing when any row is an error. Only the abstract of the source was read in this audit (the full text was not reachable); the rule is the one this script's prompt already stated. |
| A cell is copied from the source or it is blank: a count is a non-negative whole number no larger than the arm, a percentage lies in 0-100 | `tooling/python/extract_arms_llm.py` | — | `pcr_events` of "not reported", 22.5 (a percentage multiplied out) or 60 among 50 patients was written as given and labelled `reported_count`. Such a cell is now left blank and named in `extraction_notes`; a report that errored or returned no arms makes the script exit 1 after the file is written. |
