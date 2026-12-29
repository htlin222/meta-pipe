---
name: ma-screening-quality
description: Perform title and abstract screening, apply inclusion and exclusion criteria, and assess study quality or risk of bias. Use when selecting eligible studies for meta-analysis.
---

# Ma Screening Quality

## Overview

Screen search results, document decisions, and assess risk of bias or quality.

## Inputs

- `03_screening/screening-database.csv` (created by search stage)
- `01_protocol/eligibility.md`

## Outputs

- `03_screening/round-01/decisions.csv`
- `03_screening/round-01/exclusions.csv`
- `03_screening/round-01/quality.csv`
- `03_screening/round-01/included.bib`
- `03_screening/round-01/agreement.md`

## Commands

### AI Screening (Reviewer 1)

```bash
# AI screens all records as Reviewer 1 (LLM backend from MA_LLM_BACKEND: claude, codex, gemini,
# openai-compatible incl. local Ollama/vLLM, or any command; see docs/AGENT_PORTABILITY.md)
uv run tooling/python/ai_screen.py --project <project-name>

# AI screens as Reviewer 2 (for dual AI review)
uv run tooling/python/ai_screen.py --project <project-name> --reviewer 2

# Specify a different round
uv run tooling/python/ai_screen.py --project <project-name> --round round-02
```

### Parallel Screening (`--workers`, `--shard`)

`ai_screen.py` makes one LLM call per record per reviewer (~5-14 s each). Since 2026-12 it runs
**6 calls in parallel by default** (`--workers N` or `MA_LLM_CONCURRENCY`; `1` = serial). Results are
applied in input order, so `decisions.csv` is byte-identical to a serial run, and transient errors
(timeouts, rate limits, overload) are retried with backoff (`MA_LLM_RETRIES`, default 2). Measured on
24 real records: 119 s serial, 22 s with 6 workers, with identical decisions. The same applies to
full-text screening, `assess_rob2.py`, `extract_arms_llm.py` and `llm_extract_cli.py`.

Raise `--workers` until the backend starts rate-limiting (retries absorb occasional 429s). For very
large corpora, or to spread work over several machines, `--shard i/n` additionally splits the corpus
into independent processes.

```bash
# Build the input ai_screen.py expects (nothing else in the pipeline creates it)
uv run tooling/python/build_screening_database.py --project <name> \
    --in-csv projects/<name>/03_screening/records_with_abstracts.csv

# Fan out: N shards per reviewer, all concurrent
for i in $(seq 1 32); do
  uv run tooling/python/ai_screen.py --project <name> --stage abstract \
      --reviewer 1 --shard $i/32 &
done; wait

# Same for reviewer 2, then merge (fails loudly if any record is lost)
uv run tooling/python/merge_screening_shards.py --project <name> --round round-01
```

- Records are assigned by **stride** (`records[i-1::n]`), so the shards partition
  the corpus exactly — no record is screened twice or skipped, and each shard
  sees a comparable mix rather than one era or one source.
- Each shard writes `<round>/shards/decisions.r<R>.shard-<i>-of-<n>.csv` and
  never touches `<round>/decisions.csv`, so concurrent shards and the two
  reviewers cannot clobber each other.
- **Dual-review safety (fixed, D-029)**: a reviewer pass now **merges into** an
  existing `decisions.csv` instead of replacing it, seeding from the file on disk
  and overlaying only the column it owns. Before this fix, `--reviewer 2` re-read
  the pristine `screening-database.csv` (whose `Reviewer1_*` columns are empty)
  and overwrote `decisions.csv`, silently destroying half of an independent dual
  review — the exact thing the kappa measures. A guard now **refuses to write** if
  the pass would reduce the number of populated cells in any column it does not
  own, so this class of data loss fails loudly instead of passing silently.
- `merge_screening_shards.py` refuses to write unless every reviewer's shard set
  is complete and covers the corpus exactly — a dropped record silently corrupts
  the PRISMA flow, so it is treated as a hard error.

### AI-Restricted Records

Records whose `AIUse` is `restricted` (licensed databases such as CINAHL or CENTRAL, see
`/ma-search-bibliography`) are never sent to the LLM. `ai_screen.py` leaves their reviewer columns blank and
prints how many there are; two people fill them in, in `decisions.csv`. The Stage 03 check fails until they do.

