---
name: ma-end-to-end
description: End-to-end AI-assisted meta-analysis pipeline orchestration from TOPIC.txt to final manuscript and reviewer responses. Use when the user provides a topic and wants the full meta-analysis workflow, tracking, and final paper.
---

# Ma End To End

## Overview

Coordinate the complete meta-analysis workflow, ensure every step is tracked, and produce a final manuscript with reviewer responses.

## Inputs

- `TOPIC.txt`
- Optional user constraints such as population, outcomes, time window, study types, or target journal.

## Outputs

- Standard project layout and all step artifacts described below.
- Final rendered manuscript in `07_manuscript/`.
- Reviewer notes in `08_reviews/`.

## Project Layout (Numbered)

Create a numbered top-level structure and keep every artifact in its step folder.

```
01_protocol/
02_search/
03_screening/
04_fulltext/
05_extraction/
06_analysis/
07_manuscript/
08_reviews/
09_qa/
tooling/python/   # uv project
```

## Environment Setup

1. Initialize Python tooling with uv inside `tooling/python/` using `uv init`.
2. Use `uv add` to manage dependencies for search and automation scripts.
3. Run Python scripts via `uv run` (do not call `python3` directly).
4. Use `uv tool` for any external CLI helpers that should be isolated.
5. Use R with `renv` inside `06_analysis/` for reproducible meta-analysis.

## Workflow

1. Read `TOPIC.txt` and produce protocol artifacts in `01_protocol/`.
   - Read from `projects/<project-name>/TOPIC.txt`
   - Use `/ma-topic-intake` skill
   - Write to `01_protocol/pico.yaml`, `01_protocol/eligibility.md`, `01_protocol/outcomes.md`, `01_protocol/search-plan.md`, `01_protocol/decision-log.md`
     1b. **Preliminary** analysis type: ≥3 treatments → `nma_candidate`, 2 treatments → `pairwise`.
   - Record in `01_protocol/pico.yaml` (L22: analysis_type.preliminary field)
   - Record in `01_protocol/analysis-type-decision.md` (Stage 1 section)
     1c. **Prospective Registration Gate** (before Stage 02 searches):
   - Register the protocol on PROSPERO or OSF and record `registration:` (`status`, `registry`, `id`, `date`) in `01_protocol/pico.yaml`; if running unregistered, explicitly set `status: not_registered` upfront and disclose it in Methods and Limitations.
2. Plan and run database searches, then save round-based `.bib` files in `02_search/`.
   - Use `/ma-search-bibliography` skill
   - Minimum: PubMed + Scopus (the pipeline minimum). For Cochrane/top-journal competitiveness, add CENTRAL, Embase, and trial registries (ClinicalTrials.gov / ICTRP) without language restriction, and plan extraction of serious adverse events (SAEs) and HRQoL alongside Grade ≥3 AEs where reported.
   - Write to `02_search/round-01/queries.txt`, `02_search/round-01/results.bib`, `02_search/round-01/dedupe.bib`, `02_search/round-01/log.md`
3. Screen titles and abstracts, record decisions, and generate included `.bib` in `03_screening/`.
   - Use `/ma-screening-quality` skill
   - Write to `03_screening/round-01/decisions.csv`, `03_screening/round-01/included.bib`, `03_screening/round-01/agreement.md`
     3b. **Analysis Type Confirmation Gate** (if `nma_candidate`):
   - Tally study designs, assess network connectivity and transitivity
   - If >30% single-arm → strongly consider downgrading to pairwise + pooled proportions
   - Confirm in `01_protocol/analysis-type-decision.md` (Stage 2 section)
   - Update `01_protocol/pico.yaml` (L23: analysis_type.confirmed field)
   - **Do NOT proceed to Stage 06 without confirmed analysis type**
4. Collect full texts and build a manifest in `04_fulltext/`.
   - Use `/ma-fulltext-management` skill
   - Write to `04_fulltext/manifest.csv`, `04_fulltext/*.pdf`
     4b. **Full-text eligibility screening** (PRISMA 2020 item 16 — mandatory).
   - Use `/ma-fulltext-management` skill (Stage 04b section)
   - Run `uv run tooling/python/ai_screen.py --project <name> --stage fulltext --reviewer 1`
   - Run `uv run tooling/python/ai_screen.py --project <name> --stage fulltext --reviewer 2`
   - Audit for quality: `uv run ma-end-to-end/scripts/audit_screening_quality.py --project <name>`
   - Compute kappa: `uv run ma-screening-quality/scripts/dual_review_agreement.py --file 04_fulltext/fulltext_decisions.csv --col-a FT_Reviewer1_Decision --col-b FT_Reviewer2_Decision --out 04_fulltext/ft_agreement.md`
   - Resolve conflicts, then only `FT_Final_Decision = include` rows proceed to Stage 05
   - Write to `04_fulltext/fulltext_decisions.csv`, `04_fulltext/ft_agreement.md`
