# Methods audit: pairwise meta-analysis (Stage 06a)

Every methods choice below cites a key in [`methods.bib`](methods.bib), in this folder. Entries are fetched from
PubMed by PMID with `uv run tooling/python/methods_bib.py add`, never typed, and
`uv run tooling/python/methods_bib.py check` compares each one with PubMed again. A test
(`tooling/python/tests/test_silent_failures.py`) fails when code cites a PMID or a key that the bib does not hold.

Audit of 2026-12-29: each row was a script that ran without an error while the result was wrong or was never computed.

| Decision | Where | Source | What the audit found and changed |
|---|---|---|---|
| The effect is intervention vs comparator, and the comparator is named | `02_effect_sizes.R` | — | The first row of each study was taken as the intervention, so the sign of a study's effect depended on row order. Now from `arm_role`, `MA_CONTROL_ARM` or a comparator-like label; otherwise the script stops. |
| One model pools one outcome | `02_effect_sizes.R` | — | All outcomes in the sheet went into one model (response and death pooled together). Now `MA_OUTCOME_ID` selects one; several without it stops the script. |
| REML with Hartung-Knapp intervals; prediction interval reported | `03_models.R`, `ma-publication-quality/assets/r/10_hakn_prediction.R` | [@inthout2014; @inthout2016; @higgins2009] | `hakn = TRUE` is deprecated in meta 8 (`method.random.ci = "HK"`). `10_hakn_prediction.R` called the unexported `update.meta()` and stopped; its prediction intervals were also never written. |
| Small-study test for binary outcomes: Peters, on the 2×2 counts | `08_bias.R` | [@peters2006; @sterne2000] | Peters' test was asked of a `metagen` object, which has no counts: the script stopped whenever there were 10 or more studies. Now run on a `metabin` object built from the counts. |
| Small-study test for SMD: regress on √(1/n1 + 1/n2), not on the SE | `08_bias.R` | [@pustejovsky2019; @zwetsloot2017] | The comment called Egger's test "standard for SMD". The SE of an SMD depends on the SMD, which inflates the false-positive rate. |
| No asymmetry test below 10 studies | `08_bias.R` | [@sterne2011] | With fewer than 10 studies the subtitle was silently empty. It now says the test was not done and why. |
| The three PMIDs in `08_bias.R` | `08_bias.R` | [@sterne2000; @peters2006; @sterne2011] | 10693471, 16461356 and 21952616 belong to unrelated papers (nursing ethics, T-cell signalling, neuronal growth). Replaced by keys. |
| MID is a distance from the null, on the side of benefit | `10_robustness.R` | [@zeng2021] | For a higher-is-better ratio outcome the default MID 0.90 gave P(RR > 0.90) under the label "P(beyond MID)". 0.90 and 1.11 are now the same MID, signed by `MA_LOWER_IS_BETTER`. |
| PET-PEESE is weighted least squares with a t interval | `10_robustness.R` | [@stanley2014] | `rma(method = "FE")` fixes the dispersion at 1: the interval was about a third of the WLS interval on heterogeneous data, and the PET test that chooses PEESE rejected too often. |
| Weakly informative half-normal prior for τ | `10_robustness.R` | [@rover2021] | Unchanged; reference recorded. |
| Funnel axis for SMD and MD is not a log scale | `05_plots.R` | [@sterne2011] | The axis was labelled "Log SMD". |

Audit round 3 (2026-12-29), templates not run in the first round. Tests: `tooling/python/tests/test_round3_pairwise_r.py`.

| Decision | Where | Source | What the audit found and changed |
|---|---|---|---|
| A study with no events in either arm is left out of the risk-ratio model and named | `02_effect_sizes.R` | [@sweeting2004; @cheng2016] | With 0.5 added to every cell, 0/50 vs 0/200 entered the model as RR 3.94. Sweeting 2004 (abstract): results with a constant correction vary widely when arm sizes are imbalanced. Cheng 2016 (abstract): no consensus on such studies; excluding them was less biased when a true effect existed; reporting both is sensible. Leaving them out and writing `tables/excluded_double_zero.csv` is this pipeline's default. |
| Every study in the sheet is in the model or the script stops | `02_effect_sizes.R` | — | A study with SD 0 in both arms has no SMD: `escalc()` returned NA with a warning and `metagen()` pooled the other studies (3 in the sheet, k = 2). The script now stops and names the study. |
| Leave-one-out is run under the primary model (random effects, REML, Hartung-Knapp) | `07_sensitivity.R`, `ma-publication-quality/assets/r/11_influence_diagnostics.R` | [@inthout2014] | `metainf()` pools with the common-effect model unless `pooled = "random"`. With four sparse trials, omitting one gave RR 0.46 (0.21 to 0.99, P = 0.046) where the primary model gives 0.33 (0.001 to 85, P = 0.48). |
| A requested subgroup analysis is fitted or the script stops | `04_subgroups_meta_regression.R` | — | The script looked for the subgroup column in `cont_es` / `bin_es`, which hold only arm data, so it finished without fitting anything even when `extraction.csv` had the column. It now reads the column (`MA_SUBGROUP`) from the extraction sheet, stops when it is missing, empty or differs between arms, and writes `tables/subgroup_<type>.csv`. |
| Subgroups share one τ² when any subgroup has fewer than 5 studies | `04_subgroups_meta_regression.R` | [@borenstein2013] | meta fits a separate τ² per subgroup; a subgroup of one study has none and enters with τ² = 0, so the "random effects" test for subgroup differences is a common-effect test. Six heterogeneous studies in subgroups of 4, 1 and 1: P = 0.00001, against P = 0.39 from the mixed-effects model with one residual τ² (metafor). Borenstein 2013 (abstract only) discusses the choice of model for comparing subgroups; the threshold of 5 is a pipeline setting. |
| The study summary counts studies and participants | `06_tables.R` | — | The script stopped at `gtsave()` (gt was not loaded, and a gtsummary table needs `as_gt()`), so no table was ever written. The table behind it counted distinct (study, n) rows: a study with arms of 50 and 200 counted twice, one with 100 and 100 once, and binary rows had no size because it read `n`, not `total`. Now one row per study and outcome with arms and participants (`tables/study_summary.csv`) and the summary in HTML. |
| The same rule for double-zero trials in the count-based scripts | `10_robustness.R`, `12_meta_regression.R` | [@sweeting2004; @cheng2016] | Both called `escalc()` without `drop00`: 0/50 vs 0/400 entered every robustness analysis and every meta-regression as RR 7.9. Now `drop00 = TRUE`; the trial is named on the console, and `12_meta_regression.R`, which dropped inestimable trials without a word, also names them in the Results snippet. |