### Dual-Review Agreement

```bash
# Compute Cohen's kappa after both reviewers finish
uv run ma-screening-quality/scripts/dual_review_agreement.py \
  --file projects/<project-name>/03_screening/round-01/decisions.csv \
  --col-a Reviewer1_Decision --col-b Reviewer2_Decision \
  --out projects/<project-name>/03_screening/round-01/agreement.md
```

## Workflow

1. **AI Screening (Reviewer 1)**: Run `ai_screen.py --project <name>` to auto-screen all records against `eligibility.md`.
   - Read from `01_protocol/eligibility.md`
   - Read from `03_screening/screening-database.csv`
   - Write to `03_screening/round-01/decisions.csv` (fills `Reviewer1_Decision` and `Reviewer1_Reason` columns)
2. **Human/AI Reviewer 2**: Either run `ai_screen.py --reviewer 2` for dual-AI review, or have a human fill `Reviewer2_Decision` and `Reviewer2_Reason` columns manually.
   - Update `03_screening/round-01/decisions.csv` (adds `Reviewer2_Decision` and `Reviewer2_Reason` columns)
3. **Compute agreement**: Run `dual_review_agreement.py` to calculate Cohen's kappa (target >= 0.60).
   - The report gives kappa with a 95% CI ([methods audit](references/methods-audit.md)). Kappa is "undefined" when both reviewers gave every record the same decision. Records with only one reviewer's decision are counted and the script exits 1 (`--allow-incomplete` for a pilot subset).
   - Use `scripts/dual_review_agreement.py`
   - Write to `03_screening/round-01/agreement.md`
4. **Resolve conflicts**: Review records where Reviewer 1 and 2 disagree; fill `Final_Decision`.
   - Update `03_screening/round-01/decisions.csv` (`Final_Decision` column)
5. **Record exclusion reasons** using standardized labels from `references/screening-labels.md`.
   - Write to `03_screening/round-01/exclusions.csv`
6. **Quality/RoB assessment**: Assess included studies using the tool appropriate for the study design.
   - Write to `03_screening/round-01/quality.csv`
7. **Create `included.bib`** from final included studies.
   - Write to `03_screening/round-01/included.bib`

## Alternative: In-Session Subagent Screening (no scripted LLM backend)

Use when no scripted backend is available (e.g. a cloud session) or the user asks for subagent screening.
Needs an agent with subagents/parallel tasks; without them, run each (reviewer, shard) prompt in its own fresh
session instead. What matters is that reviewer B never sees reviewer A's decisions.
Validated on a 492-record corpus with 4 subagents (2 reviewers × 2 shards): kappa 0.906, about 4 minutes.

1. Write the criteria to `03_screening/round-XX/screening_criteria.md`. Give explicit include categories,
   exclude rules, and "when in doubt → unclear; a missing abstract is never a reason to exclude".
2. Split the enriched CSV into shards (`shard_1.csv`, `shard_2.csv`; about 250 records each is comfortable).
3. Spawn one background subagent (or fresh session) per (reviewer, shard), all at once. Each writes
   `decisions_<A|B>_shard_<i>.csv` with columns `record_id,decision,category,trial_name,reason`
   (`decision` ∈ include/exclude/unclear). Tell reviewer B not to open any `decisions_A_*` file.
4. Merge on `record_id` and run `scripts/dual_review_agreement.py --col-a decision_A --col-b decision_B`.
   Report the 3-category kappa from that script. An advance (include+unclear) vs exclude kappa may be added as a secondary figure.
5. Adjudicate disagreements yourself (third reviewer) and write `screening_final.csv` with a `resolution` column.

⚠️ **Give each agent its own working directory.** Parallel agents that share one scratch path
(e.g. the session scratchpad root) overwrite each other's helper scripts and notes. In the validation
run, one screener read the other shard's records for a while and had to redo its work. In every
prompt, say: "keep scratch scripts and notes in `<round>/work_<reviewer>_<shard>/`, never in a shared
`/tmp` path", and pass input files by absolute path.

## How `ai_screen.py` Works

- **Topic-agnostic**: reads `eligibility.md` from any project, passes it to the LLM as screening criteria
- **Backend-agnostic** (`tooling/python/llm_backend.py`): `MA_LLM_BACKEND=auto|claude|codex|gemini|openai|cmd`, model via
  `MA_LLM_MODEL`. With `claude` it uses `claude -p --model haiku` (OAuth works, no API key needed). Record the backend
  and model in the methods; re-run the pilot round if you change them
