---
name: ma-diagnostic-accuracy
description: Diagnostic test accuracy (DTA) meta-analysis, one test at a time (bivariate GLMM, SROC) or several tests together (Bayesian DTA network meta-analysis), with QUADAS-3 / QUADAS-C, GRADE for test accuracy and PRISMA-DTA reporting. Use when the review question is how accurately a test detects a target condition, instead of the pairwise or NMA treatment-effect modules.
---

# Ma Diagnostic Accuracy

## Overview

Replaces Stage 06a/06b when the review asks about **test accuracy** rather than treatment effects.
Two R scripts cover the two designs:

| Script | Question | Model |
|---|---|---|
| `assets/r/dta_01_bivariate.R` | How accurate is each test? | Bivariate binomial-normal GLMM (`lme4`; a singular fit is kept). On a real failure: two univariate random-effects logistic models, and the Reitsma model (`mada`) only when those have no estimate either; the model used is named per test with its reason and any continuity correction; SROC with 95% confidence and prediction regions |
| `assets/r/dta_02_nma_bayes.R` | Which of ≥3 tests is most accurate? | Arm-based ANOVA DTA-NMA (Nyaga 2018) in JAGS; relative sensitivity / specificity, P(best), PPV / NPV |

Both write tables, figures, a report and Methods / Results paragraphs to `06_analysis/manuscript_snippets/`.

## Inputs

- `05_extraction/dta_input.csv`: `study, test, TP, FP, FN, TN` (one 2x2 table per study and test)
- `05_extraction/dta_nma_input.csv`: same columns, ≥3 tests, comparative studies flagged in a note
- `05_extraction/quadas3.csv` (or `quadas_c.csv` for comparative studies): one row per study and domain
- Protocol fields in `01_protocol/pico.yaml`: target condition, reference standard, index tests and thresholds,
  intended role of the test (replacement, triage, add-on), prevalence range for per-1,000 tables

## Outputs

- `06_analysis/tables/dta_pooled_<tag>.csv`, `dta_per1000_<tag>.csv`, `dta_not_pooled_<tag>.csv` (tests with one study: listed with their counts, not pooled)
- `06_analysis/figures/dta_sroc_<tag>_<test>.png`, `dta_forest_<tag>_<test>.png`
- `06_analysis/tables/dta_nma_<tag>.csv`, `dta_nma_relative_<tag>.csv`, `dta_nma_predictive_<tag>.csv`
- `06_analysis/figures/dta_nma_<tag>.png`
- `06_analysis/dta_<tag>.md`, `dta_nma_<tag>.md`
- `06_analysis/manuscript_snippets/dta_<tag>_{methods,results}.md`, `dta_nma_<tag>_{methods,results}.md`

## Workflow

1. **Protocol.** Fix the target condition, reference standard, index tests, positivity thresholds and the
   test's clinical role before searching. Register with PROSPERO; report with PRISMA-DTA.
2. **Extraction.** One 2x2 table per study, test and threshold. Use the threshold the protocol names; if a study
   reports several, take the pre-specified one and keep the rest for a sensitivity analysis.
3. **Risk of bias.** QUADAS-3 for single-test studies; QUADAS-C on top for comparative ones. See
   [references/quadas-and-grade-dta.md](references/quadas-and-grade-dta.md).
4. **One test at a time:**
   ```bash
   cd projects/<project-name>/06_analysis
   DTA_TARGET="delirium" DTA_PREV="0.10,0.25,0.50" Rscript ../../../ma-diagnostic-accuracy/assets/r/dta_01_bivariate.R
   ```
   Read the SROC plot: a wide prediction region means accuracy varies between settings, which matters more than
   the summary point.
5. **Several tests (≥3), when the protocol asks which is best:**
   ```bash
   DTA_REF_TEST="CAM-ICU" Rscript ../../../ma-diagnostic-accuracy/assets/r/dta_02_nma_bayes.R
   ```
   The script stops, and leaves no Results paragraph, when the run has not converged (Rhat < 1.05, effective
   sample size ≥ 400): raise `DTA_ITER`. Prefer comparative studies; report how many
   studies compared tests head to head. See [references/dta-nma.md](references/dta-nma.md).
6. **Heterogeneity.** Investigate with meta-regression (add the covariate to the bivariate model) for
   pre-specified sources only: threshold, setting, spectrum, reference standard.
7. **Certainty.** GRADE for test accuracy, separately for sensitivity and specificity, presented as TP / FN / FP /
   TN per 1,000 at realistic prevalences.
8. **Manuscript.** `ma-manuscript-quarto` collects the snippets; SROC and per-1,000 tables go in the main text,
   paired forest plots in the supplement.

## Resources

- `assets/r/dta_01_bivariate.R`, `assets/r/dta_02_nma_bayes.R`
- [references/quadas-and-grade-dta.md](references/quadas-and-grade-dta.md): QUADAS-3, QUADAS-C, GRADE DTA, PRISMA-DTA
- [references/dta-nma.md](references/dta-nma.md): when and how to run a DTA network meta-analysis
- R packages: `lme4`, `mada`, `ellipse`, `rjags`, `coda`, `ggplot2` (`Rscript tooling/setup/r_deps.R --groups nma,methods`)

## Validation

- Every study has non-negative integer TP, FP, FN, TN and at least one diseased and one non-diseased participant
- `dta_01`: model line in `dta_<tag>.md` says "bivariate GLMM"; a fallback (univariate logistic models, or Reitsma as the last resort) is named per test in the Methods with its reason and continuity correction (`fallback_model`, `fallback_reason`, `continuity_correction` in `dta_pooled_<tag>.csv`). Methods sources: [references/methods-audit.md](references/methods-audit.md)
- `dta_02`: max Rhat < 1.05 and min effective sample size ≥ 400; otherwise the script fails (raise `DTA_ITER`)
- Per-1,000 tables use prevalences from the protocol, not only the pooled study prevalence
- PRISMA-DTA checklist complete; QUADAS judgements shown per domain

## Pipeline Navigation

| Step | Skill                     | Stage                       |
| ---- | ------------------------- | --------------------------- |
| Prev | `/ma-data-extraction`     | 05 Data Extraction          |
| Next | `/ma-manuscript-quarto`   | 07 Manuscript Drafting      |
| All  | `/ma-end-to-end`          | Full pipeline orchestration |
