---
name: ma-network-meta-analysis
description: Run network meta-analysis in R with gemtc (Bayesian, primary) and netmeta (frequentist, sensitivity), generate network graphs, league tables, SUCRA rankings, inconsistency diagnostics, and CINeMA GRADE assessment. Use when comparing ≥3 treatments with direct and indirect evidence.
---

# Ma Network Meta Analysis

## Overview

Analyze extracted data comparing three or more treatments using network meta-analysis methods. **Primary analysis is Bayesian (gemtc)** per 2026 NICE/WHO/Cochrane methodological consensus. Frequentist sensitivity (netmeta) goes in supplement.

## Methodological Rationale (2026 Consensus)

- **Bayesian primary**: NICE, WHO, Cochrane guidelines are Bayesian-based; reviewers expect Bayesian NMA
- **Empirical priors**: Turner et al. and Rhodes et al. priors for different outcome types (OR, HR, MD) are widely accepted — cite directly, no need to justify
- **Sparse / star-network prior guardrail**: In star-shaped or minimally replicated networks (≤2 replicated comparisons, `df ≤ 2`), vague priors such as `Uniform(0, 2)` severely inflate posterior `τ` and widen credible intervals to the point of masking true effects. Pre-specify an empirical Turner 2015 prior as primary, report vague-prior and frequentist REML models as sensitivity analyses, and verify `max Rhat ≤ 1.05` (increase `NMA_ITER` / `NMA_ADAPT` if convergence warnings trigger)
- **Vague priors**: Acceptable in dense, well-replicated networks; results will closely match frequentist
- **SUCRA + rankogram**: Most familiar ranking presentation for reviewers; produced directly from posterior distributions
- **CINeMA (GRADE for NMA)**: More important than method choice — top reviewer concern after inconsistency and transitivity
- **Frequentist sensitivity**: Run netmeta once, place in supplement; if results agree (almost always), one sentence establishes robustness
- **Current-practice checklist**: [`references/nma-sota-methods.md`](references/nma-sota-methods.md) lists what recent BMJ/Lancet/JAMA NMAs and methods guidance expect (prediction intervals, empirical heterogeneity priors, UME model, median rank with 95% CrI, absolute effects per 1000, GRADE minimally contextualised categories, full CINeMA, ROB-MEN, threshold analysis, LLM transparency). Read it before writing the protocol; whatever cannot be done with the data goes into the limitations

## When to Use

- Research question compares **≥3 distinct treatments** (not just intervention vs control)
- Evidence network includes both **direct and indirect comparisons**
- `analysis_type: nma` is set in `01_protocol/pico.yaml`

## Inputs

- `05_extraction/extraction.csv` with columns: `study_id`, `treat1`, `treat2`, `TE` (treatment effect), `seTE` (standard error), plus arm-level data if available
- `05_extraction/data-dictionary.md`
- `01_protocol/pico.yaml` with `analysis_type: nma`

## Outputs

- `06_analysis/nma_01_setup.R` through `nma_10_tables.R`
- `06_analysis/figures/` — network graph, forest plots, rankogram, heat plot, funnel plot (300 DPI)
- `06_analysis/tables/` — league table, SUCRA rankings, CINeMA summary as PNG/CSV
- `06_analysis/validation.md` — NMA-specific validation summary
- `06_analysis/renv.lock`
- `06_analysis/nmakit/` — journal-style publication figures (Lancet/BMJ house styles: network graph, league table, forest, beading plot, netsplit, rankogram, funnel as PDF + 600-dpi PNG/TIFF), styled `league_table.xlsx`, `ranking.csv` (P-score, SUCRA, P(best), 95% rank interval), `cinema_preassessment.csv`, `report.md` (quality checklist, draft methods/results, figure legends, figure QC) and `summary.json`. From `nma_14_publication_figures.R`; never overwrites nma_03–nma_10 outputs

## Workflow

1. Initialize `renv` in `06_analysis/` and install gemtc, rjags, netmeta, meta, metafor, ggplot2, gt.
   - Run `renv::init()` in `06_analysis/`
   - Creates `06_analysis/renv.lock`
2. Copy NMA R templates from `ma-network-meta-analysis/assets/r/` into `06_analysis/` and adapt to study schema.
   - Copy `assets/r/nma_01_setup.R` through `nma_10_tables.R` → `06_analysis/`