- **Skips already-decided rows**: safe to re-run if interrupted
- **`--workers N`**: parallel LLM calls (default 6, `MA_LLM_CONCURRENCY`); output identical to a serial run
- **`--shard i/n`**: screen one stride-selected shard, for concurrent execution (see above)
- **Liberal screening**: when uncertain, defaults to MAYBE (standard practice at title/abstract stage)
- **Generic exclusion codes**: P1/P2 (population), I1/I2 (intervention), C1 (comparator), S1-S4 (study design), O1/O2 (outcomes), T1/T2 (time), L1 (language), D1 (duplicate)

## Resources

- `references/screening-labels.md` provides standardized decision labels.
- `references/dual-review-schema.md` defines recommended decision columns.
- `scripts/dual_review_agreement.py` computes agreement and Cohen's kappa.
- `tooling/python/build_screening_database.py` builds `03_screening/screening-database.csv` from `dedupe.bib` or from `enrich_abstracts.py` output.
- `tooling/python/merge_screening_shards.py` reassembles `ai_screen.py --shard` outputs into one `decisions.csv`, failing loudly on any lost or duplicated record.

## Step 8: Analysis Type Confirmation Gate

**When**: After screening is complete and included studies are identified.
**Why**: The preliminary NMA vs Pairwise decision (from Stage 01) was based on treatment count alone. Now we have actual study data to validate that decision.

**Trigger**: If `01_protocol/pico.yaml` has `analysis_type.preliminary: nma_candidate`

### Procedure

1. Tally study designs among included studies (RCT head-to-head, RCT vs control, single-arm, observational)
   - Read from `03_screening/round-01/decisions.csv` (`Final_Decision` == "INCLUDE")
2. Compute comparative study proportion (target: >70% for NMA)
3. Assess network connectivity (common comparator? isolated nodes?)
4. Preliminary transitivity check (similar populations across comparisons?)
5. Record decision in `01_protocol/analysis-type-decision.md` (Stage 2)
   - Update `01_protocol/analysis-type-decision.md` (fill Stage 2 section)
6. Update `01_protocol/pico.yaml` with confirmed analysis type
   - Update `01_protocol/pico.yaml` (L23: analysis_type.confirmed field)
   - Update `01_protocol/pico.yaml` (L24: analysis_type.confirmation_stage = "03_screening")
7. If changed from preliminary: document reason in `01_protocol/decision-log.md`
   - Append to `01_protocol/decision-log.md`

**If >30% single-arm studies**: NMA transitivity assumption is very strong — consider pairwise MA + pooled proportions instead.

Generate a project-specific copy of the screening guide with
`uv run --project tooling/python tooling/python/generate_quickstart_guide.py --project <name> --stage screening`.
The guide uses the protocol PICO and the latest numbered deduplicated bibliography.
Review the remaining placeholders before screening.

## Validation

- Dual screening is required: `make check-stage STAGE=03` fails a record without both reviewers' decisions, Cohen's kappa < 0.60, or a reviewer conflict without a `Final_Decision` ([stage assertions](../ma-end-to-end/references/assertion-catalogue.md)).
- Confirm all included studies meet eligibility criteria.
- **If `nma_candidate`**: Confirm or change analysis type before proceeding to Stage 04.

## Stage Exit: Stamp the artifact

Before marking this stage complete, record provenance for the decisions
CSV so downstream readers can tell whether screening was dual-review,
single-reviewer, AI-only, etc. See
[artifact-stamping.md](../ma-end-to-end/references/artifact-stamping.md)
for the full convention.

```bash
uv run tooling/python/session_log.py --project <project-name> append \
  --stage 03_screening \
  --artifact 03_screening/round-01/decisions.csv \
  --generator ai \
  --deviation "single reviewer"  # omit if dual review completed
```

## Pipeline Navigation

| Step | Skill                     | Stage                       |
| ---- | ------------------------- | --------------------------- |
| Prev | `/ma-search-bibliography` | 02 Search & Bibliography    |
| Next | `/ma-fulltext-management` | 04 Full-text Management     |
| All  | `/ma-end-to-end`          | Full pipeline orchestration |