5. Extract data into a normalized database in `05_extraction/`.
   - **Input**: Only studies with `FT_Final_Decision = include` from `04_fulltext/fulltext_decisions.csv`
   - Use `/ma-data-extraction` skill
   - Write to `05_extraction/extraction.sqlite`, `05_extraction/extraction.csv`, `05_extraction/data-dictionary.md`
6. Run meta-analysis in R with `renv`, generate figures and tables in `06_analysis/`.
   - Route by `analysis_type.confirmed`: `pairwise` | `nma` | `pooled_proportion` | `narrative`
   - Use `/ma-meta-analysis` skill for pairwise (always run `12_meta_regression.R` for the planned covariates)
   - Use `/ma-network-meta-analysis` skill for NMA
   - **NMA extensions** (run after nma_01-10 if applicable):
     - If combination treatments exist → `nma_11_cnma.R` (Component NMA)
     - Always for NMA → `nma_12_meta_regression.R` (covariates planned in `analysis_plan.meta_regression`; records why when one cannot be fitted)
     - Always for NMA → `nma_13_transitivity_tests.R` (statistical transitivity assessment)
   - Write to `06_analysis/*.R`, `06_analysis/figures/*.png`, `06_analysis/tables/*.csv`, `06_analysis/renv.lock`
7. Draft and render Quarto manuscript in `07_manuscript/`.
   - Use `/ma-manuscript-quarto` skill
   - Write to `07_manuscript/*.qmd`, `07_manuscript/index.html`, `07_manuscript/index.pdf`
8. Perform Reviewer 1 and Reviewer 2 checks and save notes in `08_reviews/`.
   - Use `/ma-peer-review` skill
   - Write to `08_reviews/grade_summary.csv`, `08_reviews/rob2_assessment.csv`
9. Maintain cross-step validation logs in `09_qa/`.
   - Write to `09_qa/pipeline-checklist.md`
10. Review the model-specific statistical sensitivity and robustness outputs against the protocol.
11. Use `scripts/run_robustness_checks.py` to summarize reviewer agreement and PRISMA counts, then fingerprint the artifacts. Completed certainty assessments are preserved.
12. Apply publication-quality checks (PRISMA/MOOSE, HK, influence, SoF, claim audit, crossref).
    - Use `/ma-publication-quality` skill
    - Write to `09_qa/claim_audit.md`, `09_qa/crossref_report.md`, `09_qa/reporting_checklist_audit.md`
13. Validate stage transitions with `scripts/validate_stage_transition.py` and store reports in `09_qa/`.
    - Use `scripts/validate_stage_transition.py`
    - Write to `09_qa/stage_transition_report.md`
14. Create checkpoints before major steps with `scripts/checkpoint.py`.
    - Use `scripts/checkpoint.py`
    - Creates `.checkpoint/` snapshots