3. Prepare data in contrast-based or arm-based format for gemtc.
   - Read from `05_extraction/extraction.csv` (columns: study_id, treat1, treat2, TE, seTE)
   - In `06_analysis/nma_02_prepare_data.R`
3a. **Confirm node definitions before building the network.** Check that every treatment label in the
    prepared data maps to a node in `04_fulltext/nma_eligibility.md`, and that each merge there was scored
    against the lumping table (agent, dose, schedule, backbone, line, comparator). For each merge marked
    uncertain, write a split copy of the input (`05_extraction/nma_input_sens_split_<node>.csv`); it runs in
    the sensitivity set (`nma_15_run_sensitivity.sh`, or a `split_<node>` tag for contrast-level models).
    A wrong merge hides its difference inside the node, and every later diagnostic inherits it. See
    `references/node-definition.md`.
4. Verify network connectivity with `netconnection()` and visualize geometry with `netgraph()`.
   - In `06_analysis/nma_03_network_graph.R` (use netmeta::netconnection(), netmeta::netgraph())
   - Write to `06_analysis/figures/network-graph.png` (png(..., res=300))
4b. **Check exchangeability before fixing the primary model** (Tu & Hodges 2026). Run
    `assets/r/nma_17_exchangeability.R` on the arm-level data plus study-level modifiers (follow-up, age,
    severity, year). It plots arm outcomes against each modifier (arms of one trial joined), trial risk level by
    treatment and log OR vs comparator risk, and compares contrast-based, direct-only, arm-based (`pcnetmeta`)
    and naive pooled estimates. Treatments whose contrast-based and arm-based ORs differ by more than
    `NMA_EXCH_MARGIN` (default 1.25) are flagged. Contrast-based stays primary; report flags in the transitivity
    paragraph and downgrade for intransitivity when the modifier plot supports it. See
    `references/nma-exchangeability.md`.
5. **Fit Bayesian NMA with gemtc** (primary): consistency model, random effects, empirical priors (Turner/Rhodes) or vague priors. Check convergence (Rhat, trace plots, effective sample size).
   - In `06_analysis/nma_04_bayesian_model.R` (use gemtc::mtc.network(), gemtc::mtc.model(), gemtc::mtc.run())
6. Assess inconsistency: node-splitting (`mtc.nodesplit()`), unrelated mean effects model, and design decomposition via netmeta.
   - In `06_analysis/nma_05_inconsistency.R` (use gemtc::mtc.nodesplit())
7. Generate forest plots from posterior distributions at 300 DPI.
   - In `06_analysis/nma_06_forest_plots.R`
   - Write to `06_analysis/figures/nma-forest.png` (png(..., res=300))
8. Compute SUCRA rankings and rankograms from posterior samples.
   - In `06_analysis/nma_07_rankings.R` (use gemtc::rank.probability())
   - Write to `06_analysis/figures/rankogram.png`
9. Create comparison-adjusted funnel plot.
   - In `06_analysis/nma_08_funnel.R` (use netmeta::funnel())
   - Write to `06_analysis/figures/funnel-nma.png`
10. Run frequentist sensitivity with `netmeta(method.tau="REML")` — place in supplement.
    - In `06_analysis/nma_09_sensitivity.R` (use netmeta::netmeta(..., method.tau="REML"))
11. Export league table (full pairwise comparisons), heatmap, and rankings as gt/PNG at 300 DPI.
    - In `06_analysis/nma_10_tables.R` (gemtc::relative.effect.table() primary, netmeta::netleague() supplement, gt::gtsave())
    - Write to `06_analysis/tables/nma_league_table_bayesian.csv`, `nma_league_table_frequentist.csv`, `league_table_heatmap.png`, `nma_summary.png`
    - Every cell in these tables/heatmaps = row vs column (network estimate). The raw `netleague()` file (`nma_league_table_netleague.csv/.xlsx`) is different: lower triangle = network (column vs row), upper = direct estimates
    - Set `NMA_SM` / `NMA_SMALL_VALUES` / `NMA_REF_TREAT` once in `nma_01_setup.R`; they drive netrank(), rank.probability(preferredDirection) and heatmap colour direction
