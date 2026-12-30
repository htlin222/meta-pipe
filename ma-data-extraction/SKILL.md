---
name: ma-data-extraction
description: Define extraction schema, extract study data from full texts, and store it in a structured database for meta-analysis. Use when moving from full-text collection to statistical analysis.
---

# Ma Data Extraction

## Overview

Extract consistent data, capture provenance, and build a clean analysis dataset.

## Inputs

- `04_fulltext/manifest.csv`
- `01_protocol/outcomes.md`

## Outputs

- `05_extraction/extraction.sqlite`
- `05_extraction/extraction.csv`
- `05_extraction/llm_suggestions.jsonl` (optional)
- `05_extraction/data-dictionary.md`
- `05_extraction/extraction-log.md`
- `05_extraction/study_map.csv` (optional if `record_id` not in extraction CSV)
- `05_extraction/source.csv` (optional source references)
- `05_extraction/source_validation.md` (optional)

## Workflow (Web-First Hybrid — Default)

⚠️ **Default approach**: Run web-based extraction FIRST, then use PDFs only for gaps.

### Phase 1: Web-Based Extraction (Default — Run First)

1. Define a data dictionary that covers outcomes, covariates, and study identifiers.
   - Write to `05_extraction/data-dictionary.md` (use `references/data-dictionary-template.md`)
2. Initialize a normalized SQLite database using `scripts/init_extraction_db.py` via `uv run`.
   - Use `scripts/init_extraction_db.py`
   - Creates `05_extraction/extraction.sqlite`
3. **Run web extraction for ALL included studies** — see **Web Search Extraction (Default)** below.
   - Read from `03_screening/round-01/included.bib` or `04_fulltext/manifest.csv`
   - This fills 70-80% of data fields automatically from PubMed, ClinicalTrials.gov, etc.
   - Tag all web-sourced values with `[web]` in the `notes` column
   - Write to `05_extraction/extraction.sqlite` (studies table)
4. Review confidence scores: flag studies/fields with confidence < 0.7.

### Phase 2: PDF-Based Extraction (Only for Gaps)

5. For studies with low-confidence fields, run `scripts/llm_extract.py` via `uv run` on available PDFs.
   - Use `scripts/llm_extract.py`
   - Read PDFs from `04_fulltext/*.pdf`
   - Write to `05_extraction/llm_suggestions.jsonl`
6. Extract remaining data with double-entry or verification where possible.
   - Update `05_extraction/extraction.sqlite`
7. Record unit conversions and assumptions in `05_extraction/extraction-log.md`.
   - Write to `05_extraction/extraction-log.md`
8. Export a tidy CSV for analysis and lock the database snapshot.
   - Export `05_extraction/extraction.csv` from SQLite
9. (Recommended) Record source references in `05_extraction/source.csv` and validate with `scripts/validate_sources.py`.
   - Write to `05_extraction/source.csv` (use `references/source-template.csv`)
   - Validate with `scripts/validate_sources.py` → `05_extraction/source_validation.md`
   - A source row counts only if it cites something: a `file_path` (local file or URL), a `record_id` (PMID, DOI, registry ID) or a URL/identifier in `notes`. A row with none of these fails validation.

## Resources

- `scripts/init_extraction_db.py` initializes a standard extraction schema.
- `scripts/llm_extract.py` provides LLM-assisted extraction suggestions.
- `scripts/validate_sources.py` validates extraction vs source references.
- `scripts/select_timepoints.py` picks one assessment per trial, outcome and protocol time window and reports timing imbalance.
- `references/data-dictionary-template.md` provides a dictionary scaffold.
- `references/study-map-template.csv` maps `record_id` to `study_id` if needed.
- `references/source-template.csv` for source references.
- `references/extraction-instructions-template.md` — instructions for dual (subagent or human) arm-level extraction.
  Note: `llm_extract.py` requires a PDF parser such as `pdfplumber` or `pypdf` (install via `uv add`).

## Dual Independent Extraction with Subagents

When no second human extractor is available, two independent subagents (or, with an agent that has none, two fresh sessions or `extract_arms_llm.py` runs) can serve as extractor 1 and extractor 2:

`extract_arms_llm.py` and `assess_rob2.py` take the outcome from `--outcome` or the protocol's one primary outcome (`outcomes.primary` in `01_protocol/pico.yaml`); `extract_arms_llm.py` takes the treatment nodes from `--nodes-file` or `analysis_plan.nodes` (`--no-nodes` for a pairwise review). Both stop when these are not given: there is no default outcome or node list. A full-text PDF that cannot be read is reported as an error for that record, not as a missing full text. The whole source is sent, up to `MA_LLM_SOURCE_CHARS` characters (default 150,000, a pipeline setting; lower it for a model with a small context window). A longer source is cut, the model is told where it stops, and the row says so: `source_note` in `rob2_assessment.csv`, a `SOURCE CUT:` prefix in `extraction_notes` of `arms_llm.csv`, `source_note` in the output of `llm_extract_cli.py` (which also lists `fields_not_returned`). Check those rows against the paper.

1. Copy `references/extraction-instructions-template.md` → `05_extraction/extraction_instructions.md` and fill in the outcome definition, node mapping and the preferred denominator (ITT vs evaluable).
2. Give each subagent the same instructions and trial list, and its own output folder (`05_extraction/extractor_1/`, `extractor_2/`). Each writes `arms.csv` and `report.md`, and keeps scratch files in a private `work_<role>/` folder.
3. Every number needs a verbatim source quote and a source (PMID, DOI, registry ID or label URL). **Numbers recalled from memory are not allowed.** If no source is found, the cell is left empty and flagged.
4. Full texts are saved only to `04_fulltext/fulltext_cache/` (git-ignored); publisher PDFs must not be committed.
5. The lead compares the two files arm by arm, resolves differences against the source and writes the reconciled `arms_final.csv` with a note on each resolution.

