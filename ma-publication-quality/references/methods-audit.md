# Methods audit: publication quality (Stage 09)

Every methods choice below cites a key in [`methods.bib`](methods.bib), in this folder. Entries are fetched from
PubMed by PMID with `uv run tooling/python/methods_bib.py add`, never typed, and
`uv run tooling/python/methods_bib.py check` compares each one with PubMed again. A test
(`tooling/python/tests/test_silent_failures.py`) fails when code cites a PMID or a key that the bib does not hold.

| Decision | Where | Source | What the audit found and changed |
|---|---|---|---|
| Hartung-Knapp intervals and a prediction interval for every random-effects result | `assets/r/10_hakn_prediction.R` | [@inthout2014; @inthout2016; @higgins2009] | The script called `update.meta()`, which meta does not export, and stopped. Its prediction-interval step used a `predict()` method that does not exist, inside a `tryCatch` that returned nothing, so `prediction_intervals.csv` was never written. |
| I² and P values are compared with the words around them however they are written | `scripts/claim_audit.py` | — | Only the exact spelling `I²=82%` was compared: "low heterogeneity (I² = 82.5%)" and `*I*^2^ = 82%` raised no mismatch; `*p* = 0.04` was not a P value. The I² bands (50%, 75%) are unchanged pipeline settings. |
| A number in the Abstract that is not in the Results is an issue | `scripts/claim_audit.py`, `ma-end-to-end/scripts/publication_readiness_score.py` | — | Abstract HR 0.50 against Results HR 0.65 was listed under "Numeric Consistency" while the summary said "Total Issues: 0", and the readiness score gave 15/15. The score also never matched the audit's `*_MISMATCH` types. |
