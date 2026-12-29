# Methods audit: network meta-analysis (Stage 06b)

Every methods choice below cites a key in [`methods.bib`](methods.bib), in this folder. Entries are fetched from
PubMed by PMID with `uv run tooling/python/methods_bib.py add`, never typed, and
`uv run tooling/python/methods_bib.py check` compares each one with PubMed again. A test
(`tooling/python/tests/test_silent_failures.py`) fails when code cites a PMID or a key that the bib does not hold.

Audit of 2026-12-29. `nma_04_models.R` stopped at its first gemtc call, and `nma_05` to `nma_13` all source it, so until this audit none of them had run to the end on any data. The rows below were found by running the chain on netmeta's `smokingcessation` and `Senn2013` data.

| Decision | Where | Source | What the audit found and changed |
|---|---|---|---|
| gemtc relative-effect data: a baseline row per study; in multi-arm trials it carries the baseline-arm SE, (v_ab + v_ac − v_bc)/2 | `nma_04_models.R` | [@franchini2012; @vanvalkenhoef2012; @dias2013] | Only `treat1` rows were passed: gemtc dropped every study as "one-arm" and stopped. |
| Convergence: R-hat and effective sample size from the chains | `nma_04_models.R` | [@vanvalkenhoef2012] | `effectiveSize()` was given the fit object and stopped. |
| Fixed vs random effects by DIC; a difference under 3 does not choose | `nma_04_models.R` | [@spiegelhalter2002; @dias2013] | `summary()$DIC` is a vector of four numbers; `if (dic_re < dic_fe)` stopped. |
| Informative priors for τ² come from the published table, by outcome and comparison type | `nma_04_models.R`, `nma-r-guide.md`, `nma-package-comparison.md` | [@turner2015; @turner2012; @rhodes2015] | LN(−3.95, 1.79²) was labelled all-cause mortality, pharma vs placebo (it is cause-specific mortality, pharma vs pharma); LN(−2.56, 1.74²) was labelled subjective outcomes (it is the general distribution); two table rows match nothing in the source. The `mtc.hy.prior()` call also lacked its first argument. |
| Global inconsistency is the between-designs Q | `nma_05_inconsistency.R` | [@krahn2013; @higgins2012] | The within-designs row (heterogeneity) was read as between-designs, so the inconsistency verdict came from the wrong test. Rows are now read by name. |
| Local inconsistency: direct vs indirect by back-calculation | `nma_05_inconsistency.R`, `nma_13_transitivity_tests.R` | [@konig2013; @dias2010] | `as.data.frame(netsplit())` does not exist: both scripts stopped before flagging any comparison. |
| A non-significant inconsistency test is not evidence of transitivity | `nma_05`, `nma_13` | [@veroniki2013; @song2012; @salanti2012; @altman1995; @dias2013inconsistency] | Output said "Transitivity assumption appears supported by evidence". Reworded. |
| Forest labels follow the direction of benefit | `nma_06_forest_plots.R` | — | "Favours treatment" was always on the right, which is wrong when lower is better. The per-comparison loop saved the same whole-network plot under each treatment's file name; it now draws the direct evidence for each pair. |
| Rankogram from the rank-probability matrix | `nma_07_ranking.R` | [@salanti2011] | The reshaping step stopped on gemtc's classed matrix. |
| Comparison-adjusted funnel: treatments ordered, direction stated | `nma_08_funnel.R` | [@chaimani2013; @chaimani2012] | `order` was given P-score values instead of an ordering: the script stopped. |
| P-score is the mean certainty of being better than the others | `nma_10_tables.R` | [@rucker2015; @salanti2011] | Table footnote said "probability of being the best treatment". |
| CNMA: additivity test and interaction model | `nma_11_cnma.R` | [@rucker2020] | `C.matrix = "full"` is not an option; the error was caught and reported as "insufficient studies", and the Q fields it read do not exist in netmeta 3, so neither test ever ran. With no placebo-like name in the data, the most common single treatment was declared inactive, which fixes an active drug's effect at zero; the model is now fitted without an inactive treatment unless `NMA_CNMA_INACTIVE` names one. |
| JAGS detection | `nma_01_setup.R` | — | `.jags.version()` does not exist: "JAGS not found" on machines that have it. |
| A failed check makes the outputs not valid | `scripts/validate_nma_outputs.py` | [@nikolakopoulou2020; @brignardello2018] | Without `--strict` the report said "valid for publication" above a list of failed checks. |

Audit of 2026-12-29, second round (issues 78, 81, 88, 89, 99): the arm-level Bayesian scripts, nmakit's input checks and the output validator. Each row was reproduced on a small network before it was changed; the regression tests are in `tooling/python/tests/test_round2_nma.py`.

| Decision | Where | Source | What the audit found and changed |
|---|---|---|---|
| A treatment node is one label: cleaning a label must not merge two nodes | `assets/nmakit/nmakit.R` (`nma_prepare`) | — | `:` is replaced by `-` because netmeta separates the two treatments of a comparison with `:`. 'A:B' and 'A-B' both became 'A-B' and their trials were pooled as one treatment, with no message. Now a stop that names both labels. |
| Arm-level events and denominators are whole-number counts (binomial, or Poisson for events per person-time) | `assets/nmakit/nmakit.R` (`nma_prepare`) | [@dias2013] | 10.5 events of 40 gave a finite odds ratio and no issue, while `nma_15` rejected the same data. Now a stop that names the study; continuous outcomes, person-time and contrast-level input are unchanged. |
| The heterogeneity prior that is reported is the one that was fitted: uniform on the SD (vague) or half-normal on the SD (weakly informative); the bound 2 and the scale 0.5 are pipeline settings to pre-specify | `nma_15_bayes_armlevel.R`, `packages/metapipe/R/bayes.R` | [@dias2013; @rover2021; @turner2015] | An unknown prior name (`hn50`) fitted U(0, 2) while the summary said `hn50`; an unknown model name fitted random effects; a misspelt `NMA_SMALL_VALUES` ranked in the default direction. Unknown names now stop the run, and the summary, `tables/bayes_run_<tag>.csv` and the saved fit record the distribution read back from the fitted model, the reference and the direction. |
| Node-splitting applies only to comparisons with both direct and independent indirect evidence; "nothing to split" is not "failed" | `nma_15_bayes_armlevel.R`, `packages/metapipe/R/bayes.R` | [@vanvalkenhoef2016; @dias2010] | Any error in node-splitting was caught and dropped, so a failed run and a star network both left no file. The run record now says `done`, `not_applicable`, `failed` or `not_requested`; a failure ends the script with an error after the other outputs are written (a warning in `mp_bayes_nma()`). |
