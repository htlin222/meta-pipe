# Methods audit: diagnostic test accuracy (Stage 06c)

Every methods choice below cites a key in [`methods.bib`](methods.bib), in this folder. Entries are fetched from
PubMed by PMID with `uv run tooling/python/methods_bib.py add`, never typed, and
`uv run tooling/python/methods_bib.py check` compares each one with PubMed again. Rows whose source is "—" are
software faults with no methods choice behind them.

Audit of 2026-12-29 (round 3): each row was a script that ran without an error while the result was wrong, was
never computed, or a check did not block. Tests: `tooling/python/tests/test_round3_extraction_dta.py`.

| Decision | Where | Source | What the audit found and changed |
|---|---|---|---|
| Sensitivity and specificity are pooled jointly with a bivariate random-effects model; the within-study likelihood is exact binomial | `dta_01_bivariate.R` | [@reitsma2005; @chu2006] | Unchanged; references recorded. Of [@chu2006], a letter without an abstract, only the title was read. |
| A singular (boundary) fit of the bivariate GLMM is a converged fit and is kept; the normal approximation is used only when the GLMM errors, does not converge or has no finite estimate, and the output says so | `dta_01_bivariate.R` | [@takwoingi2017] | Any lme4 message, including "boundary (singular) fit", sent the test to the Reitsma normal approximation, where mada adds 0.5 to every cell of every study as soon as one cell is zero. Six sparse studies with 87 of 89 true positives were reported as sensitivity 0.945 (0.875 to 0.977); the exact model gives 0.978 (0.915 to 0.994). The Methods paragraph mentioned the fallback only as a possibility and never the correction. Now the singular fit is kept and labelled; a real fallback writes its reason and the correction to `dta_pooled_<tag>.csv` (`fallback_reason`, `continuity_correction`), the report and the Methods paragraph, per test. [@takwoingi2017] (full text read): the correlation is often estimated as +1 or -1 and a variance truncated at zero with few studies, and a continuity correction biases accuracy downward. The "no finite estimate" rule (a cell that is zero in every study) is a pipeline setting. |