15. **End result → always hint the user to share it.** When the pipeline reaches its end result (analysis complete, manuscript rendered, or submission package ready), end the report to the user with:
    > 💬 **Share it**: post your project to [Show and tell](https://github.com/htlin222/meta-pipe/discussions/categories/show-and-tell?discussions_q=is%3Aopen+category%3A%22Show+and+tell%22) — run `/post-to-discussion`, which uses your own `gh` login to propose the post.
    - Only hint; never post without the user asking. The post is made from the user's own `gh` account.

## Agent Teams (Parallel Mode)

When running with agent teams (automated in Claude Code with `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`; with any other agent, one session per role using `team_spawn_helper.py` prompts), the pipeline can leverage parallel teammates for independent stages.

### Parallelism Opportunities

| Phase      | Stages | Parallelism                            | Teammates                                        |
| ---------- | ------ | -------------------------------------- | ------------------------------------------------ |
| Foundation | 00-02  | Sequential (hard dependencies)         | protocol-architect → search-specialist           |
| Screening  | 03     | **Parallel** (dual independent review) | screener-a + screener-b simultaneously           |
| Processing | 04-06  | Sequential (each depends on prior)     | fulltext-manager → data-extractor → statistician |
| Synthesis  | 07-09  | **Parallel** (independent outputs)     | manuscript-writer + qa-auditor simultaneously    |

### How to Start

1. User says "create a team for [project]" or "start team mode"
2. Lead reads `/ma-agent-teams` skill for the orchestration playbook
3. Lead creates shared task list with 12 tasks and dependencies
4. Lead spawns teammates in phased order (see SKILL.md for details)
5. Hooks enforce quality gates at stage transitions

### Quality Gates (Lead Enforces)

- **Stage 03→04**: Screening kappa ≥ 0.60 (lead computes after both reviewers finish)
- **Stage 04→05**: FT screening kappa ≥ 0.60
- **Stage 05→06**: Extraction completeness (all included studies extracted)
- **Stage 06→07**: All figures ≥ 300 DPI and through the figure review loop (rasterise → independent reviewer vs published exemplars → fix → repeat until PASS; `ma-publication-quality/references/figure-review-protocol.md`)
- **Stages 09–10**: Complete reporting checklists, then pass the submission gate for the reviewed snapshot.

### Generate Spawn Prompts

```bash
uv run tooling/python/team_spawn_helper.py --project <project-name> --role <role-name>
```

See `ma-agent-teams/SKILL.md` for complete orchestration details.

---

## Resources

- `scripts/init_project.py` creates the numbered folder tree and a checklist.
- `scripts/run_robustness_checks.py` generates agreement statistics, a reconciled PRISMA flow, and artifact hashes.
- `scripts/validate_pipeline.py` enforces checklist completion before final render.
- `scripts/publication_readiness_score.py` reports checklist and artifact coverage (8 components): `uv run ma-end-to-end/scripts/publication_readiness_score.py --root projects/<name> --out 09_qa/readiness_score.md`.
- `scripts/final_qa_report.py` generates a final QA report and blocks on failures (includes the methods gate).
- `scripts/methods_gate.py` content checks against the protocol's methods contract (see Methods gate).
- `scripts/validate_stage_transition.py` validates continuity between stages.
- `scripts/checkpoint.py` creates and restores pipeline checkpoints.
- `scripts/hash_artifacts.py` computes SHA-256 hashes for reproducibility audit.
- `scripts/validate_module_registry.py` checks all scripts are documented across SKILL.md, AGENTS.md, and GETTING_STARTED.md.

## Methods gate

`scripts/methods_gate.py` checks content, not just files, against the methods contract in
`01_protocol/pico.yaml` (`analysis_plan:`; template in `ma-topic-intake/references/pico-template.yaml`):

| Stage | Fails when |
|---|---|
| 01 | no reference (NMA), outcome without effect measure or MID + source (or `mid: none` + reason), no time-point plan, no harms outcomes, no restrictions list, no software, no meta-regression plan (`meta_regression:` covariates, or `applicable: false` + reason; projects with `gate_version` 3+) |
| 05 | time points not chosen by the protocol rule (`select_timepoints.py`), unread times, arms of a trial read at different times without justification, extraction newer than the selection |
| 06 | NMA without an evidence profile (`evidence_profile.py`) or with a stale one; no harms result table; a planned meta-regression covariate that was not run, not extracted or failed |
| 07 | wording stronger than certainty ("effective" for low/very low), "clinically meaningful" with no MID, safety claims without the "not reported is not absent" caveat, time-point rule / MIDs / software versions / data statement / planned meta-regression missing, a treatment with no direct trial not called indirect, restricted populations without an applicability statement |
| 08 | a certainty row without an indirectness rating; a no-direct or mostly indirect estimate rated "no concerns" with no transitivity reason |

It runs inside `make check-stage` (Stage 01 always; later stages once the contract exists), in the Stage 10
report, and as an end-of-turn hook (`tooling/hooks/methods-gate.sh`; Claude Code `Stop` hook): the hook blocks
only when work has moved past a failing stage, so a stage can be worked on while its checks fail.

```bash
uv run ma-end-to-end/scripts/methods_gate.py --root projects/<name> --all --out 09_qa/methods_gate.md
```

## Stage assertions

`scripts/stage_assertions.py` checks that each stage's data are complete, consistent and traceable,
at the stage that produces them, instead of leaving it to the Stage 10 report. Each assertion has an ID,
a rule and a fix; the full list is the [assertion catalogue](references/assertion-catalogue.md).

| Stage | Fails when |
|---|---|
| 02 | search audit invalid, PubMed or Scopus incomplete, dedupe.bib empty or larger than what the databases returned |
| 03 | a record without one resolved decision; one reviewer missing; Cohen's kappa < 0.60; a reviewer conflict without a final decision |
| 04 | screening includes and full-text decisions do not reconcile; unresolved decisions, exclusions without a reason, unadjudicated conflicts; nothing included |
| 05 | an included report not extracted; impossible numbers (events > arm size, estimate outside its CI, SD <= 0, negative counts, P outside 0-1); a numeric column no rule covers (declare it in `05_extraction/column_roles.yaml`); a study without a source location |
| 06 | the analysis did not record its inputs, or an input changed after the run (`06_analysis/analysis_inputs.csv`, written by `tooling/r/mp_record_inputs.R`) |
| 08 | an incomplete GRADE row; an included study without a valid risk-of-bias judgement, matched by name (aliases in `05_extraction/study_map.csv`); a judged study that is not included |
| 09 | PRISMA checklist incomplete; PRISMA flow counts do not reconcile |

New projects (`gate_version: 3` in `.ma_meta.json`, written by `init_project.py`) are enforced by
`make check-stage` and the Stop hook; older projects get warnings. The Stage 10 report runs them for every project.

```bash
uv run ma-end-to-end/scripts/stage_assertions.py --root projects/<name> --all --out 09_qa/stage_assertions.md
```

## Submission gate

Run from the repository root. Stage 10 evaluates the current project and writes
`09_qa/final_qa_report.md` with a `Generated:` UTC timestamp. Its status is one of:

- `PASS`: every check passed.
- `INCOMPLETE`: no check failed on content, but inputs it reads are **not generated yet** (each is listed
  as `PENDING` with the command that writes it: `search_audit.json`, `08_reviews/grade_summary.csv`,
  `09_qa/artifact_hashes.json`, `09_qa/submission_review.json`, `09_qa/render_validation.json`).
  Generate them in the order below and rerun; do not treat this as a content failure.
- `BLOCKED`: at least one check failed on content. PRISMA and GRADE failures name the record IDs and
  GRADE rows to fix.

Anything other than `PASS` exits with status 2. The gate runs **last**: after steps 1–7 below, never
before the search audit and the artifact manifest exist. A report older than the files it cites is stale;
rerun it.

1. Complete `01_protocol/pico.yaml` with a dated registration decision and the confirmed analysis type. Specify the estimand and map each prespecified sensitivity scenario to its result path relative to `06_analysis/` in `sensitivity_scenarios`.
2. Retain each round's executed queries, export, dated log, `search_audit.json`, database counts, deduplicated bibliography and screening CSV. For a failed round replaced by a later rerun, keep its files and record the active replacement and reason in `superseded_search_rounds` in the protocol, for example `round-01: {replacement: round-02, reason: Truncated source export}`. Keep explicit `record_id,study_id` links in `05_extraction/study_map.csv` when multiple reports describe a study. A normalized extraction CSV can supply the same links.
3. Restore the analysis environment from `06_analysis/renv.lock`, run the analysis and sensitivity scenarios from archived inputs in a clean directory, and compare the regenerated results to the submission tables using the specified numerical tolerances. Record the commands, R/JAGS versions where applicable, seeds, fit diagnostics, exclusions or inapplicable scenarios and numeric comparison in the replay review.
4. Fill the PRISMA 2020 checklist with item numbers, statuses and manuscript locations. Include PRISMA-NMA for an NMA. A status of `N/A` requires a reason in the Notes column. Complete the author statements, certainty assessment and structured Results claims. Follow the [publication quality workflow](../ma-publication-quality/SKILL.md) to review the actual figures and manuscript.
5. Build the journal's formats using `build_manuscript.sh --project <name> --render --formats pdf,docx`, adapting the formats to the target journal. A passing run writes `09_qa/render_validation.json`.
6. Run `uv run ma-end-to-end/scripts/hash_artifacts.py --root projects/<name> --review-digest`. Enter the printed fingerprint in `09_qa/submission_review.json` with the full pipeline commit, journal, list of formats and dated reviews for `methods`, `eligibility`, `extraction`, `certainty`, `claims`, `figures`, `replay`, and `submission`. Each review has `reviewer`, `date` (YYYY-MM-DD), `verdict` and `evidence` fields. Reserve `pass` for work reviewed against this exact snapshot. Link or cite the supporting evidence in the review.

   ```json
   {
     "reviewed_inputs_sha256": "<digest>",
     "pipeline_commit": "<40-character Git commit>",
     "journal": "<target journal>",
     "formats": ["pdf", "docx"],
     "reviews": {
       "replay": {
         "reviewer": "<reviewer name>",
         "date": "<YYYY-MM-DD>",
         "verdict": "pending",
         "evidence": "<commands, versions, tolerances and replay report>"
       }
     }
   }
   ```

7. Run `uv run ma-end-to-end/scripts/hash_artifacts.py --root projects/<name>` to seal the artifact inventory, then run `make check-stage STAGE=10 PROJECT=<name>`. If evidence or rendered files change, rerun the affected checks and update the dated reviews for the new fingerprint. Use `final_qa_report.py --out-json 09_qa/submission_status.json` for automation.

## Step References

Open the relevant skill for details at each stage:

- `ma-topic-intake/SKILL.md`
- `ma-search-bibliography/SKILL.md`
- `ma-screening-quality/SKILL.md`
- `ma-fulltext-management/SKILL.md`
- `ma-data-extraction/SKILL.md`
- `ma-meta-analysis/SKILL.md`
- `ma-manuscript-quarto/SKILL.md`
- `ma-peer-review/SKILL.md`
- `ma-publication-quality/SKILL.md`

## Validation

- Ensure each step writes its expected artifacts before moving to the next.
- Create and update `09_qa/pipeline-checklist.md` after every milestone.
