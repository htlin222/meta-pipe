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
| The validator checks every critical field the data dictionary lists, and events never exceed participants | `tooling/python/validate_extraction.py`, `tooling/python/extraction_utils.py` | — | Only a `### Critical Fields` heading was read. The shipped template (`templates/prognostic_factor.md`) uses `##`, so its 11 critical fields shrank to `study_id` and a sheet with three of them blank printed "All checks passed"; a `--data-dict` path that did not exist did the same. Both heading levels are read now, a named dictionary that is missing or lists no critical field stops the run, and `<x>_n` > `<x>_total` or `events_<g>` > `n_<g>` is an issue (60 events among 50 passed before). |
| One row per study, treatment, outcome and time goes into a window; a second row with the same key is an input error | `scripts/select_timepoints.py` | — | Two arms of a trial given the same treatment label (two doses mapped to one node), or one arm entered twice, lost every row but the first: 3 rows in, 2 arms out, exit 0 even with `--strict`, nothing in the report. The script now lists the lines and exits 2 before writing anything. Whether to combine the arms is the reviewer's decision, so the script does not do it. |

Audit of 2026-12-29 (round 4). Tests: `tooling/python/tests/test_round4_extraction_retrieval.py`.

| Decision | Where | Source | What the audit found and changed |
|---|---|---|---|
| A retrieved full text that cannot be read is a failure of that record, not a trial without a full text | `tooling/python/assess_rob2.py`, `tooling/python/extract_arms_llm.py` | — | Every PDF text-extraction failure was swallowed: an HTML page saved as `.pdf`, a corrupt file or a scan with no text layer was written as "No full text retrieved" (`overall = not_assessable`) or "no source text available", and both scripts exited 0. The row now names the file and the reason (`overall = error` / `extraction error: ...`) and the run exits 1 after writing the CSV. |
| The outcome assessed and the treatment nodes are the project's own, from the command line or `01_protocol/pico.yaml`; without them the run stops | `tooling/python/assess_rob2.py`, `tooling/python/extract_arms_llm.py`, `tooling/python/protocol_plan.py` | — | Both prompts were written for one project: RoB 2 was assessed "for the outcome pathological complete response" in "neoadjuvant anti-HER2 trials" and `outcome_assessed` was always `pCR`; arms were mapped to ten HER2 regimen nodes (N1 to N10), which not even the repository's own HER2 example project uses. A review of any other question got a complete-looking table for the wrong outcome. The outcome now comes from `--outcome` or the single `outcomes.primary`, the nodes from `--nodes-file` or `analysis_plan.nodes` (`--no-nodes` for pairwise); a node the model names that the project does not have is left blank and named; arm rows carry an `outcome` column. The event columns keep the names `pcr_events`, `pcr_pct`, `pcr_definition` (other scripts read them). |

