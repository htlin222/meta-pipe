---
name: ma-publication-quality
description: Publication-quality checks and enhancements for high-impact journal submissions, including PRISMA/MOOSE reporting, robust meta-analysis diagnostics (Hartung-Knapp, prediction intervals, influence), GRADE Summary of Findings, claim audits, and cross-reference validation. Use when preparing the final manuscript and QA package.
---

# Ma Publication Quality

## Overview

Add high-impact-journal quality controls: reporting checklists, robustness diagnostics, the GRADE certainty table, and manuscript consistency audits.

## Inputs

- `06_analysis/` outputs
- `07_manuscript/` Quarto files
- `08_reviews/grade_summary.csv`
- `02_search/round-01/search_report.md`
- `02_search/round-01/search_audit.json`

## Outputs

- `06_analysis/tables/hakn_summary.txt`
- `06_analysis/tables/prediction_intervals.csv`
- `06_analysis/figures/baujat_*.png`
- `06_analysis/figures/influence_*.png`
- `06_analysis/tables/grade_summary.html`
- `07_manuscript/prisma_checklist.md`
- `07_manuscript/moose_checklist.md` (if observational)
- `09_qa/claim_audit.md`
- `09_qa/crossref_report.md`
- `09_qa/reporting_checklist_audit.md`
- `09_qa/claim_table_check.md`

## Workflow

1. Initialize reporting checklists with `scripts/init_reporting_checklists.py`.
   - Use `scripts/init_reporting_checklists.py`
   - Copy `references/prisma2020-checklist-template.md` → `07_manuscript/prisma_checklist.md`
   - Copy `references/moose-checklist-template.md` → `07_manuscript/moose_checklist.md` (if observational)
2. Copy R templates from `assets/r/` into `06_analysis/` and run after the primary model scripts.
   - Copy `assets/r/10_robust_diagnostics.R` → `06_analysis/10_robust_diagnostics.R`
   - Write to `06_analysis/tables/hakn_summary.txt`, `06_analysis/tables/prediction_intervals.csv`
   - Write to `06_analysis/figures/baujat_*.png`, `06_analysis/figures/influence_*.png`
3. Generate the GRADE certainty table from `08_reviews/grade_summary.csv` (`assets/r/12_sof_table.R`). It holds the domain judgements and the rating per outcome; it has no relative or absolute effects, so it is not a complete summary of findings table.
   - Read from `08_reviews/grade_summary.csv`
   - Write to `06_analysis/tables/grade_summary.html`
4. Run claim audit on Abstract vs Results and save to `09_qa/claim_audit.md`.
   - Use `scripts/claim_audit.py`
   - Read from `07_manuscript/00_abstract.qmd` and `07_manuscript/03_results.qmd`
   - Write to `09_qa/claim_audit.md`
5. Run reporting checklist completion audit and save to `09_qa/reporting_checklist_audit.md`.
   - Use `scripts/check_reporting_completion.py`
   - Read from `07_manuscript/prisma_checklist.md`
   - Write to `09_qa/reporting_checklist_audit.md`
6. Run claim-to-table check and save to `09_qa/claim_table_check.md`.
   - Use `scripts/claim_table_check.py`
   - Read from `07_manuscript/03_results.qmd` and `06_analysis/tables/*.csv`
   - Write to `09_qa/claim_table_check.md`
   - In `result_claims.csv`, set `table_ref` to the source CSV (relative to the manuscript), `source_row` to an exact selector such as `{"outcome":"Mortality","comparison":"A vs B"}`, and `source_columns` to a map such as `{"estimate":"RR","lower":"lo","upper":"hi"}`.
   - Populate `outcome`, `effect_measure`, `effect_estimate`, and the two bounds in `ci`. Add `comparison` and `time_point` where applicable. Insert `<!-- claim:C01 -->` on its own line before the corresponding Results paragraph. Use one estimate and interval per anchored paragraph.
7. Run cross-reference check to ensure figures/tables are referenced in manuscript.
   - Use `scripts/crossref_check.py`
   - Read from `07_manuscript/*.qmd` and `06_analysis/figures/`, `06_analysis/tables/`
   - Write to `09_qa/crossref_report.md`
8. **Figure review loop (mandatory, before the final render)**: rasterise every figure, review it, fix and repeat until it passes.
   - Run `scripts/figure_qc.py --figures 07_manuscript/figures --captions 07_manuscript/figures.qmd --json 09_qa/figure_qc_roundNN.json` (resolution, print width, clipping, margins, colour words / dash intervals / US spellings in captions)
   - Spawn a fresh, independent reviewer agent each round with the prompt in `references/figure-review-protocol.md`. It compares each PNG with real published figures of the same type (`references/figure-benchmarks.yaml`, fetched by `scripts/fetch_figure_benchmarks.py`) and returns PASS/FAIL with concrete fixes
   - Fix the generating script (never the PNG), re-render from saved results (never refit), view the PNG yourself, and start the next round
   - Done when every figure passes both gates in the same round (at most 5 rounds; then report what is unresolved)
   - Write to `09_qa/figure_review_roundNN.md` (keep every round)
9. Update checklists and re-run `final_qa_report.py`.
   - Use `ma-end-to-end/scripts/final_qa_report.py`
   - Write to `09_qa/final_qa_report.md`

## Resources

- `assets/r/` contains robust diagnostics and the GRADE certainty table script.
- `scripts/claim_audit.py` checks numeric claims in Abstract vs Results and wording against the certainty rating (symbols or words). Exit 1 on any CRITICAL or HIGH issue.
- `scripts/check_reporting_completion.py` checks PRISMA/MOOSE completion: each item needs a reported status and a manuscript location (or N/A with a reason). Exit 2 when incomplete.
- `scripts/claim_table_check.py` checks Results numeric claims vs tables.
- `scripts/crossref_check.py` checks for unreferenced figures/tables.
- `scripts/init_reporting_checklists.py` copies PRISMA/MOOSE templates.
- `scripts/figure_qc.py` raster QC of manuscript figures (gate 1 of the figure review loop).
- `uv run --project tooling/python scripts/pdf_layout_audit.py --pdf 07_manuscript/_manuscript/index.pdf --png-dir 09_qa/pdf_layout` layout audit of the rendered PDF: overprinted text (long tables that could not break across pages), text off the page or below the page number, over-wide tables; rasterises flagged pages with red boxes. Exit 1 on FAIL. Loop fix → re-render → re-audit until PASS.
- `scripts/fetch_figure_benchmarks.py` fetches published exemplar figures listed in `references/figure-benchmarks.yaml`.
- `references/figure-review-protocol.md` figure review loop and the independent reviewer prompt (gate 2).
- `references/prisma2020-checklist-template.md`
- `references/moose-checklist-template.md`

## Validation

- Do not render final manuscript until PRISMA/MOOSE checklists are filled.
- Ensure all figures/tables are referenced in Results.
- Every figure passed the figure review loop: `figure_qc.py` has no FAIL and the latest `09_qa/figure_review_roundNN.md` is PASS for every figure.

## Pipeline Navigation

| Step | Skill             | Stage                       |
| ---- | ----------------- | --------------------------- |
| Prev | `/ma-peer-review` | 08 Peer Review & GRADE      |
| Next | `/ma-end-to-end`  | Final QA & orchestration    |
| All  | `/ma-end-to-end`  | Full pipeline orchestration |

## Methods sources

`references/methods-audit.md` maps each methods choice in this module to its source in `references/methods.bib` (entries fetched from PubMed with `tooling/python/methods_bib.py`).
