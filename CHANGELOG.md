# Changelog

All notable changes to meta-pipe are documented in this file.

## [Unreleased]

- **Sixth round: the open bug issues, the leftovers of rounds 1 to 5, and what a rerun of `projects/tdxd-neoadjuvant-bc` on the new main turned up.** No new gate. Tests: `tooling/python/tests/test_round6_*.py`.
  - **Found by the rerun (search to full text):**
    - A paper found by two search rounds was screened twice, could get two decisions and was counted twice in the PRISMA flow. `run_multi_db_search.py` now removes from a round what an earlier active round holds (`multi_db_dedupe.py --known-bib`, listed in `dedupe.log`).
    - Scopus, Embase and Cochrane record keys ended in the record's position in the result list, so a rerun gave the same paper another RecordID. They end in a hash of the record's own identifier. **Keys of new searches differ from old ones.**
    - `resolve_screening_conflicts.py` replaced a third reviewer's decision typed into `Final_Decision`. A decision in `Adjudicated_Decision` + `Adjudication_Reason` is kept; the script reports how many final decisions on file it changed.
    - `.gitignore` dropped the search logs that the Stage 02 audit reads, so a project passed only on the machine that ran the search. `02_search/**/*.log` is tracked.
    - Nothing wrote `04_fulltext/manifest.csv`. `validate_pdfs.py` builds it from each active round's `included.bib`; `ai_screen.py --round` screens that round's database.
    - `unpaywall_fetch.py` wrote the text "None" for a missing PDF link and the downloader requested it.
    - Stage 04 in a clone without the git-ignored PDFs said every full text had changed after screening and asked for a re-screen, which would have erased the decisions. A registry record saved as a study's only report can now be included. `validate_extraction.py` accepts an arm-level sheet (several rows per study).
    - Full-text agreement: reports no reviewer could read (a fixed "unclear" written without a model call) are left out of kappa and counted separately. 81 of them had given kappa 0.88 from 5 real judgements.
    - `nma_16` saves the fits of the empirical-prior models; `nma_15` ends with an error when its figure script fails and removes figures of an earlier run when the script is absent.
  - **Searches that did not reach their end now exit non-zero** after writing their files (`scopus_fetch.py`, `ctgov_fetch.py`, `cochrane_fetch.py`, the `search` command of the PROSPERO, INPLASY and OSF clients). `cochrane_fetch.py` reads to an empty page (`--max-pages` default: no cap). PubMed E-utilities go by POST in batches (1,500 ids gave HTTP 414). A proxy refusal from Elsevier is reported as a network setting, not retried as a key problem.
  - **`build_queries.py` refuses a description sentence used as a search term** (more than 4 words cut from a description: 0 PubMed records, exit 0 before). Terms under `terms:` are never judged. The `pico.yaml` of `tdxd-neoadjuvant-bc` and `dlbcl-frontline-nma` is description-only and is refused; their queries were written by hand.
  - **Removed:** the two legacy PRISMA flow generators and their three guides (they drew "n = NA" and unreconciled counts, exit 0; `prisma2020_flow.R` is the one generator); the second `init_project.py` under `ma-end-to-end/scripts/` (its projects had no gate version, so failed assertions printed as warnings).
  - **Pairwise:**
    - Forest, funnel and leave-one-out labelled trials 1, 2, 3 (`studlab` was NULL); they show study names. Leave-one-out is written to `tables/`.
    - `12_meta_regression.R`: each coefficient has the wider of the Hartung-Knapp and conventional interval, the omnibus Holm P is given once per covariate, and Methods counts the covariates analysed.
    - `10_robustness.R`: trial sequential analysis uses the trials and the REML estimate of the primary model (a double-zero trial is left out). **PET-PEESE interval: the residual dispersion is not allowed below 1** (pipeline setting; trials that agree closely gave −0.51 to −0.49, now −1.28 to 0.29). This changes a round-1 decision.
    - `01_setup.R` no longer installs packages on every source; it writes `renv.lock` once and stops on a mismatch.
  - **NMA:** node-splitting models (`nma_15`) and meta-regression models (`nma_12`) are held to R-hat < 1.05 and effective sample size ≥ 400, and the run fails otherwise; `nma_16` gives no prediction interval for a fixed-effect fit and says the baseline risk of the absolute effects is taken as fixed; the frequentist fallback of `nma_18` reports the REML estimate with its Wald and prediction intervals, not quantiles of simulated draws; direct-evidence Hartung-Knapp intervals in `nma_06` and `nma_17` are never narrower than the conventional ones; `evidence_profile.py` no longer reads an empty restriction cell as "not restricted"; `consolidate_extraction.py` keeps the node of a registry arm and stops when the extracted arms hold another outcome.
  - **Figures:** nmakit measured text at 72 dpi and its QC looked only for ink on the edge, so labels cut off or printed over each other passed. Widths are measured at 600 dpi, margins hold the tallest label, and QC reads a second rendering with an unclipped border. Exchangeability figures wrap long legends. Estimates and tables are unchanged; figure sizes can change.
  - **Build and QA:** the length linter never ran in a real build (uv refused the call) and a missing benchmark was a warning; both now work and fail the build. `make check-stage STAGE=06` needs output in `figures/` and `tables/`, not the empty folders of a new project. `prisma_flow.py` no longer takes the PubMed count for all databases. `session_log.py`, `checkpoint.py`, `validate_pipeline.py` and `audit_screening_quality.py` no longer report success on nothing.
  - GitHub issues: fixed #72, #74, #80, #92 (drawing), #93, #96, #100, #102, #103, #104, #106, #107, #132 (in part); already fixed on main, now with regression tests: #75, #76, #77, #91, #98.
  - `projects/tdxd-neoadjuvant-bc` was rerun: see `projects/tdxd-neoadjuvant-bc/00_overview/RERUN_2026-12-30.md`.

- **Fifth audit round: 24 more fixes.** Tests: `tooling/python/tests/test_round5_*.py`.
  - **The primary 95% confidence interval changed.** It is now the wider of the Hartung-Knapp and the conventional random-effects interval (`03_models.R`, `10_robustness.R`, `10_hakn_prediction.R`). When trials agree closely the Hartung-Knapp interval alone can be far too narrow (five trials: −0.511 to −0.493, conventional −0.726 to −0.278), and nothing warned. The sources read (Jackson 2017, van Aert 2019, Röver 2015, Wiksten 2016) all support a correction and differ on which; the choice of this rule is a pipeline setting. It changes a result only when the Hartung-Knapp interval is the narrower one, and reaches subgroup and leave-one-out results. `tables/primary_interval.csv` shows both intervals and the one reported; `MA_HK_ADHOC=none` gives the old behaviour.
  - **Bayesian NMA that has not converged no longer produces results.** `nma_15` and `nma_16` (and `mp_bayes_nma()` / `mp_write()` in the package) require R-hat < 1.05 and effective sample size ≥ 400 for every parameter (pipeline settings); otherwise they keep the diagnostics, write no result table or figure, and exit non-zero. `nma_16` also refuses an input file that is not the fitted data, and its UME and prior models run the same chain length as the main model.
  - **Other defaults and required settings:**
    - Forest plots and model summaries show the random-effects model only (`common = FALSE`).
    - `10_robustness.R` with `MA_MEASURE=MD` needs `MA_TAU_SCALE`: priors meant for log ratios were applied to mean differences (posterior −14.1 where REML gives −17.9).
    - `map_network_nodes.py` has no default vocabulary (`--nodes-file` or `--builtin her2-neoadjuvant`).
    - `assess_rob2.py`, `extract_arms_llm.py` and `llm_extract_cli.py` send the whole report, up to `MA_LLM_SOURCE_CHARS` (default 150,000; was 14 pages / 40,000 and 8,000 characters), and write on the row when a source was cut.
    - `build_queries.py` keeps MeSH tags outside the quotes, keeps a list item as one term, and reads `comparator`, `interventions` and `outcome`; it stops when a concept would be lost. `"Breast Neoplasms[MeSH]"` in quotes found 2 records where the heading finds 391,625.
    - The diagnostic-accuracy fallback on non-convergence is two univariate random-effects logistic models, not the continuity-corrected approximation.
  - **Rerun if you used them:** queries built by `build_queries.py`; an Embase search (it was logged complete at 25 of 60 records); `dta_01` where the Model column said "Reitsma" for non-convergence; Bayesian NMA runs whose diagnostics table shows R-hat ≥ 1.05 or effective sample size < 400.
  - **Now stop or exit non-zero:** `resolve_screening_conflicts.py` (an advancing record missing from the corpus), `validate_extraction.py` (text such as "145%" or "1,234" in a numeric column), `embase_fetch.py` (a response with no result list), `ai_disclosure.py` (an unreadable log line), `build_manuscript.sh` (a citation in an included file that is not in `references.bib`), `prisma_flow.py --strict` (a box that is not the sum of its parts).
  - PRISMA flow: boxes add up per source (databases and other sources in separate columns), and an unreconciled diagram says so on the diagram.
  - AI-use disclosure: the log counts records with a usable answer, a task with none is not named in the Methods paragraph, and kappa between two AI reviewers is no longer worded as agreement with a human.
  - Retrieval: a PDF with no extractable text is not a retrieved full text. Extraction: assessments outside every time window are counted and listed.
  - Docs: twelve commands in the agent-team role prompts named scripts or flags that do not exist (the QA role never ran the claim audit); a test now checks every documented command against the real scripts. The docs no longer promise that double-zero studies are kept by a model that drops them. Robustness Methods text no longer claims ROB-ME and contour-enhanced funnel plots, which the script does not produce.

