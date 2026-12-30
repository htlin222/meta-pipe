---
name: ma-meta-analysis
description: Run statistical meta-analysis in R with renv, generate effect estimates, heterogeneity, and publication bias diagnostics, and export figures and tables. Use when analyzing extracted study data.
---

# Ma Meta Analysis

## Overview

Analyze extracted data using standard meta-analysis methods and produce validated outputs.

## Inputs

- `05_extraction/extraction.csv`
- `05_extraction/data-dictionary.md`

## Outputs

- `06_analysis/01_setup.R`
- `06_analysis/02_effect_sizes.R`
- `06_analysis/03_models.R`
- `06_analysis/04_subgroups_meta_regression.R`
- `06_analysis/05_plots.R`
- `06_analysis/06_tables.R`
- `06_analysis/07_sensitivity.R`
- `06_analysis/08_bias.R`
- `06_analysis/09_validation.R`
- `06_analysis/07_export_tables.R`
- `06_analysis/10_robustness.R` → `tables/robustness_<tag>.csv`, `figures/robustness_<tag>.png`, `figures/tsa_<tag>.png`
- `06_analysis/11_dose_response.R` → `tables/dose_response_<tag>.csv`, `figures/dose_response_<tag>.png` (dose-response questions only)
- `06_analysis/12_meta_regression.R` → `tables/meta_regression_<tag>.csv`, `figures/meta_regression_<tag>_<covariate>.png`
- `06_analysis/manuscript_snippets/*_{methods,results}.md` (collected into the manuscript by `ma-manuscript-quarto`)
- `06_analysis/figures/` PNG files at 300 dpi
- `06_analysis/tables/` PNG + HTML + DOCX + CSV tables (via `gt` + `flextable`)
- `06_analysis/validation.md`
- `06_analysis/renv.lock`

## Statistical Defaults

All models must use **REML + Hartung-Knapp** (Cochrane mandate, July 2025):

```r
# meta:    metagen(..., method.tau = "REML", method.random.ci = "HK", adhoc.hakn.ci = "ci")
# metafor: rma(..., method = "REML", test = "knha"), then the wider of this and the test = "z" interval
```

**The reported interval is never narrower than the conventional random-effects interval.** When a few trials
agree more closely than their standard errors predict, the Hartung-Knapp interval collapses (five trials:
−0.51 to −0.49 against −0.73 to −0.28). `03_models.R`, `10_robustness.R` and `10_hakn_prediction.R` then report
the conventional interval, print a message, and write both intervals to `tables/primary_interval.csv`; report
that table as a sensitivity analysis. `MA_HK_ADHOC=se` selects the stricter published constraint,
`MA_HK_ADHOC=none` the unmodified method. Sources and what each supports: `references/methods-audit.md`, round 5.

Run DerSimonian-Laird as sensitivity analysis for comparison, but REML + HKSJ is the primary result.

## Workflow

1. Initialize `renv` in `06_analysis/` and record package versions.
   - `renv::init(bare = TRUE); renv::hydrate(); renv::snapshot()`: `bare` skips renv's slow dependency scan, and `hydrate()` copies the packages `Rscript tooling/setup/r_deps.R` already installed instead of rebuilding them
   - Creates `06_analysis/renv.lock`
2. Copy the R templates from `assets/r/` into `06_analysis/` and adapt them to the study schema.
   - Copy `assets/r/01_setup.R` → `06_analysis/01_setup.R`
   - Copy templates 02-09 similarly
   - The templates that read `05_extraction/` call `mp_record_inputs()` (`tooling/r/mp_record_inputs.R`), which writes the MD5 of every input to `06_analysis/analysis_inputs.csv`. Keep that call in adapted or new scripts: stage assertion A06.1 fails when the extraction data change after the analysis ran, or when no run recorded its inputs.
3. Compute effect sizes with `metafor::escalc` for the outcome type.
   - In `06_analysis/02_effect_sizes.R` (use `metafor::escalc()` function)
   - Effects are intervention vs comparator. The script finds the comparator from an `arm_role` column, `MA_CONTROL_ARM` or the arm label, and pools one outcome (`MA_OUTCOME_ID` when the sheet has several); it stops when either is unclear.
   - A study with no events in either arm is left out of the risk-ratio model and listed in `tables/excluded_double_zero.csv` (report it); a study with no computable SMD stops the script.
4. Fit primary models using `meta` and/or `metafor` with REML + Hartung-Knapp defaults.
   - In `06_analysis/03_models.R` (`metagen(..., method.tau = "REML", method.random.ci = "HK", adhoc.hakn.ci = "ci")`); writes `tables/primary_interval.csv`
5. Assess heterogeneity (I2, Q, tau2) and subgroups in `06_analysis/04_subgroups_meta_regression.R`.
   The subgroup column is `MA_SUBGROUP` (default `design`), one value per study in `extraction.csv`; the script stops when it is missing.
   One τ² is pooled across subgroups when any subgroup has fewer than 5 studies. Output: `tables/subgroup_<type>.csv`.
   **Meta-regression** (always, for the covariates in `analysis_plan.meta_regression`):
   `Rscript 12_meta_regression.R [infile] [tag] [covariate_csv]`. It writes a row for every planned covariate,
   fitted or not estimable (default: at least 10 trials per coefficient); the Stage 06 gate fails if one is missing.
   Guide: `references/meta-regression.md`.
