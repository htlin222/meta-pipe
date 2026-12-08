# Supplementary: use of artificial intelligence

Reported following RAISE (Responsible use of AI in evidence SynthEsis; JBI Evid Synth 2025, doi:10.11124/JBIES-25-00480). The review team takes full responsibility for every decision and for the content of this review.

## Tools and tasks

| Task | Interface | Model | Runs | Records | Period |
|---|---|---|---|---|---|
| data extraction, extractor 1 | agent subagents | [model name and version] | 1 | 43 | 2026-12-08 to 2026-12-08 |
| data extraction, extractor 2 | agent subagents | [model name and version] | 1 | 45 | 2026-12-08 to 2026-12-08 |
| full-text eligibility and network mapping | agent subagents | [model name and version] | 1 | 45 | 2026-12-08 to 2026-12-08 |
| manuscript drafting and internal review | agent subagents | [model name and version] | 1 | 1 | 2026-12-08 to 2026-12-08 |
| risk of bias (RoB 2) | agent subagents | [model name and version] | 1 | 17 | 2026-12-08 to 2026-12-08 |
| title/abstract screening, reviewer 1 | agent subagents | [model name and version] | 1 | 492 | 2026-12-08 to 2026-12-08 |
| title/abstract screening, reviewer 2 | agent subagents | [model name and version] | 1 | 492 | 2026-12-08 to 2026-12-08 |

## Human oversight and performance

| Stage | Records | Agreement R1 vs R2 | Cohen's kappa | R1 vs final | R2 vs final | R1 recall of final includes | R2 recall of final includes |
|---|---|---|---|---|---|---|---|
| Title/abstract (round-01) | 492 | 98.6% | 0.95 | 99.8% | 98.8% | 100.0% | 100.0% |

Decisions are compared as keep (include, maybe, unclear, advance) versus exclude, because uncertain records went forward to the next stage. Recall = share of records the final decision kept that this reviewer also kept.

## Statements to complete

- **Role of AI:** every reviewer role (both screeners, both extractors, risk of bias) was taken by an independently prompted AI instance; no human verified the final decisions or extracted data. Name the person who will verify them before submission, or keep this limitation in the abstract.
- **Prompts:** the prompts are in the pipeline repository (`tooling/python/ai_screen.py`, `assess_rob2.py`, `extract_arms_llm.py`) at the commit used; give the commit hash.
- **Validation:** how agreement with human reviewers was measured (table above) and the threshold that was required (kappa ≥ 0.60).
- **Limitations:** model versions change over time; outputs are not fully reproducible; the model may be less accurate for non-English or poorly reported studies.
- **Conflicts of interest:** none of the authors has a financial relationship with the AI provider (edit if not true).