- **Fourth audit round: 32 more fixes, from the leads of round three and from running scripts no one had run on fixtures.** Tests: `tooling/python/tests/test_round4_*.py`.
  - **Defaults and required settings that changed:**
    - Prediction intervals (`10_hakn_prediction.R`, `10_robustness.R`) are now estimate ± t(k − 2) × √(τ² + the larger of the conventional and Hartung-Knapp variances). The two scripts used two different formulas, and the interval could sit inside the confidence interval. They are usually wider now, and "not estimable" below 3 studies. Pooled estimates and their confidence intervals are unchanged.
    - `assess_rob2.py` and `extract_arms_llm.py` take the outcome and the treatment nodes from the project (`pico.yaml`, `--outcome`, `--nodes-file`, `--no-nodes`) and stop without them. They used to assess every project for pathological complete response in HER2 trials.
    - nmakit gives no confidence rating unless all six CINeMA domains were judged; the automated run never judges reporting bias or indirectness, so `confidence` is "not rated" and BMJ-style forests are coloured by significance. A High/Moderate/Low taken from an earlier nmakit run should be withdrawn.
    - `nma_18_decision_threshold.R` requires `NMA_SMALL_VALUES` and `NMA_METRIC`; `nma_02_data_prep.R` stops on a contrast with no TE or SE unless `NMA_DROP_INCOMPLETE <- TRUE` (then listed in `nma_excluded_contrasts.csv`).
    - nmakit takes a treatment for the control only when its whole name is a control name ("soc" in "Isocarboxazid" used to match).
  - **Rerun if you used them:** a PubMed search with only `--mindate` or only `--maxdate` (NCBI ignores a one-sided limit; the search was not date-limited), `nma_18` run without its settings, meta-regression where the covariate file's study labels did not match (it reported "no variation"), `11_dose_response.R` (a fit that had not converged was reported).
  - **Now stop or exit non-zero:** `claim_audit.py` (any CRITICAL or HIGH issue), `check_reporting_completion.py` ("TBD", "No", an empty file), `methods_gate.py` Stage 08 (an empty GRADE table), `build_manuscript.sh` (no `index.qmd`; a failed snippet collection), `pdf_layout_audit.py` (a PDF with no text), `llm_extract.py` (an answer that is not JSON), `download_oa_pdfs.py` (an HTML page served as a PDF), `resolve_screening_conflicts.py` (an unknown decision label), `project_status.py` (project not found), `dta_01` (no test with two studies).
  - Pairwise: sparse binary data get a sensitivity table without continuity correction (`tables/rare_events_sensitivity.csv`: Mantel-Haenszel and a binomial GLMM; the primary model is unchanged); every robustness analysis that did not run is a row with its reason, and the Methods text lists only what ran.
  - GRADE suggestions: a domain nobody assessed is "Not assessed", not "Not serious", and the suggested level is then an upper bound; "all some concerns" is no longer "low risk of bias"; an Egger P value is not read when the study count is unknown.
  - Screening: an AI answer that is not one label, or an exclusion of a record with no abstract, goes to a person as `maybe` (pipeline setting).
  - Extraction and retrieval: an unreadable PDF is an error, not "No full text retrieved"; `llm_extract.py` sends the results pages (default `--max-pages` 20, was 5).
  - NMA: `nma_09` leave-one-out has a row for every study, fitted or not.
  - Gates: the review digest covers YAML, JSON and Python inputs; `length_lint.py` counts included files; `project_status.py` no longer counts an empty scaffold as a finished stage; a single-study diagnostic test is reported as not pooled.

- **Third audit round: 33 more results that looked normal and were wrong or never computed, found by running the templates and scripts on fixtures.** Tests: `tooling/python/tests/test_round3_*.py`. New `references/methods.bib` and `methods-audit.md` in `ma-screening-quality`, `ma-data-extraction` and `ma-diagnostic-accuracy`.
  - **Rerun if you used them:**
    - Pairwise: any model with a double-zero study (it entered as a spurious effect), `07_sensitivity.R` and `11_influence_diagnostics.R` (leave-one-out ran under the common-effect model), `04_subgroups_meta_regression.R` (the subgroup analysis was never fitted; one-study subgroups now share τ²).
    - NMA: `nma_14_publication_figures.R` run standalone (it assumed HR and lower-is-better), `nma_18_decision_threshold.R` on input holding all contrasts of a multi-arm trial, the `nma_10` summary table (the reference was left out of the ranking), nmakit confidence ratings where risk of bias was written as "High risk" or "Some concerns".
    - Diagnostic accuracy: `dta_01` wherever the Model column said "Reitsma" (a singular GLMM fit was discarded for a continuity-corrected approximation), and `dta_02` (a test with one study was decided by its prior; the default is now one SD common to all tests, `DTA_TAU=by_test` gives the old model).
    - GRADE inputs: `collect_analysis_stats.py` did not read `06_analysis/tables/`, read `p = 1.2e-03` as 1.2, and gave one test the P value of another.
  - **Now stop, or exit non-zero, where they used to finish quietly:** `dual_review_agreement.py` (records with one reviewer; `--allow-incomplete` for a pilot), `collect_analysis_stats.py` (no outcome, or an unreadable risk-of-bias table), `assess_rob2.py` and `extract_arms_llm.py` (any failed record, after writing the CSV), `validate_extraction.py` (missing data dictionary), `select_timepoints.py` (two rows for one arm and time), `dta_02` (not converged), `09_validation.R`, `12_sof_table.R`, `nma_14` (no measure or direction), nmakit (unreadable risk-of-bias label).
  - Pairwise: double-zero studies are left out and recorded (`tables/excluded_double_zero.csv`); a study with no computable SMD stops the run; `06_tables.R` writes the study summary (it always stopped) and counts studies and participants correctly; `prediction_intervals.csv` holds this run only and names its scale.
  - Screening: kappa is "undefined", not 0 or 1, when both reviewers use one label; labels are compared without case; a 95% CI is reported.
  - Risk of bias: the RoB 2 overall judgement is derived from the five domains, and a missing domain is an error, not "Low".
  - Extraction: impossible counts and percentages are left blank and named; critical fields are read from any heading level; events greater than participants are flagged.
  - NMA: study counts in the network graph count studies, not contrast rows; `nma_07` and `nma_10` write their CSV tables when a PNG cannot be written; `evidence_profile.py` leaves an unknown direct share empty instead of 100%; `nma_17` no longer reports agreement for treatments with no direct comparison; nmakit reports checks that did not run as "not assessable" (mirrored in the `metapipe` package).
  - Quality scores: the readiness score reads the cross-reference report and the GRADE table as the pipeline writes them; `claim_audit.py` reads I² and P values however they are written and counts an Abstract number missing from the Results as an issue.

