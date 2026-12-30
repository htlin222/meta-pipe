# metapipe (R package)

The stable analysis code of the meta-pipe pipeline, as functions. **Optional**: every pipeline
script and skill works without it. The pipeline's R templates stay the reference implementation;
`tooling/python/tests/test_metapipe.py` runs both on the same data and fails if any table, summary
or figure differs.

```bash
make metapipe            # install (R CMD INSTALL packages/metapipe)
make metapipe-test       # package tests + parity with the pipeline scripts (about 2 min)
```

## Frequentist NMA: one call

```r
library(metapipe)
res <- mp_nma("nma_input.csv", small_values = "undesirable", outdir = "nma_out")
```

Same as `nmakit.R`'s `nma_run()` (every `nma_defaults()` key works; `nma_prepare()`, `nma_fit()`,
`fig_forest()`... are exported for piecewise use): network graph, league table, forest and beading
plots with the figure QC loop, ranking, CINeMA-style pre-assessment, draft methods and results in
`report.md`, and `summary.json`.

## Bayesian arm-level NMA (binary outcome)

```r
x <- mp_bayes_nma("nma_input.csv", small_values = "undesirable", outcome = "pCR",
                  labels = "nma_labels.csv")     # columns: study, treatment, event, n
x                                                # ORs vs reference, SUCRA, convergence
mp_write(x, "06_analysis", tag = "main")         # same files as nma_15_bayes_armlevel.R
mp_bayes_figures(x, "06_analysis", tag = "main") # forest, rankogram, node-split, trace
```

Equivalent to `nma_15_bayes_armlevel.R` + `nma_15_bayes_figures.R` with the same arguments
(`model = "fixed"`, `prior = "hn05"`, `reference`, `seed`), with the 4 chains run in parallel and
every fit seed-reproducible. A fit that has not converged (R-hat < 1.05 and effective sample size ≥ 400
for every parameter; pipeline settings) is returned with a warning and without estimates
(`x$convergence`, `x$or_vs_ref` is `NULL`); `mp_write()` then writes the diagnostic files only and
stops, as the script does. It needs JAGS 4 and `Rscript tooling/setup/r_deps.R --groups nma`.

Example data: `mp_example("binary" | "contrast" | "continuous" | "tdxd_pcr")`.

## Maintenance

`R/nmakit.R` is generated: edit `ma-network-meta-analysis/assets/nmakit/nmakit.R`, then run
`bash tooling/setup/sync_metapipe.sh`. `R/bayes.R`, `R/bayes_figures.R` and `R/parallel_chains.R`
port `nma_15_*.R` and `nma_parallel_chains.R`: change both sides together; the parity test catches
any difference.
