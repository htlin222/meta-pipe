# nmakit: one-call NMA publication figures + QC

Frequentist network meta-analysis engine (netmeta, REML). It renders **journal-styled** network
graphs, league tables, forest plots and beading plots, and runs an automated **figure QC loop**
and a **quality/CINeMA-style pre-assessment**. It is used by `../r/nma_14_publication_figures.R`.

| File | Purpose |
|---|---|
| `nmakit.R` | the engine and R API (`nma_run()`, `nma_prepare()`, `nma_fit()`, `nma_rank()`, `nma_quality()`, `nma_figures()`, `nma_report()`) |
| `run_nma.R` | CLI. Its last stdout line is always one JSON object `{"status", "seconds", "summary"}`. Exit codes: 1 = analysis error, 2 = bad arguments |
| `selftest.R` | 27 regression tests (formats, direction, fast engine vs netmeta, CJK, disconnected networks, validation, cache, styles) |
| `install_deps.R` | installs any missing CRAN packages |
| `examples/` | three demo datasets (binary wide, contrast MD, continuous long). See `examples/README.md` |

```bash
Rscript ma-network-meta-analysis/assets/nmakit/install_deps.R
Rscript ma-network-meta-analysis/assets/nmakit/selftest.R
Rscript ma-network-meta-analysis/assets/nmakit/run_nma.R --example binary --style lancet --outdir /tmp/nmakit_demo
Rscript ma-network-meta-analysis/assets/nmakit/run_nma.R --input data.csv --sm HR \
        --small-values desirable --reference "R-CHOP" --style bmj --outdir 06_analysis/nmakit
```

Key options (all keys of `nma_defaults()` work in R, in `--config cfg.json`, or as flags):
`sm`, `small_values` (**always set it**), `reference`, `model`, `mid`, `style` (`lancet`|`bmj`|`heat`),
`colour_by`, `journal` (`single`|`onehalf`|`double`), `formats`, `dpi`, `labels`, `columns`
(explicit column mapping), `allow_subnet`, `strict_names`, `scale` (per-figure size for the QC loop).

Methods notes:
- Ranking uses P-scores, plus SUCRA, P(best) and 95% rank intervals from 10,000 resamples.
- Leave-one-study-out ranking stability uses an exact contrast-based GLS re-fit with tau^2 held fixed.
  It reproduces netmeta's P-scores to 1e-4.
- Inconsistency is assessed with design-by-treatment (global) and back-calculation node-splitting (local).
  Both are reported as "not assessable" in tree/star networks.
- The CINeMA table is an automated pre-assessment of up to 4 of 6 domains (imprecision, heterogeneity, incoherence,
  and within-study bias when a `rob` column exists). Indirectness and reporting bias need reviewer judgement and are
  shown as "not assessed"; `confidence` is "not rated" while any domain is not assessed, so the table never gives an
  overall rating on its own, and the BMJ-style forest is then coloured by significance, not by certainty.
- Without `reference`, a treatment whose whole name is a control name (Placebo, Usual care, No contact, ...) is used
  and announced; two such treatments stop the run; with none, the treatment in the most studies is used and announced.

See `../../references/nma-figure-styles.md`, `nma-results-interpretation.md` and `nmakit-data-format.md`.