6. Conduct sensitivity analyses and publication bias diagnostics.
   - In `06_analysis/07_sensitivity.R` (leave-one-out under the primary random-effects Hartung-Knapp model)
   - In `06_analysis/08_bias.R`
7. Generate forest and funnel plots at 300 dpi.
   - In `06_analysis/05_plots.R`
   - Write to `06_analysis/figures/*.png` (png(..., res=300, width=3000, height=2400))
8. Use `gtsummary` to build manuscript-ready summary tables.
   - In `06_analysis/06_tables.R` (use `gtsummary::tbl_summary()`)
9. Export tables as PNG/HTML/DOCX via `gt` + `flextable` for manuscript sync.
   - In `06_analysis/07_export_tables.R`
   - Write to `06_analysis/tables/*.png`, `06_analysis/tables/*.html`, `06_analysis/tables/*.docx`
10. **Robustness set** (always, after the primary model): `Rscript 10_robustness.R [infile] [tag]`.
    Bayesian posterior probabilities against the protocol MID (`MA_MID`, half-normal τ priors 0.5 / 1.0; for a
    mean difference set `MA_TAU_SCALE` in the outcome's unit, or the Bayesian analysis is not run),
    TSA as a supplement (`TSA_RRR`, `TSA_PC`; package `tsaskill`), and the publication-bias set (PET-PEESE,
    selection model, limit meta-analysis, trim-and-fill for comparison). Pair it with a ROB-ME judgement.
    Guide: `references/robustness-analyses.md`.
11. **Dose-response** (only when exposure is graded): `Rscript 11_dose_response.R [infile] [tag]`.
    One-stage restricted cubic spline (Crippa 2019) primary, two-stage sensitivity; GRADE Guidance 38 for the
    gradient. Guide: `references/dose-response.md`.
12. **Rare events** (any arm with < 5 events, `MA_RARE_EVENTS`, or a study with a zero cell): `03_models.R`
    checks this on every run and writes `tables/rare_events_sensitivity.csv`: the template's model (inverse
    variance, 0.5 added to zero cells) next to Mantel-Haenszel without continuity correction and a binomial
    GLMM (`metafor::rma.glmm(model = "UM.FS")`). Report the table; where the rows disagree, rely on the
    analyses without a correction. The 5-event threshold is a pipeline setting (`references/methods-audit.md`).
    **A study with no events in either arm is in none of the three rows**: the risk-ratio model leaves it out
    (`tables/excluded_double_zero.csv`), Mantel-Haenszel gives it weight 0, and `rma.glmm()` drops it from the
    fit (7 studies in, `k` = 6, the same estimate as without it). No template keeps such studies. Name them in
    the report; if they could matter (many of them, or very unequal arms), add a model that uses them, such as
    a risk difference or a beta-binomial model, as a sensitivity analysis written for the project.
13. Summarize key results and decisions in `06_analysis/validation.md`.
    - Write to `06_analysis/validation.md`

## Resources

- `assets/r/` provides a scaffolded R workflow that maps to the standard steps.
- `references/r-meta-roadmap.md` summarizes the expected analysis tasks.
- `references/methods-audit.md` maps each methods choice to its source in `references/methods.bib`.
- `references/robustness-analyses.md` — Bayesian / TSA / publication-bias set and how to read disagreement.
- `references/meta-regression.md` — planning, running and reading meta-regression (pairwise and NMA).
- `references/dose-response.md` — dose-response best practice and input format.
- `../ma-end-to-end/references/methods-best-practices.md` — current methodology defaults (estimand, Core GRADE, ROB-ME, zero events, RVE, E-values).
- Diagnostic accuracy questions use `/ma-diagnostic-accuracy` instead of this module.

### Arm-level CSV for `02_effect_sizes.R`

Put one row per study, outcome and arm in `05_extraction/extraction.csv`. The required
identifiers are `study_id`, `outcome_id`, `arm_label` and `outcome_type`. List the
intervention first and comparator second within each study/outcome. Use `binary` with
integer `events` and `total`, or `continuous` with `n`, `mean` and `sd`. Unused
measure columns can be blank. Each study/outcome must have two distinct arms.
The script validates the CSV before calculating effect sizes.

## Validation

- Reproduce key estimates from at least one study subset.
- Confirm that effect sizes match the extraction units and directionality.

## Stage Exit: Stamp the artifact

Record provenance for the primary analysis outputs. See
[artifact-stamping.md](../ma-end-to-end/references/artifact-stamping.md).

```bash
uv run tooling/python/session_log.py --project <project-name> append \
  --stage 06_analysis \
  --artifact 06_analysis/results.rds \
  --generator ai \
  --notes "forestplot.png, league_table.csv generated from this run"
```

## Pipeline Navigation

| Step | Skill                   | Stage                       |
| ---- | ----------------------- | --------------------------- |
| Prev | `/ma-data-extraction`   | 05 Data Extraction          |
| Next | `/ma-manuscript-quarto` | 07 Manuscript Drafting      |
| All  | `/ma-end-to-end`        | Full pipeline orchestration |