## Web Search Extraction (Default)

⚠️ **This is the DEFAULT first step** — the agent should run this BEFORE attempting PDF-based extraction, using its own web search/fetch tools (e.g. `WebSearch`/`WebFetch` in Claude Code, web search in Codex, `google_web_search`/`web_fetch` in Gemini CLI). No API keys required. Agent without web tools: use `uv run tooling/python/web_search_study_data.py` (PubMed + ClinicalTrials.gov APIs) for the same gaps.

### When to Use

- **ALWAYS** — run as Phase 1 for every extraction workflow
- Fills 70-80% of fields from structured online sources
- Identifies exactly which studies need PDF follow-up

### Procedure

1. **Identify gaps**: Scan `extraction.csv` for NULL or empty cells in critical columns (e.g., `n_total`, `events_intervention`, `events_control`, `mean`, `sd`).
2. **Search per study**: For each study with gaps, run a web search with the query pattern:
   - `"<first_author> <year> <journal> <intervention> <outcome> results"` or
   - `"<DOI>"` or `"PMID:<pmid> abstract"`
3. **Fetch structured sources**: fetch high-value URLs with the agent's web-fetch tool:
   - PubMed abstract: `https://pubmed.ncbi.nlm.nih.gov/<pmid>/`
   - ClinicalTrials.gov: `https://clinicaltrials.gov/study/<nct_id>`
   - Europe PMC: `https://europepmc.org/article/MED/<pmid>`
4. **Extract and fill**: Read the returned content, extract the missing values, and update `extraction.csv`.
5. **Tag provenance**: For every web-filled value, append `[web]` in the `notes` column (e.g., `n_total from PubMed abstract [web]`).
6. **Log in extraction-log.md**: Record which studies/fields were filled via web search, with source URLs.

### Confidence Rules

| Source                          | Confidence | Action                   |
| ------------------------------- | ---------- | ------------------------ |
| PubMed structured abstract      | 0.90       | Accept                   |
| ClinicalTrials.gov registry     | 0.85       | Accept                   |
| Journal webpage / press release | 0.70       | Accept with note         |
| Conference abstract only        | 0.60       | Flag for verification    |
| No source found                 | —          | Leave NULL, document gap |

### Limitations

- Cannot access paywalled full-text content via web fetch
- Event counts by subgroup are rarely in abstracts
- Risk-of-bias details require full Methods section
- Always cross-check web-filled values if PDFs become available later

### Time points (outcomes measured more than once)

Trials report the same outcome at several times. Choose one per trial, outcome and window with the rule fixed
in `analysis_plan.timepoints` (01_protocol/pico.yaml), never by looking at the results:

```bash
uv run ma-data-extraction/scripts/select_timepoints.py --input 05_extraction/extraction.csv \
  --window short:0-13:13 --window mid:13-26:26 --rule closest --alt-rules earliest \
  --out-dir 05_extraction/timepoints
```

- Within a trial every arm is read at the same time (the rule picks among the times all arms report);
  trials with no shared time are listed, and need a common time or a line in `timepoints/justifications.csv`.
- `timepoint_report.md` flags treatments measured at a different moment from the rest of the network
  (a fast-acting treatment read at the end of a window looks weaker than it is) and writes the same data
  under each `--alt-rules` rule for a sensitivity analysis.
- Stage 05 gate: `methods_gate.py --stage 05` fails on unread times, a rule or windows that differ from the
  protocol, a missing sensitivity rule, or an extraction newer than the selection.

## Validation

- Run consistency checks on missingness, ranges, and duplicated entries.
- Reconcile any discrepancies between double entries before analysis.
- Validate source coverage with `scripts/validate_sources.py` when sources are available.
- `make check-stage STAGE=05` runs the [stage assertions](../ma-end-to-end/references/assertion-catalogue.md): every included report extracted, no impossible numbers (events > arm size, estimate outside its CI, SD <= 0, negative counts), and a `source_locator` (page, table or figure) for every study. Each numeric column needs a role, which the name gives for the usual ones (`events`, `n_randomized`, `hr`, `hr_lower`, `eI`/`nI`, `TE`/`seTE`, ...); a column no rule covers fails A05.4 until it is declared in `05_extraction/column_roles.yaml`, e.g. `columns: {pcr_ct: {role: events, denominator: itt}, itt: arm_n, site: free}` (roles: count, events, arm_n, spread, ratio, percent, pvalue, ci_lower/ci_upper with `of: <estimate>`, free). When the risk-of-bias table names a study differently from `extraction.csv`, add the name to `05_extraction/study_map.csv` (`study_id,alias`).

## Stage Exit: Stamp the artifact

Record provenance for the locked extraction CSV. See
[artifact-stamping.md](../ma-end-to-end/references/artifact-stamping.md).

```bash
uv run tooling/python/session_log.py --project <project-name> append \
  --stage 05_extraction \
  --artifact 05_extraction/extraction.csv \
  --generator ai \
  --deviation "single-extractor"  # omit if double-extracted
```

## Pipeline Navigation

| Step | Skill                     | Stage                       |
| ---- | ------------------------- | --------------------------- |
| Prev | `/ma-fulltext-management` | 04 Full-text Management     |
| Next | `/ma-meta-analysis`       | 06 Statistical Analysis     |
| All  | `/ma-end-to-end`          | Full pipeline orchestration |
