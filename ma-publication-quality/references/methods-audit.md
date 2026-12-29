# Methods audit: publication quality (Stage 09)

Every methods choice below cites a key in [`methods.bib`](methods.bib), in this folder. Entries are fetched from
PubMed by PMID with `uv run tooling/python/methods_bib.py add`, never typed, and
`uv run tooling/python/methods_bib.py check` compares each one with PubMed again. A test
(`tooling/python/tests/test_silent_failures.py`) fails when code cites a PMID or a key that the bib does not hold.

| Decision | Where | Source | What the audit found and changed |
|---|---|---|---|
| Hartung-Knapp intervals and a prediction interval for every random-effects result | `assets/r/10_hakn_prediction.R` | [@inthout2014; @inthout2016; @higgins2009] | The script called `update.meta()`, which meta does not export, and stopped. Its prediction-interval step used a `predict()` method that does not exist, inside a `tryCatch` that returned nothing, so `prediction_intervals.csv` was never written. |
| Leave-one-out under the primary model (random effects, REML, Hartung-Knapp); every step drawn or recorded as failed | `assets/r/11_influence_diagnostics.R` | [@inthout2014] | Round 3. `metainf()` pooled with the common-effect model. The leave-one-out figure was drawn with `plot()`, which has no method for the object: the error was swallowed by `try()` and `influence_*.png` was never written. A failed `metainf()` left only a heading in `influence_summary.txt`. Now `forest()`, `pooled = "random"`, and a failed step is listed under FAILED and stops the script. Test: `tooling/python/tests/test_round3_pairwise_r.py`. |