12. **Run CINeMA assessment** (GRADE for NMA) — rate certainty of each comparison.
    - Manual or via CINeMA web app (https://cinema.ispm.unibe.ch/)
    - Write to `06_analysis/tables/cinema-summary.csv`
13. Document transitivity assessment, assumptions, and decisions in `06_analysis/validation.md`.
    - Write to `06_analysis/validation.md`
14. **Journal-style publication figures + automated QC (nmakit)**: frequentist sensitivity figures (or main figures when the protocol is frequentist).
    - Copy `assets/r/nma_14_publication_figures.R` → `06_analysis/`. It reads `NMA_SM` / `NMA_REF_TREAT` / `NMA_SMALL_VALUES` from the session, the environment variables of the same name, or `nma_01_setup.R` in the same folder (it stops if the effect measure or the direction of benefit is set nowhere) and adds `NMA_FIG_STYLE` (`"lancet"` default, `"bmj"`, `"heat"`), `NMA_OUTCOME` and `NMA_MID`
    - Input: `nma_prepared_data.csv` or `05_extraction/extraction.csv`. Arm-level (long/wide), contrast-level (TE/seTE) and effect + 95% CI (HR/OR/RR with lci/uci) columns are all auto-detected
    - Writes to `06_analysis/nmakit/` in ~10–25 s. A refit is cached, so figure-only re-runs take ~4 s
    - Figures are always drawn from saved fits/tables; never refit an MCMC model only to redraw (draws drift between runs)
    - **Figure loop**: each figure is rendered as a preview, pixel-checked for clipping and white space and self-resized, then exported. Then inspect `nmakit/figures/contact_sheet.png` against `references/nma-figure-styles.md`, adjust options (`scale`, `base_size`, `labels`, `style`) and re-run, at most 3 rounds
    - Read `nmakit/report.md` before writing results. Every quality flag other than "no concerns" (heterogeneity, global/local inconsistency, small-study effects, sparse nodes, leave-one-study-out ranking stability) must be reported. Inconsistency is "not assessable" in star networks
    - `cinema_preassessment.csv` is an automated pre-assessment of at most 4 of 6 domains: unassessed domains read "not assessed" and `confidence` reads "not rated". It seeds, and does not replace, the CINeMA assessment in step 12

## Key Priorities (Reviewer Rejection Prevention)

Ranked by frequency of reviewer objections (2026):

1. **Inconsistency handling** — Must use ≥2 methods (node-splitting + global test)
2. **Transitivity argument** — Table of study characteristics by comparison, explicit narrative
3. **CINeMA / GRADE for NMA** — Rate certainty per comparison; omission is a common rejection reason
4. **Method choice** — Bayesian primary handles this automatically

## Building the network (comparator search round)

A search built around the index intervention finds its own trials, but an NMA also needs the trials that connect its comparators. After screening the index-intervention round:

1. List the comparator nodes the index trials use, and the regimens that link them (e.g. the common standard of care).
2. Run a second search round (`02_search/round-02/`) for RCTs among those nodes, in the same databases, and record the queries in `round-02/queries.txt`.
3. Combine all rounds with `multi_db_dedupe.py` into one `dedupe_all.bib`, so records found in both rounds are screened once.
4. Define node membership in `04_fulltext/nma_eligibility.md` before extraction: which regimens are lumped into each node, and which trial designs (adaptive, response-guided, single-arm) are excluded or mapped by initial regimen. Score each merge with the lumping table in `references/node-definition.md` and mark uncertain merges for a split sensitivity run.

Report both rounds in the PRISMA flow diagram.

## Resources

- `assets/r/` provides 10 scaffolded NMA R scripts (nma_01 through nma_10).
- `assets/r/nma_15_bayes_armlevel.R` — one-file Bayesian NMA for arm-level binary data (study, treatment, event, n): ORs vs reference, SUCRA/P(best), league table, forest, rankogram, convergence summary, node-splitting. Configured with `NMA_REF_TREAT`, `NMA_SMALL_VALUES`, `NMA_OUTCOME`, `NMA_LABELS`. `assets/r/nma_15_run_sensitivity.sh` runs the fixed-effect and half-normal-prior models plus one model per `05_extraction/nma_input_sens_<tag>.csv`. Use it instead of nma_01–10 when the outcome is a binary response with arm-level counts. An unknown model or prior name, or a misspelt `NMA_SMALL_VALUES`, stops the run. `tables/bayes_run_<tag>.csv` (and `meta` in the saved fit) records the model, the prior distribution as fitted, the reference, the direction and the node-splitting status: `done`, `not_applicable` (nothing to split, e.g. a star network), `failed` (the script then ends with an error after writing the other outputs) or `not_requested`. **Convergence**: every parameter needs R-hat < 1.05 and an effective sample size of at least 400 (pipeline settings). A run that misses them writes the diagnostics, the summary (headed NOT CONVERGED), the saved fit, the run record (`convergence`) and `figures/bayes_trace_<tag>_NOT_CONVERGED.pdf`, writes no result table or figure (those of an earlier run with the tag are removed) and ends with an error: rerun with a larger `NMA_ITER` / `NMA_ADAPT`.
- `assets/r/nma_17_exchangeability.R` — exchangeability check (Step 4b): arm-outcome-vs-modifier plot, trial risk by treatment, L'Abbé-type plot, model comparison (contrast-based / direct / arm-based / naive), flag table and manuscript snippets. Env: `NMA_REF_TREAT`, `NMA_OUTCOME`, `NMA_EXCH_MARGIN`, `NMA_EXCH_ARMBASED`. Guide: `references/nma-exchangeability.md`.
- Conclusions: minimally contextualised categories against the MID, not SUCRA headlines; threshold analysis with `nmathresh` for recommendations; ML-NMR / MAIC decision tree. See `../ma-end-to-end/references/methods-best-practices.md`.
- `assets/r/nma_12_meta_regression.R` — network meta-regression (standalone, gemtc; needs `nma_parallel_chains.R` next to it) for every covariate in `analysis_plan.meta_regression`; run it before nma_13. Always run it: the Stage 06 gate fails when a planned covariate has no row in `tables/meta_regression_<tag>.csv`. A covariate is `fitted` only when every parameter of both models has R-hat < 1.05 and an effective sample size of at least 400 (pipeline settings); with a `failed` or `missing_column` row the script exits 1 after writing its outputs. Guide: `../ma-meta-analysis/references/meta-regression.md`.
- `assets/r/nma_16_bayes_robustness.R` — run after nma_15 (reads `bayes_fit_<tag>.rds`, no refit of the main model): 95% prediction intervals vs the reference and for `NMA_PAIRS` ("A:B,C:D"; empty for a fixed-effect fit), optional `NMA_MID` posterior probabilities (`P_benefit`, `P_mid` against a prespecified ratio-scale minimal important difference), median rank with 95% CrI, absolute effects per 1000 (baseline = pooled reference arms; that risk is taken as fixed, so the interval covers the relative effect only: see `baseline_note`), GRADE minimally contextualised categories, UME model DIC vs consistency, the list of nodes informed by one trial (inconsistency not assessable), and two empirical-prior sensitivity models (Turner 2015 `NMA_TURNER15`="mu,sigma", Turner 2012 `NMA_TURNER12`; tags `turner15`, `turner12`; skip with `NMA_TURNER=no`). Declare in the protocol which prior is primary; otherwise label these models post hoc. The reference and the direction are those of the saved fit; `NMA_REF_TREAT` / `NMA_SMALL_VALUES` set to another value is an override, announced and recorded with the primary value in `tables/bayes_robustness_run_<tag>.csv`. A UME or empirical-prior model that fails is recorded there (and in `bayes_ume_<tag>.csv`, column `status`) and ends the script with an error. So does one that does not converge (same criteria and chain lengths as nma_15: `NMA_ADAPT`, `NMA_ITER`, `NMA_THIN`; diagnostics in `tables/bayes_diagnostics_<model>.csv`); a saved fit that did not converge is refused. Pass the input file the tagged fit was fitted to (`Rscript nma_16_bayes_robustness.R <infile> <tag>`): another file stops the script.
- `assets/r/nma_18_decision_threshold.R` — Phillippo (2018/2019) decision threshold analysis (`nmathresh`) + ESMO-MCBS / MID posterior probability & 95% prediction interval profiling for contrast-level NMAs (log-HR, log-OR, MD/SMD). Requires `NMA_SMALL_VALUES` (`desirable`/`undesirable`) and `NMA_METRIC` (`ratio`/`diff`, or the measure: HR, OR, RR, MD, SMD): it stops without them, and on a contrast with a missing TE or seTE; set `NMA_MID` from the protocol (otherwise the table marks the MID as a placeholder). Accepts `<contrast_csv>` (`study, treat1, treat2, TE, seTE`) and optional `[gemtc_rds]` (falls back to frequentist REML `netmeta` if omitted). Enforces the exact marginal RE GLS influence identity ($\max|HX - I| < 10^{-10}$, using $V_{\text{re}} = V_{\text{lik}} + E[\tau^2]I$ with multi-arm shared-control covariance) to prevent variance-mismatch shrinkage of thresholds, writes `tables/nma_mid_pri_<tag>.csv` and `tables/nma_threshold_<tag>.csv`, and renders a 3-column aligned 7.15 in / 300 DPI publication figure (`figures/nma_mid_threshold_<tag>.{png,pdf}`). Env: `NMA_REF_TREAT`, `NMA_SMALL_VALUES`, `NMA_METRIC`, `NMA_OUTCOME`, `NMA_MID`, `NMA_LABELS`, `NMA_MAX_TRIALS`.
- `assets/r/nma_15_bayes_figures.R` — journal-style Bayesian figures drawn only from the saved outputs of nma_15 (no refit): table-style forest with "OR (95% CrI)" and SUCRA columns, rankograms ordered by SUCRA, node-split forest, per-parameter trace plots with R-hat. `Rscript nma_15_bayes_figures.R <tag>` with `NMA_REF_TREAT`, `NMA_LABELS` (CSV treatment,label), `NMA_OUTCOME`, `NMA_CI_SEP` (default " to ", BMJ style). The direction of benefit is read from the saved fit (`NMA_SMALL_VALUES` is needed only for a fit saved without a run record, and a value that contradicts the fit stops the script); a fit that did not converge gets no figures. Then run the figure review loop (`ma-publication-quality/references/figure-review-protocol.md`).
- Optional `metapipe` R package (`packages/metapipe/`, `make metapipe`): `mp_bayes_nma()` + `mp_write()` + `mp_bayes_figures()` give the same files as nma_15 and its figure script from R, and `mp_nma()` is nmakit's `nma_run()`. Results are parity-tested against these scripts, so either route may be used; the scripts remain the reference.
- `tooling/setup/install_nma_r_deps.R` — installs gemtc/rjags/netmeta and friends, handling the JAGS-4 vs rjags-5 mismatch and the netmeta Bioconductor dependency.
- `references/nma-overview.md` — when to use NMA vs pairwise MA.
- `references/nma-r-guide.md` — step-by-step R workflow (Bayesian primary + frequentist sensitivity).
- `references/nma-reporting-checklist.md` — PRISMA-NMA 32-item checklist.
- `references/nma-package-comparison.md` — gemtc vs netmeta vs multinma.
- `references/nma-assumptions.md` — transitivity, consistency, homogeneity assessment.
- `references/node-definition.md` — lump vs split decision table for treatment nodes, class/component/dose-response alternatives, and the split sensitivity run (Step 3a).
- `references/nma-oncology-tte.md` — oncology time-to-event NMA: PH testing, Guyot IPD reconstruction, multinma M-splines, RMST.
- nmakit number style: `run_nma.R --number-style bmj` (or `number_style = "bmj"`) writes intervals as "1.60 (0.72 to 3.52)" with a full stop as the decimal mark, whatever the figure `--style`.
- `assets/nmakit/` — nmakit engine (`nmakit.R` API, `run_nma.R` JSON CLI, `selftest.R` 33 regression tests, `install_deps.R`, `examples/`). See `assets/nmakit/README.md`.
- `assets/r/nma_14_publication_figures.R` — pipeline template that runs nmakit inside `06_analysis/`.
- `references/nma-figure-styles.md` — Lancet/BMJ figure conventions taken from published open-access NMAs, plus the beading plot (Chiang 2024).
- `references/nma-results-interpretation.md` — how to read each figure, quality-flag rules, CINeMA-style rules, wording templates.
- `references/nmakit-data-format.md` — accepted input formats, column aliases, automatic validation and repair.
- `scripts/evidence_profile.py` — per treatment vs the reference: number of direct trials, % of the estimate from direct evidence (netsplit), comparisons with no direct trial, share of trials with a restricted population (`--covariates` + `--restriction`), and position against the MID. Reads nmakit's `tables/` (or `--vs-ref` / `--netsplit` from any engine). Required at Stage 06 for NMA (`methods_gate.py`); quote it in the results and use it for CINeMA indirectness.
- `scripts/validate_nma_outputs.py` — accepts the outputs of each documented route (nma_01–10, arm-level Bayesian nma_15/16, nmakit) and reads the treatments from `05_extraction/nma_input.csv`, `round-01/extraction.csv`, `extraction.csv` or `06_analysis/nma_prepared_data.csv` (or `--input`). Node-splitting recorded as `failed` fails the check; a network with no closed loop passes it as not applicable by design. Also checks `06_analysis/nmakit/summary.json` (figure QC and quality flags) when present.

### Binary arm-level CSV for `nma_15_bayes_armlevel.R`

Supply `study,treatment,event,n` as the header of `05_extraction/nma_input.csv`.
Each row holds one study/treatment pair for a single outcome. Use an integer event
count from zero to the positive integer denominator, inclusive. If starting from the
provenance-aware extraction CSV, map `trial_id` to `study` and the harmonized `node`
to `treatment`. Use the event count and denominator for the same outcome and arm
(for example, `pcr_events` and `pcr_denominator`). Retain provenance in the extraction
CSV. The R entry point checks the model input before fitting.

## Validation

- Verify network is connected (`netconnection()` returns single component).
- Confirm Bayesian model convergence (Rhat < 1.05, effective sample size ≥ 400 for every parameter, visual trace plots). `nma_15` and `nma_16` stop on a run that misses the first two.
- Check inconsistency via ≥2 methods (node-splitting + design decomposition or UME model).
- Complete CINeMA assessment for all key comparisons.
- Ensure all figures exported at ≥300 DPI.
- Every figure has been rasterised and passed the figure review loop (independent reviewer vs published exemplars; `ma-publication-quality/references/figure-review-protocol.md`). Network graphs use the crossing-minimising node order; league tables show full treatment names wrapped to fit (abbreviate only names that cannot fit in 3 lines).
- If nmakit was run: `summary.json` status is `ok` (all figures pass QC), and every quality flag is either "no concerns" or reported in the results.
- Complete PRISMA-NMA checklist before manuscript submission.

## NMA Quality Checklist

- [ ] Network connectivity verified
- [ ] Network graph with node/edge sizing created
- [ ] Transitivity assumption documented (table of characteristics by comparison)
- [ ] Bayesian NMA fitted with convergence diagnostics (Rhat, trace plots, ESS)
- [ ] Empirical or vague priors documented and justified
- [ ] Node-splitting for local inconsistency
- [ ] Global inconsistency test (design decomposition or UME model)
- [ ] Net heat plot generated
- [ ] SUCRA rankings with rankograms computed
- [ ] League table with all pairwise comparisons (posterior medians + 95% CrI)
- [ ] Comparison-adjusted funnel plot created
- [ ] **CINeMA (GRADE for NMA) completed** — rate certainty per comparison
- [ ] Frequentist sensitivity (netmeta) in supplement
- [ ] Journal-style figures rendered and QC-passed (`nma_14_publication_figures.R`, style matched to target journal)
- [ ] PRISMA-NMA checklist completed

## Pipeline Navigation

| Step | Skill                   | Stage                       |
| ---- | ----------------------- | --------------------------- |
| Prev | `/ma-data-extraction`   | 05 Data Extraction          |
| Next | `/ma-manuscript-quarto` | 07 Manuscript Drafting      |
| Alt  | `/ma-meta-analysis`     | 06 Pairwise Meta-Analysis   |
| All  | `/ma-end-to-end`        | Full pipeline orchestration |

## Methods sources

`references/methods-audit.md` maps each methods choice in this module to its source in `references/methods.bib` (entries fetched from PubMed with `tooling/python/methods_bib.py`).