- **Second audit round: 20 open issues where a check passed, or a run finished, on input it should have refused.** Tests: `tooling/python/tests/test_round2_*.py`.
  - **Behaviour changes to know about:**
    - `build_manuscript.sh` fails on a lint error, accepts only an output written by this render, and refuses a `project.output-dir` other than `_manuscript` or `.`.
    - `llm_extract_cli.py` exits 1 when any record failed (after writing every record).
    - `nma_16_bayes_robustness.R` takes the reference and direction from the saved fit. A fit saved before this change has no recorded direction: set `NMA_SMALL_VALUES` or rerun `nma_15`.
    - Full-text votes are tied to the file they were made on (two new SHA-256 columns). When the file is replaced, the votes and any adjudication of them are cleared and kept in `04_fulltext/fulltext_decisions_superseded.csv`.
    - `hash_artifacts.py` now covers all of `06_analysis/nmakit/`: a review digest recorded earlier for a project with nmakit output must be recorded again.
  - Topic scan: a failed or empty ESummary record is `UNKNOWN` (#71); a competing record with no title, status or date needs adjudication (#95); `--only` that selects nothing is an error (#94); a PROSPERO search over the 1,000-record cap is split by year and reconciled (#79).
  - Search: Scopus placeholder and repeated records make the search incomplete; the EID is kept (#97).
  - Screening and extraction: the conflict resolver reads the selected round's corpus (#73); a source row that cites nothing is not a source (#87); an LLM answer of the wrong JSON shape is a per-record error (#90); votes on a replaced full text are set aside (#101); a report linked to two studies fails Stage 05 as it fails PRISMA (#105).
  - NMA: nmakit stops when cleaning labels would merge two treatments (#81) and on fractional event counts (#89); `nma_15` stops on an unknown model, prior or direction and records the prior it fitted and what node-splitting did (#88); `nma_16` keeps the saved fit's reference and records a failed UME or prior model (#99); `validate_nma_outputs.py` accepts the arm-level and nmakit routes (#78). The same changes are in the `metapipe` package.
  - Manuscript: lint errors fail the build (#85); citations with a locator are read by key (#82); a stale PDF or an empty `--formats` is rejected (#83); the review digest covers nmakit tables and figures (#84); "studies included" in the traceability table comes from full-text decisions (#86).
  - LLM backend: a status code such as 529 inside a file path no longer makes an error look transient.

- **Audit of scripts that ran cleanly and gave a wrong result, no result, or a gate that did not block.** Every fix has a regression test (`tooling/python/tests/test_silent_failures.py`) and a methods source in the module's new `references/methods.bib`; `references/methods-audit.md` in each module maps decision to source.
  - **Rerun if you used them:** pairwise `02_effect_sizes.R` (effect direction came from row order; all outcomes were pooled into one model), `10_robustness.R` (wrong "P(beyond MID)" for higher-is-better outcomes; PET-PEESE interval too narrow), `nma_05_inconsistency.R` (the heterogeneity Q was read as the inconsistency Q), `nma_06_forest_plots.R` ("Favours" labels ignored the direction of benefit), `nma_11_cnma.R` (an active drug could be set as the inactive treatment), any gemtc prior taken from the old Turner table in `nma-r-guide.md`, and `auto_grade_suggestion.py` ("Not serious" counted as a downgrade, non-randomised designs started High, outcomes without statistics were printed as their starting level).
  - Pairwise: `02_effect_sizes.R` names the comparator (`arm_role`, `MA_CONTROL_ARM` or the arm label) and pools one outcome (`MA_OUTCOME_ID`), and stops when it cannot. `08_bias.R` runs Peters' test on the counts (it stopped at 10 or more studies), uses the Pustejovsky-Rodgers test for SMD, and says "not done" below 10 studies. `10_hakn_prediction.R` no longer calls the unexported `update.meta()` and now writes the prediction intervals. `10_robustness.R`: the MID is a distance on the side of benefit; PET-PEESE is weighted least squares with a t interval. `hakn = TRUE` (deprecated) is now `method.random.ci = "HK"`.
  - NMA: `nma_04_models.R` stopped at the gemtc network, so `nma_05` to `nma_13`, which source it, had never run to the end. Fixed there: gemtc relative-effect rows (baseline rows, multi-arm baseline SE), effective sample size, DIC comparison, a NULL reference treatment, and the Turner prior labels and call. Then `nma_05` (Q rows by name; node-splitting table), `nma_06` (labels; one direct-evidence forest per comparison in place of the same plot saved under each name), `nma_07` (rankogram), `nma_08` (funnel order), `nma_10` (P-score definition), `nma_11` (additivity test and interaction model now run), `nma_13` (no "supports transitivity" from a non-significant test), `nma_01` (JAGS detection). `validate_nma_outputs.py` no longer prints "valid for publication" when checks failed.
  - GRADE (`auto_grade_suggestion.py`): parsing and starting level fixed; the null value follows the effect measure; no asymmetry test below 10 studies; an outcome is matched by whole name only; a missing `--stats` file stops the run. Rules that are this pipeline's heuristics are labelled as such.
  - Deduplication (`multi_db_dedupe.py`): records that share a DOI or a PMID are one record; a DOI-only and a PMID-only copy join on title and year; `doi:` and `dx.doi.org` prefixes are normalised.
  - References: six PMIDs cited in code and in the GRADE guide belonged to unrelated papers. New `tooling/python/methods_bib.py` (`add` fetches an entry from PubMed by PMID, `check` compares every entry with PubMed, `cited` checks that code cites only PMIDs in the module's bib).
  - Not changed: `nma_15`/`nma_16` (issues #88, #99), `check-stage.sh` Stage 06 (issue #74; open PR #126 edits the same lines), `collect_analysis_stats.py` (column names of one project).

- **Meta-regression now runs, and cannot be skipped silently.**
  - Fixed: `nma_12` and `nma_13` called `netmetareg()` with a formula interface netmeta does not have. It only warned and returned the unadjusted network, so every covariate looked like it had no effect. Results from the old scripts should be rerun. The old `04` template called `update.meta()`, which `meta` no longer exports.
  - New `ma-meta-analysis/assets/r/12_meta_regression.R` (metafor, REML + Hartung-Knapp, permutation and Holm P values) and a rewritten, standalone `nma_12_meta_regression.R` (gemtc, shared interaction). Both read the covariates from the protocol and write a row for each: fitted, or why it could not be.
  - `analysis_plan.meta_regression:` in `pico.yaml`; the methods gate checks the plan (01), the results (06) and the manuscript (07). Required for new projects (`gate_version: 3`); older projects are checked only if they add the block.
  - Guide: `ma-meta-analysis/references/meta-regression.md`.
  - Fixed: both scripts failed to read a protocol with non-ASCII text (such as `≥`) in the C locale.
- **Example projects fixed and cleaned up.**
  - All three now plan, run and report meta-regression (`06_analysis/run_meta_regression.sh`). `tdxd-neoadjuvant-bc`: hormone receptor status, year and China-only conduct, all too imprecise to show or exclude an effect. `ici-breast-cancer` (5 trials) and `dlbcl-frontline-nma` (7 trials): recorded as not estimable.
  - `ici-breast-cancer`: the R scripts read files that did not exist and now run; wrong pooled counts, heterogeneity statistics, table weights and DOIs corrected; modelled absolute survival benefits replaced by observed KEYNOTE-522 rates; the claim that the data validate pCR as a surrogate removed. Open: superseded GeparNuevo results and a missing IMpassion031 OS hazard ratio, listed with their effect in `09_qa/source_check.md`.
  - `ici-breast-cancer`: byte-identical duplicates, stub READMEs, copied framework scripts and the generated `INDEX.md` removed; result tables moved to `06_analysis/tables/`.
  - `tdxd-neoadjuvant-bc`: supplementary table S10 and table 2 now show the CINeMA indirectness ratings the Methods describe; four figures needed to render the manuscript are tracked; Word, HTML, PDF and LaTeX files rendered again.
- **Manual database exports (CINAHL, CENTRAL)**: `ma-search-bibliography/scripts/import_export.py` loads a hand-exported `.bib` or `.ris` into a search round. Deterministic (no network, LLM or clock; output does not depend on export order) and fail-closed on count mismatches, unparsable, untitled or repeated records. `run_multi_db_search.py --manual-source` audits, merges and counts it with the API databases.
  - **AI-use restriction**: these records default to `ai_use = restricted`, carried through dedupe, enrichment and the screening database (`AIUse`). `ai_screen.py` and the abstract fallback of `extract_arms_llm.py` never send them to an LLM.
  - `multi_db_dedupe.py` now folds a record without DOI and PMID into its one identified copy with the same title and a year within one. Before, such records were always counted as unique. Merged counts can drop in rounds that hold records without identifiers.
- **Stage assertions** (`ma-end-to-end/scripts/stage_assertions.py`): 16 data-integrity assertions, each with an ID, rule and fix, run at the stage that produces the data (02 search, 03 screening, 04 full text, 05 extraction, 08 certainty/RoB, 09 reporting) instead of only in the Stage 10 report. New: dual review and kappa >= 0.60 at screening, impossible extracted numbers, a source location for every study, risk of bias for every study. Enforced by `make check-stage` and the Stop hook for new projects (`gate_version: 2`); older projects get warnings. Catalogue: `ma-end-to-end/references/assertion-catalogue.md`; every assertion must have a seeded-defect test.
- **Methods contract and content gates**, from the adhesive capsulitis NMA (Meng, BMJ 2026;395:e101057) and an audit of three other BMJ NMAs against the same checklist:
  - `analysis_plan:` in `pico.yaml` (template updated): reference, each outcome's measure and MID with source, time-point windows and selection rule, harms outcomes, restricted populations, software.
  - `ma-end-to-end/scripts/methods_gate.py` checks content at Stages 01, 05, 06, 07 and 08 (time points chosen by the rule, evidence profile present, wording matched to certainty, "clinically meaningful" only with a MID, safety claims with the "not reported is not absent" caveat, indirectness rated, software versions and a data statement). It runs inside `make check-stage`, in the Stage 10 report, and as a Stop hook (`tooling/hooks/methods-gate.sh`) that blocks only when work moved past a failing stage.
  - `ma-data-extraction/scripts/select_timepoints.py`: one assessment per trial, outcome and window (arms of a trial at the same time), timing-imbalance report by treatment, alternative-rule datasets for sensitivity.
  - `ma-network-meta-analysis/scripts/evidence_profile.py`: per treatment vs the reference, direct trials, % direct evidence, no-direct flags, restricted-population share, position against the MID.
  - The three example projects now pass: `tdxd-neoadjuvant-bc` rates CINeMA indirectness (`nma_07_indirectness.R`; no confidence rating changed) and states the China-only applicability limit; `ici-breast-cancer` drops "clinically meaningful" claims made without a MID and adds the harms caveat; `dlbcl-frontline-nma` adds an evidence profile and a harms section from double-extracted, quoted trial data.
- Generate quickstart guides from project inputs and check skill links, the Python lockfile, and the screening CLI in CI.
- Validate arm-level inputs before R analysis and deduplicate metadata lookups within each API run.
- Document isolated reviewer worktrees and add a runnable published-result replication.
- **PDF layout audit** (`ma-publication-quality/scripts/pdf_layout_audit.py`): after every PDF render, checks the PDF's glyph boxes for overprinted text (long tables whose overflow rows Typst piles on top of each other at the page foot), text off the page or below the page number, and over-wide tables; rasterises flagged pages with the offending text boxed in red plus a contact sheet into `09_qa/pdf_layout/`. Fails `build_manuscript.sh --render`, `make check-stage STAGE=07` (when a PDF exists) and the Stage 10 submission gate. Fix, re-render and re-run until it passes.
- **Typst long-table fix**: Quarto emits captioned tables as figures of kind `"quarto-float-tbl"`, so the template's `figure.where(kind: table)` breakable rule never applied. The template now makes `quarto-float-tbl` figures breakable and sets table cells ragged (`justify: false`) at 9 pt; new lint rule **L017** (`lint_qmd.py`, auto-fixable) flags a `typst:` format block without the breakable rule.
- **End-to-end run fixes (#109–#114)**, from the `fl-chemo-free-celestimo` test run:
  - `pubmed_fetch.py` exports NCBI Bookshelf records (`PubmedBookArticle`) as `@book` instead of dropping them, retries any PMID esearch counted but efetch never returned, and logs the rest as `unretrievable_ids` with `esearch_count` instead of aborting; `--strict` keeps the old hard failure. `search_audit.py` shows those IDs in the source's issue column (#109).
  - `scopus_fetch.py` retries timeouts, dropped connections, 429 and 5xx with exponential backoff (`--timeout`, `--retries`, `--backoff`). If a page still fails, it writes the records fetched so far and a log with `complete: False`, `error` and `next_start`, then exits non-zero (#110).
  - `build_queries.py --pico` accepts PICO elements as plain strings, lists, or `description` / `name` / `terms` mappings, so the Stage 01 `pico.yaml` feeds it directly (#111).
  - `setup.sh` finds uv in `~/.local/bin`, sets `TMPDIR` on a small `/tmp` and `TAR_OPTIONS=--no-same-owner` as root in a container, retries a failed R install once and ends with a warning summary. `r_deps.R` retries the rjags 4-16 build for JAGS 4 and falls back to the repository binary. ENVIRONMENT_QUICK_START documents the `pcnetmeta` / `MBNMAdose` Bioconductor gap (#112).
  - The Stage 10 gate (`final_qa_report.py`) stamps its report with `Generated:`, marks checks whose inputs are not generated yet as `PENDING` (with the command that writes them), and reports `INCOMPLETE` rather than `BLOCKED` when nothing failed on content. PRISMA failures now name the mismatched record IDs and count sources, and GRADE failures name the row, outcome and missing field (#113).
  - `import_keys_csv.py status --require NAMES` exits 3 with a fix-it message (names only) when a key is missing. `run_multi_db_search.py` checks the keys for the selected databases before it searches anything. The api-keys skill documents which delegated sessions inherit `.env` (#114).
- **Muse connector route in the api-keys skill** (#116): for agent-side PubMed/Scopus searches, the user enters the key on the Secure Vault API-access page (not the website-login form). The skill gives the provider slugs, hosts, schemes and key placement, a read-only verification call for each (retry PubMed once on timeout), the two-track limitation (a connector credential never reaches `.env`, so Stage 02 still needs the key sheet or `op://`), and what to do when a user pastes a key into the chat: stop, don't use it, rotate it.
- **Manuscript and PRISMA fixes from the end-to-end run (#118–#122)**:
  - New `ma-manuscript-quarto/scripts/rendered_crossrefs.py` reads a rendered PDF/HTML/DOCX for literal `?@tbl-` / `?@fig-` / `?@sec-` references. `build_manuscript.sh --render` and the Stage 10 gate fail on any. Lint rule **L018** (auto-fixable) finds a `: Caption {#tbl-x}` line separated from its table by the footnote paragraph, the cause of `?@tbl-x` (#118).
  - Lint rule **L019** flags a figure whose height plus caption exceeds the text block. Height comes from `height=`/`width=` or the image's aspect ratio; page size, margins and font size come from `index.qmd`. Figure review item 10 (rendered-PDF page fit) is now required before a round is complete (#119).
  - `prisma_flow.py` accepts reports from other sources (hand-search, citation lists) declared in `04_fulltext/other_sources.csv` (`record_id,source`): screening include/maybe + other sources must equal the full-text decisions. They are reported per source, and a record the database search also found is rejected (#120).
  - `build_manuscript.sh` checks `uv.lock` once. If it is out of step, it names the mismatch and the fix and runs with `--frozen` instead of failing every step. A length-lint step that cannot run is reported as such, not as a length failure. L018/L019 block the build (#121).
  - `claim_table_check.py` names each mismatched value and fails when a claim's source cell is already rounded to one more decimal that ends in 5, where double rounding can misreport it (1.0645 → 1.065 → 1.07). The manuscript skill documents "round once, from the exact estimate" (#122).

## [v2026.12.09-105cff7](https://github.com/htlin222/meta-pipe/releases/tag/v2026.12.09-105cff7)

### Added
- **Cross-registry grouping in the topic competitor scan**: a review registered in more than one of PROSPERO / INPLASY / OSF is now reported once. Records from different registries are grouped when their titles are near-identical (normalised, token overlap ≥ 0.8 and sequence similarity ≥ 0.88, registered within 2 years) or when one title cites the other's registration number. The group is listed under its PROSPERO (else INPLASY) record with `also_registered_as`; an adjudication of any ID applies to the whole group; an OSF copy takes its status from a PROSPERO/INPLASY copy instead of being assumed ongoing (so a completed PROSPERO review is not resurrected by its OSF copy); a blocked group is not listed again for adjudication. `opportunities.csv` gains `registrations_high_unique`. On the four example topics it merged one real duplicate (CRD420261325755 = OSF:43cyk) and no false pairs
- **OSF Registries in the topic competitor scan** (`ma-topic-intake/scripts/osf_client.py`): the Stage 00 scan now covers all three common SR/MA protocol registries (PROSPERO, INPLASY, OSF). Read-only over `api.osf.io/v2/registrations` with its own positive control (`OSF:apwef`). OSF's title filter is a single substring and `date_registered` is not filterable, so the scan runs one title search per condition synonym on `date_created` (window widened by a year) and judges recency on the registration date. OSF has no review-status field: a recent, non-withdrawn SR/MA registration (by title or template) counts as ongoing and can block (`HOLD_OR_REJECT`); primary-study preregistrations cap at PARTIAL. A condition synonym too broad to retrieve (e.g. the acronym `CIT`) is narrowed to title searches per intervention synonym, which is complete for blocking (HIGH) matches; any failure or remaining truncation is `UNKNOWN`. Adjudication keys `OSF:<id>`; `opportunities.csv` gains `osf_hits_high`
- **INPLASY in the topic competitor scan** (`ma-topic-intake/scripts/inplasy_client.py`): the Stage 00 scan now searches [INPLASY](https://inplasy.com/projects/) as well as PROSPERO, so a topic registered only on INPLASY is caught. Read-only, over the site's public WordPress search (`/wp-json/wp/v2/pages`, total from `X-WP-Total`); parses both the 2020–2025 and the 2026 page layouts (accession, title, review status) and drops the bimonthly listing pages. WordPress search has no OR, so the scan runs one AND-search per condition × intervention synonym pair (plus condition-only within the registry window) and unions them; `setting` is applied to titles locally, not in the search, to keep the call count down Same fail-closed contract as PROSPERO: its own positive control (`INPLASY202030017`), and any failure, unparseable page or truncation makes the decision `UNKNOWN`. Ongoing, recent, comparative INPLASY protocols block a topic (`HOLD_OR_REJECT`) exactly like CRD records; adjudications accept `INPLASY…` keys; `opportunities.csv` gains `inplasy_hits_high`

## [v2026.12.09-bc89634](https://github.com/htlin222/meta-pipe/releases/tag/v2026.12.09-bc89634)

### Fixed
- **`bib_subset_by_ids.py`**: fixed `TypeError: object of type 'BibDatabase' has no len()` crash when printing loaded entry counts, and removed redundant unclosed non-UTF-8 file read
- **`nmakit.R` / `metapipe::mp_nma()`**: automatically completes missing pairwise contrasts for multi-arm contrast-level trials given in standard `k - 1` trial-reference format (e.g., 3-arm oncology HR RCTs) using `TE_ab = TE_a0 - TE_b0` and positive-definite shared-arm variance `0.5 * min(seTE^2)`, with a transparent diagnostic note in `issues`
- **`nma_15_bayes_armlevel.R`, `nma_15_bayes_figures.R`, `nma_16_bayes_robustness.R`, `metapipe::mp_bayes_nma()`**: bijectively sanitize combination treatment IDs containing `+`, `-`, `/`, or spaces before `gemtc::mtc.network()` and restore original names in all outputs and figures; replace unescaped regex prefix stripping with fixed-prefix slicing; add `NMA_ADAPT`/`NMA_ITER`/`NMA_THIN` env overrides and warn when `max R-hat > 1.05`
- **`validate_nma_outputs.py`**: recognize `treat1`, `treat2`, and `comparator` columns in contrast-format `extraction.csv`
- **Quarto Typst template (`ma-manuscript-quarto/assets/quarto/index.qmd`)**: enable `#show figure.where(kind: table): set block(breakable: true)` so multi-row clinical tables break cleanly across PDF pages instead of clipping
- **Workflow & methodology gates**: added Prior-Review/Novelty and Time-Zero/Estimand alignment checks to `feasibility-checklist.md`, explicit `registration:` block to `pico-template.yaml`, Step 1c Prospective Registration Gate & Cochrane-tier search/safety guidance to `ma-end-to-end/SKILL.md`, and sparse/star-network heterogeneity prior guardrail to `ma-network-meta-analysis/SKILL.md`

### Added
- **Topic competitor scan** (`ma-topic-intake/scripts/topic_competitor_scan.py`, Stage 00 Step 0): searches PROSPERO protocols and PubMed SR/MA/NMA of the last 3 years for each candidate topic in a YAML file and writes an opportunity database (`scan.json`, `opportunities.csv`, `report.md`) with a fail-closed decision: `UNKNOWN` (any search failed, was truncated, or the registry positive control failed) → `HOLD_OR_REJECT` (ongoing, recent, comparative protocol overlaps) → `REJECT` (equivalent review published after the newest key trial, or a manual gate false) → `PENDING_REVIEW` (unadjudicated flagged records or open gates) → `GO`. Human adjudications (`overlap` / `different`) per CRD/PMID are kept in the YAML. Wired into `ma-topic-intake/SKILL.md`, the feasibility checklist and `brainstorm-topic`
- **`prospero_client.py`**: read-only PROSPERO client and CLI (`health`, `get`, `search` with year/status filters, JSON/CSV/RIS export), a Python port of the public-discovery part of [PROSPERO-MCP](https://github.com/erichuang777777/PROSPERO-MCP) (ISC). Unlike the original it raises on every failure instead of returning an empty list, including two cases found in live testing: a `term`/`actual` mismatch makes PROSPERO return every recent record, and anonymous `record/checksimilarrecords` answers HTTP 200 with `status: error`
- **`metapipe` R package** (`packages/metapipe/`, optional): the stable NMA code as functions. `mp_nma()` = nmakit's one-call frequentist NMA (figures, league table, ranking, CINeMA-style checks, report); `mp_bayes_nma()` + `mp_write()` + `mp_bayes_figures()` = `nma_15_bayes_armlevel.R` + `nma_15_bayes_figures.R` (parallel, seed-reproducible chains). `make metapipe` installs it, `make metapipe-test` tests it. Nothing in the pipeline depends on it: the scripts stay the reference implementation, and `tests/test_metapipe.py` runs both on the same data and fails if any table, summary or PNG differs (PDFs compared page by page). `R/nmakit.R` is generated from the asset by `tooling/setup/sync_metapipe.sh`

### Performance
- **Parallel LLM steps**: `ai_screen.py` (abstract and full text, single and batched), `assess_rob2.py`, `extract_arms_llm.py` and `llm_extract_cli.py` run `MA_LLM_CONCURRENCY` / `--workers` calls at once (default 6) through `llm_backend.map_ordered`. Results are applied in input order, so the output files are byte-identical to a serial run (tested). Measured on 24 real abstracts: 119 s serial vs 22 s parallel, decisions identical
- **Retries**: transient backend failures (timeout, 429, 5xx, overload, dropped connection) are retried with exponential backoff and jitter (`MA_LLM_RETRIES`, default 2); permanent errors fail at once. A subprocess timeout is now reported as an LLM error instead of crashing the step
- **R**: `nma_16_bayes_robustness.R` fits the UME and the two empirical-prior models in parallel; `nma_15_run_sensitivity.sh` defaults to one job per CPU core. Every forked fit has its own fixed seed, so serial (`NMA_PARALLEL=no`, or Windows) and parallel runs give identical numbers
- **Parallel MCMC chains** `ma-network-meta-analysis/assets/r/nma_parallel_chains.R`: `mtc_run_par()` is a drop-in for `gemtc::mtc.run()` that runs each chain in its own process with the initial values and JAGS seed it would get serially; `with_parallel_chains()` does the same for models gemtc fits internally (node-splitting). Same draws up to floating-point rounding (largest difference 2e-15; every table identical as text). Main fit 8.7 s → 2.7 s; `nma_15` end to end 61 s → 34 s. The trace figure labels each parameter once instead of each draw (figures 12.5 s → 9.7 s, PNG byte-identical)
- **Reproducible Bayesian fits (fix)**: rjags seeded every chain from the clock unless the inits carried `.RNG.seed`, so `set.seed()` never made gemtc or pcnetmeta runs repeatable, and two runs of `nma_15` gave slightly different numbers. `nma_15`, `nma_16` and `nma_17` now give each chain a seed drawn from R's RNG, so `NMA_SEED` reproduces every table exactly (verified: two runs, and serial vs parallel, byte-identical). Measured on the T-DXd network: `nma_15` 52 s → 42 s, `nma_16` 31 s → 16 s
- **Own R dependency tool** `tooling/setup/r_deps.R` with one manifest `tooling/setup/r-packages.txt` (groups core, manuscript, nma, methods; required / optional / GitHub). Posit Package Manager binaries on Linux and CRAN binaries on macOS/Windows (never compiling silently), one parallel install of everything missing, presence checks that never load a package, one retry, and the special cases of the old module installers (rjags matched to the JAGS major version, netmeta 2.9-0 fallback, libglpk hint, GitHub-only tsaskill). Measured on a clean library (Ubuntu 24.04, 4 cores), the 11 core packages and their dependencies:
  - old `setup.sh` path (source from cloud.r-project.org, serial): **1,173 s, and it failed** (`fs` did not compile, so `gt` would not load)
  - `r_deps.R --groups core,manuscript` (21 packages, 117 with dependencies): **44 s, all load**
  - `r_deps.R --check`: 0.25 s; a run with nothing missing: 0.2 s
  - `setup.sh`, `setup_r_environment.R`, `install_nma_r_deps.R` and `install_methods_r_deps.R` now all go through it (the last three are thin wrappers kept for existing instructions); `make r-deps [CHECK=1] [GROUPS=...]`
- `verify_environment.sh` reported "ENVIRONMENT SETUP INCOMPLETE" whenever renv was not initialised, even with every package installed, and otherwise started ~16 R processes; it now runs one `r_deps.R --check`
- `extract_pdf_text.py` serialises pdfplumber parsing behind a lock so it is safe to call from worker threads

### Added
- **Methods best practices (2024–2026 literature)**, mapped to pipeline steps in `ma-end-to-end/references/methods-best-practices.md`: estimand + MID in the protocol, Core GRADE and minimally contextualised NMA conclusions, ROB-ME template, zero-event defaults, threshold analysis (`nmathresh`), population-adjustment decision tree (ML-NMR / MAIC / STC), RVE, E-values, ROBINS-E
  - `pico-template.yaml` gains `estimand:` (target population, summary measure, intercurrent events, MID, effect modifiers) and `certainty:` blocks
- **Pairwise robustness set** `ma-meta-analysis/assets/r/10_robustness.R`: REML+HK with prediction interval and Q-profile τ CI; Bayesian posterior P(benefit) / P(beyond MID) with half-normal τ priors (`bayesmeta`); trial sequential analysis as a supplement via `tsaskill` (htlin222/trial-sequential-analysis-skill); PET-PEESE, 3-parameter selection model, limit meta-analysis, trim-and-fill. Guide: `references/robustness-analyses.md`
- **Dose-response** `ma-meta-analysis/assets/r/11_dose_response.R`: Greenland-Longnecker, one-stage restricted cubic spline (Crippa 2019) primary, two-stage sensitivity, Wald test for non-linearity, GRADE Guidance 38 wording
- **NMA exchangeability check** `ma-network-meta-analysis/assets/r/nma_17_exchangeability.R` (Step 4b): arm outcome vs effect modifiers, trial risk by treatment, L'Abbé-type plot, contrast-based vs direct vs arm-based (`pcnetmeta`) vs naive estimates with disagreement flags (Tu & Hodges 2026; Elliott & Meyer example)
- **New module `ma-diagnostic-accuracy`** (Stage 06c): bivariate binomial GLMM with SROC confidence/prediction regions, LR±, DOR, per-1,000 consequences (`dta_01_bivariate.R`); Bayesian DTA network meta-analysis, Nyaga ANOVA model (`dta_02_nma_bayes.R`); QUADAS-3 / QUADAS-C / GRADE DTA / PRISMA-DTA guide
- **Manuscript integration**: every analysis script writes Methods/Results paragraphs with the real numbers to `06_analysis/manuscript_snippets/`; `ma-manuscript-quarto/scripts/collect_snippets.py` (run by `build_manuscript.sh` and `render_manuscript.py`) collects them and the supplementary figures into `07_manuscript/_generated/*.md`, which the Quarto scaffold includes. Snippets not included by any `.qmd` are flagged
- **RAISE AI-use disclosure**: `llm_backend.record_use()` logs every scripted LLM step to `00_overview/ai_use_log.jsonl`; `tooling/python/ai_disclosure.py` writes the supplementary disclosure (tools, models, records, AI-vs-human agreement and kappa) and a Methods paragraph
- `tooling/setup/install_methods_r_deps.R` installs the R packages for the new scripts (tsaskill from GitHub)
- Tests: `tooling/python/tests/test_methods_scripts.py` (AI log, disclosure, collector; R smoke tests on fixtures, skipped without R)

### Changed
- **Platform-agnostic pipeline**: runs with any coding agent (Claude Code, Codex CLI, Gemini CLI, Cursor, Copilot, OpenCode, Aider) or none; guide in `docs/AGENT_PORTABILITY.md`
  - `AGENTS.md` is the canonical instruction file; `CLAUDE.md` and new `GEMINI.md` are symlinks. It now states the conventions: `/ma-xyz` means "read `ma-xyz/SKILL.md`", and "subagent" or "web search" mean whatever the agent offers, with scripted fallbacks
  - New `tooling/python/llm_backend.py`: `ai_screen.py`, `assess_rob2.py`, `extract_arms_llm.py` and `llm_extract_cli.py` no longer hard-code `claude -p --model haiku`. `MA_LLM_BACKEND` selects `claude`, `codex`, `gemini`, `openai` (any OpenAI-compatible endpoint, including local Ollama/vLLM) or `cmd` (any stdin→stdout command); `auto` picks the first available. `MA_LLM_MODEL` sets the model. Unit tests in `tests/test_llm_backend.py`
  - Gates moved out of Claude hooks into plain scripts: `tooling/hooks/pipeline-progress.sh` (also fixed for Linux: it used BSD-only `stat -f`) and `tooling/hooks/check-stage.sh`. `.claude/hooks/pipeline-progress.sh` and `ma-agent-teams/hooks/task-completed.sh` are now thin adapters
  - New `Makefile`: `make status | progress | check-stage | lint-length | skills | llm-check | test`
  - `tooling/sync-skills.sh --target DIR` syncs skills into any agent's skills folder
  - Skills reworded: tool-neutral web search and subagents (screening, extraction, full-text, figure review, brainstorm); manual-team instructions for `ma-agent-teams`; setup and init messages say "open your coding agent"
  - `validate_skills.py` checks the canonical `ma-*/SKILL.md` modules instead of `.claude/skills/` copies; `validate_module_registry.py` and the environment tests check `AGENTS.md`

### Changed
- **Clean slate for forks**: the repository no longer carries the maintainer's working state
  - Removed `projects/gcsf-neutropenia/` (unfinished) and `docs/archive/` (internal phase reports). The CDK4/6 lessons-learned case study stays summarised inside `feasibility-checklist.md`
  - `projects/ici-breast-cancer/` keeps its analysis and manuscript but drops session status and progress notes, notes about building the framework, `_archive/`, and `08_documentation/`. That folder held stale snapshots of framework guides, including a nested `CLAUDE.md` that Claude Code would auto-load in place of the current instructions
  - Personal paths (`/Users/htlin/...`) replaced in 50+ docs and scripts. Shell snippets use `cd "$(git rev-parse --show-toplevel)"`; R scripts no longer `setwd()` to an absolute path; Python tools default to paths relative to the project
  - `.claude/settings.local.json` (personal permissions) is no longer tracked. Copy `.claude/settings.local.json.example` to enable agent teams. `.claude/CLAUDE.md` no longer describes a personal Telegram bot setup
  - Removed `tooling/bash/create_project_repos.sh` (created private repos for the maintainer's own projects)
- **README** rewritten for discovery: keyword-led summary, pipeline diagram and NMA figure showcase in light and dark variants (`<picture>` + `prefers-color-scheme`), descriptive alt text, both example projects, FAQ, single citation block. Images are regenerated by `tooling/scripts/make_readme_figures.R` (also writes a 1280×640 `social-preview.png`)

### Fixed
- nmakit: non-ASCII characters in R string literals (arrows, mid-line point, minus sign, CJK aliases) are now `\u` escapes, so they survive `Rscript` parsing the file in the C locale before the UTF-8 switch runs

### Added
- **`meta-pipe.skill` release on every update to `main`** (`.github/workflows/release-skill.yml`). `tooling/build-skill.sh` packs the modules, tooling, setup scripts and the `ici-breast-cancer` example (git-tracked files only) under a root `SKILL.md` router (`tooling/skill/SKILL.md`), validates it, and the workflow publishes it with a SHA-256 checksum as release `vYYYY.MM.DD-<sha>`
- **nmakit — journal-style NMA publication figures with an automated figure QC loop** (`ma-network-meta-analysis/assets/nmakit/`, template `nma_14_publication_figures.R`)
  - One call: data detection/validation → netmeta (REML) → P-score, SUCRA, P(best) and 95% rank intervals → quality checks → network graph, league table, forest plot, beading plot, netsplit, rankogram, funnel → styled XLSX league table → `report.md` (quality checklist, draft methods/results, legends) → `summary.json`
  - House styles copied from published open-access NMAs: `lancet` (Cipriani 2018; mid-line decimals, significance-coloured forest, navy-diagonal league table) and `bmj` (Karlsson 2024, Yao 2024; certainty-coloured boxed forest, two-tint league table). The beading plot follows Chiang et al. 2024. Rules are written down in `references/nma-figure-styles.md`
  - Figure QC loop: each figure is previewed, pixel-checked for ink touching the edge (clipping) and for excess white space, self-resized, then exported. This caught CJK labels that broke under Rscript's C locale and clipped network labels
  - Quality layer: design-by-treatment and node-splitting inconsistency (reported as "not assessable" in star networks, never as "no concerns"), comparison-adjusted Egger, leave-one-study-out ranking stability via an exact GLS re-fit (matches netmeta P-scores to 1e-4, ~100× faster than refitting), and a CINeMA-style pre-assessment with contribution-weighted RoB
  - Input robustness: arm-level long/wide, contrast-level, or effect + 95% CI columns (log scale for ratios); explicit `columns` mapping; flags near-duplicate treatment names (`R2-CHOP` vs `R2CHOP` in `dlbcl-frontline-nma`); disconnected-network handling
  - `validate_nma_outputs.py` gains an optional "Publication figures (nmakit)" check that reads `summary.json`
  - `selftest.R`: 33 regression tests
- Open-data extraction ladder — recovers arm-level trial data without institutional access, which is what most of a run outside a university network is otherwise missing
  - `tooling/python/extract_ctgov_arms.py` — per-arm outcomes and adverse-event counts from ClinicalTrials.gov results. Sponsor-reported primary data, often more complete than the paper: papers summarise safety, the registry tabulates every term with a numerator and denominator per arm
  - `tooling/python/extract_arms_llm.py` — arm-level extraction from the best available source per record, strongest provenance first
  - `tooling/python/consolidate_extraction.py` — merges registry and extracted arms by provenance rather than convenience
  - `tooling/python/assess_rob2.py` — RoB 2 from retrieved full text only; an abstract cannot support a risk-of-bias judgement and the script refuses to pretend otherwise
  - `ma-data-extraction/references/open-data-sources.md` — the five tiers, with measured coverage: on one review, 18 PDFs retrieved against 27 recoverable from Europe PMC, 8 of 27 registered trials with posted results, and 41% of included studies carrying an NCT id that appeared nowhere in the manifest
- `ai_screen.py --shard i/n` — stratified sharding so screening runs in parallel; the serial path measured 13.8 s/record, which is 21 hours for two reviewers over 2,756 records. With `merge_screening_shards.py`, which verifies the merged count equals the input exactly, because a lost record is a corrupted PRISMA flow
- `ma-search-bibliography/scripts/ctgov_fetch.py` — ClinicalTrials.gov as a searchable source
- `tooling/python/build_screening_database.py` — bridges Stage 02's BibTeX to the CSV `ai_screen.py` expects; nothing else in the pipeline did

### Fixed
- **Full-text screening was screening abstracts.** Downloaded PDFs were never read, so the full-text kappa measured nothing. Three defects compounded it: `exclude` was the fallback for a parse or retrieval failure, which turns infrastructure failure into an eligibility exclusion; 51 of 122 "PDFs" were HTML interstitials (a paywall returns a login page, not a 404); and the text was never extracted. All three produce plausible-looking numbers, which is why none of them surfaced until the outputs were read
- `ai_screen.py` reviewer-2 pass overwrote reviewer 1's column, silently halving an independent dual review while the kappa still computed
- `build_queries.py` emitted PubMed field tags into the Scopus query (`TITLE-ABS-KEY("Breast Neoplasms"[MeSH])`), which Scopus accepts silently and answers with nonsense
- `create_pdf_manifest.py` never mined NCT ids from titles and abstracts, leaving the column empty for every row
- `download_oa_pdfs.py` recorded an OA landing page with no direct PDF link as unavailable, under-reporting what is reachable
- `publication_readiness_score.py` used file size as a DPI proxy. The proxy points the wrong way: R's `png(res=300)` writes the right pixels and no `pHYs` chunk, so the file declares 72 dpi while being larger than `ragg::agg_png`, which declares 300. It now reads the chunk
- Three scoring bugs in `publication_readiness_score.py` that let it report 124/100

### Added
- Orchestration harness (`.demo/`) — drives a worker Claude Code pane through the pipeline from a second session over the [herdr socket API](https://herdr.dev/docs/socket-api/), one stage at a time
  - `preflight.sh` — 40+ checks that the environment can *finish* a run before it starts. Checks that things run rather than that they are installed: compiles a JAGS model through `rjags`, renders a PDF through Quarto, authenticates each API key live, and lints every prompt so a script path or CLI flag that does not exist is caught in seconds instead of mid-stage
  - `run.sh` — steps the worker through `steps.conf`. Completion is a sentinel file the worker writes **and** a verify command that inspects the artifacts, never the agent's status; liveness is the pane's revision counter, so the budget is an inactivity timeout rather than a wall clock; a worker that is genuinely stuck writes `<id>.blocked` and the run stops for a person
  - `steps.conf` — per-stage timeout and verify command. Verify checks content (a kappa in the agreement file, a confirmed analysis type in `pico.yaml`, a minimum figure count), not mere file existence
  - `prompts/` — one prompt per stage, with the standing rules re-sent on every step so they survive the worker's context compaction
  - `reset.sh` — archives a finished run and re-initializes the project; `--keep-search` carries the slowest, most rate-limited stage forward
  - `README.md` — the design rationale, written as the list of failures each guard exists to prevent
- `.claude/hooks/pipeline-progress.sh` — Stop hook that snapshots pipeline progress after every turn to `projects/<name>/.progress/` (`PROGRESS.md` stage board, append-only `progress.jsonl`, `status.json`). Documented in `.claude/hooks/README.md`, including why it must not be used for liveness: a session started before the hook was last edited keeps the old copy, and nothing outside that session can reload it

### Fixed
- Replace deprecated `datetime.utcnow()` with timezone-aware `datetime.now(timezone.utc)` across 13 files (29 call sites). Output string shape preserved (`...Z` suffix, no `+00:00`). Eliminates all pytest `DeprecationWarning`s
- `tests/test_project_status.py::test_all_stages_complete` — update fixture to create `04_fulltext/manifest.csv` matching the current validation lambda (was creating `round-01/unpaywall_results.csv` from an earlier schema)

### Added
- Sprint 3 of pipeline design fixes (#38)
  - `session_log.py append` subcommand — writes append-only provenance stamps to `09_qa/sessions/artifact_stamps.jsonl` (who/stage/deviations) and attaches to the active session when one exists
  - `ma-end-to-end/references/artifact-stamping.md` — documents the stage-exit provenance convention
  - Stage-exit stamping snippets wired into `ma-screening-quality`, `ma-data-extraction`, `ma-meta-analysis`, and `ma-manuscript-quarto` SKILL files
- Sprint 2 of pipeline design fixes (#38)
  - `init_project.py`: `--mode {strict,draft}` flag. Draft mode writes `.ma_meta.json` with `quality_mode: draft` and a `DRAFT_MODE.md` notice so fast-prototype runs are explicit and non-publishable
  - `tooling/python/project_meta.py`: shared helper that reads `.ma_meta.json` (single source of truth for project quality mode)
  - `validate_pipeline.py`: reads quality mode and reports unchecked items as NOTES (exit 0) in draft mode, FAILURES (exit 2) in strict mode; added `--json` output for programmatic consumers
  - `ma-data-extraction/templates/prognostic_factor.yaml` + `.md`: 19-field 2×2 extraction template for binary exposure → binary outcome studies. Plugs directly into `create_extraction_template.py`
- Sprint 1 of pipeline design fixes (#38)
  - `ma-search-bibliography/scripts/enrich_abstracts.py`: new abstract enrichment stage (Entrez → CrossRef → OpenAlex fallbacks) so dedupe.bib records reach screening with abstracts populated
  - `tooling/python/CLAUDE_CLI_FLAGS.md`: documents required `claude` CLI flags, minimum version (2.1.100), and the `--bare` + `ANTHROPIC_API_KEY` auth interaction
  - `scopus_fetch.py`: reports `opensearch:totalResults`, warns on silent truncation, adds `--strict-cap` flag
  - `ai_screen.py`: startup `_assert_claude_cli()` check verifies `--bare` and `--output-format` flags exist

### Changed
- `ai_screen.py`: `_invoke_claude()` now uses `claude -p --bare --output-format json` when `ANTHROPIC_API_KEY` is set, cutting per-call input tokens from ~10k → ~1.5k; falls back to non-bare with a one-time warning when only OAuth is available
- `ai_screen.py`: `META_PIPE_ROOT` resolved from `$MA_PIPE_ROOT` or module-relative path instead of hardcoded `/Users/htlin/meta-pipe`
- `tooling/python/pyproject.toml`: pinned `rapidfuzz`, `lxml` (biopython, bibtexparser, requests were already present); ran `uv lock`

### Fixed
- Fix hooks schema in `.claude/settings.local.json` (matcher + hooks array structure)

## [2026-03-24]

### Added
- Agent teams orchestration framework for parallel meta-analysis (#28)
  - Hook scripts for `TaskCompleted` and `TeammateIdle` events
  - Team spawn helper (`tooling/python/team_spawn_helper.py`)
  - Role-specific prompts in `ma-agent-teams/prompts/`
  - G-CSF neutropenia NMA test project for agent teams validation
- Academic and Non-Commercial Use License (English + Chinese)

### Fixed
- Verification script bugs (#26)
- `setup.sh` fails on macOS ARM: R package 'fs' requires cmake (#24)
- Missing file noted when creating new projects (#22)

## [2026-03-22]

### Added
- Peters' test for binary outcomes and low-power caveat in bias analysis
- Semi-automated GRADE with computed suggestions and rationale (#16)
- Stage 04b full-text eligibility screening (PRISMA item 16)
- CITATION.cff with Lin HT as first author (#14)
- Manuscript `.gitignore` and Vancouver citation style

## [2026-03-21]

### Added
- Manuscript scaffold, dashboard plan, and Python test suite
- Publish workflow to high-IF journal article (#9)

### Fixed
- League table heatmap not included (#3)

## [2026-03-19]

### Added
- `.gitignore` for ici-breast-cancer project
- Script to create GitHub private repositories

## [2026-02-17]

### Added
- Phase 2 enhancements (AI automation 95-98%)
  - `publication_readiness_score.py` — objective 0-100% score
  - `validate_nma_outputs.py` — NMA-specific validation (7 checks)
  - Enhanced `claim_audit.py` — overclaim detection (12 patterns)
  - `nma-completion-checklist.md` — 25-item pre-submission checklist

## [2026-02-08]

### Changed
- Migrated all projects to `projects/<project-name>/` structure
- Legacy data moved to `projects/legacy/`

## [2026-02-06]

### Added
- Initial release of meta-pipe
- Complete meta-analysis pipeline: 10 stages from topic intake to submission
- Skills: `ma-topic-intake`, `ma-search-bibliography`, `ma-screening-quality`, `ma-fulltext-management`, `ma-data-extraction`, `ma-meta-analysis`, `ma-network-meta-analysis`, `ma-manuscript-quarto`, `ma-peer-review`, `ma-publication-quality`
- End-to-end orchestration (`ma-end-to-end`)
- Module registry validation and management
- LLM-assisted data extraction tools (Stage 05)
- PROSPERO protocol generator, RoB 2 and ROBINS-I assessment tools
- Generalized PDF retrieval tools for systematic reviews
- Example project: ICI in triple-negative breast cancer (5 RCTs, N=2,402)
