---
name: ma-topic-intake
description: Intake a meta-analysis topic from TOPIC.txt, translate it into a PICO or PECO protocol, and define eligibility, outcomes, and search scope. Use when starting a new meta-analysis project or refining a research question.
---

# Ma Topic Intake

## Overview

Turn the raw topic into a formal protocol and a search-ready research question.

## Inputs

- `TOPIC.txt`
- Any user constraints or preferences

## Outputs

- `01_protocol/pico.yaml` (includes `analysis_type.preliminary: pairwise` or `nma_candidate`)
- `01_protocol/eligibility.md`
- `01_protocol/outcomes.md`
- `01_protocol/search-plan.md`
- `01_protocol/decision-log.md`
- `01_protocol/analysis-type-decision.md` (Stage 1 filled)
- `01_protocol/competitor-scan/{scan.json,opportunities.csv,report.md}` (Step 0)

## Workflow

0. **Competitor scan (mandatory, fail-closed)** — before any protocol writing, check that nobody is
   already doing this review. Describe each candidate topic in a YAML file (copy
   `references/competitor-scan-candidates.example.yaml`) and run:

   ```bash
   cd tooling/python
   uv run ../../ma-topic-intake/scripts/prospero_client.py health        # positive control
   uv run ../../ma-topic-intake/scripts/inplasy_client.py health         # positive control
   uv run ../../ma-topic-intake/scripts/osf_client.py health             # positive control
   uv run ../../ma-topic-intake/scripts/topic_competitor_scan.py \
       --candidates candidates.yaml --project <project-name>
   ```

   `topic_competitor_scan.py` searches the three protocol registries — PROSPERO (via
   `prospero_client.py`, a Python port of the read-only part of
   [PROSPERO-MCP](https://github.com/erichuang777777/PROSPERO-MCP)), [INPLASY](https://inplasy.com/projects/)
   (via `inplasy_client.py`) and [OSF Registries](https://osf.io/registries) (via `osf_client.py`) —
   and PubMed SR/MA/NMA of the last 3 years, then decides per topic. All three registries are
   required: a protocol on any one blocks the topic, and a failure of any one makes the decision
   `UNKNOWN`. OSF has no review-status field, so a recent, non-withdrawn SR/MA registration counts
   as ongoing; OSF preregistrations of primary studies never block.

   The same review is often registered twice (e.g. PROSPERO + OSF). Records from different
   registries with near-identical titles, or whose title cites the other's registration number,
   are grouped as one review: listed once with `same review as …`, one adjudication covers every
   ID in the group, and an OSF copy takes its status from the PROSPERO/INPLASY copy.
   `opportunities.csv` reports per-registry counts and `registrations_high_unique`.

   | Decision | Meaning | Next |
   | --- | --- | --- |
   | `UNKNOWN` | a search failed, was truncated, or the positive control failed | fix and re-run; **never** treat as clear |
   | `HOLD_OR_REJECT` | an ongoing, recent, comparative PROSPERO, INPLASY or OSF protocol overlaps | differentiate the PICO or drop the topic |
   | `REJECT` | an equivalent review already published after the newest key trial, or a manual gate is `false` | drop or re-scope |
   | `PENDING_REVIEW` | scan clean, but flagged records await adjudication or manual gates are open | read flagged records, fill `adjudications` / `assessments`, re-run |
   | `GO` | scan clean, nothing unadjudicated, network / transitivity / novelty confirmed | proceed to Step 1 |

   Matching is title-level: open every flagged record before acting on it. Record the final
   decision and the CRD / INPLASY / OSF / PMID numbers you adjudicated in `01_protocol/decision-log.md`.
1. Read `TOPIC.txt` and restate the question in PICO or PECO form.
2. Define primary and secondary outcomes, time horizon, and effect measures.
   - Write to `01_protocol/pico.yaml` (L10-14: outcomes.primary/secondary fields)
   - Write to `01_protocol/outcomes.md`
2b. **Preliminary** analysis type assessment (provisional — confirmed after screening):
    - Count distinct interventions/treatments in the research question
    - If ≥3 treatments → set `analysis_type.preliminary: nma_candidate` in `pico.yaml` (L22: analysis_type.preliminary field)
    - If 2 treatments → set `analysis_type.preliminary: pairwise` in `pico.yaml` (L22: analysis_type.preliminary field)
    - Document rationale in `01_protocol/decision-log.md`
    - Copy `references/analysis-type-decision-template.md` → `01_protocol/analysis-type-decision.md` and fill Stage 1
    - **Note**: `nma_candidate` is NOT confirmed NMA — it requires a confirmation gate after screening (see `/ma-screening-quality` step 8)
3. Specify inclusion and exclusion criteria, including study types and populations.
   - Write to `01_protocol/pico.yaml` (L18-20: study_types.include/exclude fields)
   - Write to `01_protocol/eligibility.md`
4. Define the search scope: databases, years, languages, and gray literature policy.
   - Write to `01_protocol/search-plan.md`
5. Write a concise protocol summary and log assumptions or unresolved items.
   - Write to `01_protocol/decision-log.md`
6. Ask targeted clarifying questions only if missing data blocks downstream steps.

## Resources

- `scripts/topic_competitor_scan.py` — competitor scan + GO/HOLD/REJECT opportunity database (Step 0).
- `scripts/prospero_client.py` — read-only PROSPERO client and CLI (`health`, `get CRD…`, `search …`
  with `--year`, `--status`, `--format json|csv|ris`). Every failure raises; nothing is read as zero hits.
- `scripts/inplasy_client.py` — read-only INPLASY client and CLI (`health`, `search "<phrase>" … --since`),
  over the site's public WordPress search. Same fail-closed contract; terms are ANDed (one search per
  synonym combination).
- `scripts/osf_client.py` — read-only OSF Registries client and CLI (`health`, `search "<title phrase>"
  --since --reviews-only`) over the public `api.osf.io/v2/registrations` API. Same fail-closed contract;
  flags SR/MA registrations (`is_review`) by title or registration template.
- `references/competitor-scan-candidates.example.yaml` — candidate file schema (PICO synonyms, setting,
  exclude terms, key trials, manual gates, adjudications).
- `references/pico-template.yaml` provides a structured PICO scaffold.
- `references/analysis-type-decision-template.md` documents the two-stage NMA vs Pairwise decision.

## Validation

- The competitor scan's latest decision for the chosen topic is `GO` (or a documented, adjudicated
  exception in `decision-log.md`); an `UNKNOWN` is never a pass.
- Ensure each protocol file is consistent and non-contradictory.
- Record all assumptions in `01_protocol/decision-log.md`.

## Pipeline Navigation

| Step | Skill                     | Stage                          |
| ---- | ------------------------- | ------------------------------ |
| Prev | `/brainstorm-topic`       | Pre-pipeline topic development |
| Next | `/ma-search-bibliography` | 02 Search & Bibliography       |
| All  | `/ma-end-to-end`          | Full pipeline orchestration    |
