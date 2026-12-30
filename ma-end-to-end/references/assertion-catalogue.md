# Assertion catalogue

Every check that can stop the pipeline, with the stage that runs it. An assertion states
something that must be true of a project's data; when it is false, the stage fails and
the message names the rule and the fix.

| Layer | What it checks | Where it runs |
|---|---|---|
| File gates | the stage's required files exist | `make check-stage STAGE=NN` |
| Stage assertions (below) | data are complete, consistent and traceable | `check-stage` for 02, 03, 04, 05, 06, 08, 09; Stop hook; Stage 10 report |
| Methods gate | methods content matches the protocol's `analysis_plan` | `check-stage` for 01, 05, 06, 07, 08; Stop hook; Stage 10 report ([Methods gate](../SKILL.md#methods-gate)) |
| Manuscript linters | wording, length, cross-references, layout, claims vs tables | `build_manuscript.sh`, Stage 09/10 |
| Stage 10 gate | everything above, plus hashes, renders and dated reviews | `make check-stage STAGE=10` |

## Stage assertions

`uv run ma-end-to-end/scripts/stage_assertions.py --root projects/<name> --all`

| ID | Stage | Asserts | Fix |
|---|---|---|---|
| A02.1 | 02 | Every active search round has a valid search audit; PubMed and Scopus searches are complete and match their archived exports | run_multi_db_search.py, then search_audit.py --round <round> |
| A02.2 | 02 | Each round's deduplicated bibliography exists, is not empty, and has no more records than the databases returned | rerun dedupe_bib.py on that round's exports; check db_counts.csv |
| A03.1 | 03 | Every deduplicated record has exactly one resolved screening decision, and no decision refers to a record outside the search | screen the missing records; remove decisions for unknown IDs |
| A03.2 | 03 | Two independent reviewers decided every record | run the second reviewer (ai_screen.py with the other reviewer role) |
| A03.3 | 03 | Agreement between the two reviewers is Cohen's kappa >= 0.60 | recalibrate the criteria on a pilot set, then re-screen; report the kappa |
| A03.4 | 03 | Every disagreement between reviewers has a final decision (and a note, where the file has a resolution column) | fill Final_Decision (and the resolution note) for each conflict |
| A04.1 | 04 | Every record advanced at screening (include/unclear) or found in other sources has a full-text decision, and every full-text decision traces back to one | add the missing reports to fulltext_decisions.csv, or declare hand-searched reports in 04_fulltext/other_sources.csv |
| A04.2 | 04 | Full-text decisions are resolved, exclusions carry a reason code, reviewer conflicts are adjudicated, and the manifest lists the same reports | fill FT_Final_Decision / FT_Exclusion_Code / FT_Adjudication_Reason; rebuild manifest.csv |
| A04.3 | 04 | At least one report is included | revisit eligibility or the search |
| A05.1 | 05 | Every included report is extracted, and every extracted row links to an included report | extract the missing reports; map secondary reports in 05_extraction/study_map.csv |
| A05.2 | 05 | Extracted numbers are internally possible: counts are non-negative whole numbers, events do not exceed the arm size, SDs and SEs are positive, estimates lie inside their CIs, ratio measures are positive, percentages are 0-100 and P values 0-1 | re-read the source for the flagged cells |
| A05.3 | 05 | Every extracted study says where its numbers came from (page, table or figure) | fill source_locator (or page_reference in 05_extraction/source.csv) |
| A05.4 | 05 | Every numeric column in the extraction files has a role (count, ratio, CI bound, ...), from its name or 05_extraction/column_roles.yaml, so A05.2 checks it; a column no rule covers fails instead of going unchecked | declare the column in 05_extraction/column_roles.yaml (role: free if no range applies) |
| A06.1 | 06 | The analysis was run on the current data: 06_analysis/analysis_inputs.csv records the inputs of each run, at least one is a 05_extraction file, and every input still has the recorded hash | rerun the listed analysis scripts; they record their inputs with tooling/r/mp_record_inputs.R |
| A08.1 | 08 | Every GRADE/CINeMA row names its outcome, a valid certainty and the reasons for it | complete 08_reviews/grade_summary.csv |
| A08.2 | 08 | Risk of bias is judged for every included study, matched by name, with valid judgements; every judged study is an included study | complete the RoB 2 / ROBINS-I table; when it names a study differently from extraction.csv, add the name as an alias in 05_extraction/study_map.csv (study_id,alias) |
| A09.1 | 09 | The PRISMA checklist (PRISMA-NMA for NMA) has a location for every item | fill the checklist in 07_manuscript/ or 09_qa/ |
| A09.2 | 09 | The PRISMA flow counts reconcile from search to included studies | uv run ma-manuscript-quarto/scripts/prisma_flow.py --root <project> and fix what it lists |

## Coverage rules

- **Numeric columns (A05.2, A05.4).** Each numeric column in `extraction.csv` and `*arms*.csv` gets one
  role: from its name (`events`, `n_randomized`, `hr`, `hr_lower`, `eI`/`nC`, `event1`/`n1`, `TE`/`seTE`,
  `pct_*`, `p_value`; `log*`, `mean`, `median`, `year`, IDs are `free`) or from
  `05_extraction/column_roles.yaml`. A numeric column with no role fails A05.4, so an unusual name is
  reported rather than skipped. Events are compared with the arm size of the same arm (`events_a` with
  `n_a`, or a declared `denominator`).

  ```yaml
  columns:
    pcr_ct: {role: events, denominator: itt}
    itt: arm_n
    hazard: ratio
    hazard_l: {role: ci_lower, of: hazard}
    hazard_u: {role: ci_upper, of: hazard}
    site_code: free          # numeric, no range applies
  ```

- **Risk of bias by study (A08.2).** Each row of the risk-of-bias table is matched to an included study by
  name: IDs, trial name and NCT number in `extraction.csv`, ignoring case and punctuation, also the part
  before or inside a parenthesis (`KEYNOTE-522 (Schmid 2020)`), else a unique 6+ character containment.
  A study with no judgement and a row that matches no included study both fail. Names that still differ go
  in `05_extraction/study_map.csv` as `study_id,alias`.
- **Stale analysis (A06.1).** Analysis scripts call `mp_record_inputs()` from `tooling/r/mp_record_inputs.R`,
  which writes `06_analysis/analysis_inputs.csv` (run, input, md5, recorded_at; one run per script or tag).
  The assertion re-hashes every input, so it works on CI, where file times are reset. Analyses in other
  languages write the same four columns.

## Enforcement

- **New projects** (`gate_version: 3` in `.ma_meta.json`; 2 or higher enforces the assertions, written by `init_project.py`): a failing
  assertion fails `make check-stage` for its stage, and the Stop hook stops an agent that has moved
  past a failing stage.
- **Older projects** (no `gate_version`): `check-stage` prints the failures as warnings, because
  these projects predate the file layout the assertions read. Add `"gate_version": 2` to enforce.
- **Stage 10** runs every stage whose input exists, for every project.

## Adding an assertion

1. Add the ID, stage, rule and fix to `ASSERTIONS` in `stage_assertions.py`, and the check.
2. Add a seeded defect for it to `DEFECTS` in `tooling/python/tests/test_stage_assertions.py`.
   The test suite fails until every assertion has one, so a check cannot exist untested.
3. Regenerate the table above with `--catalogue`; a test fails while it is stale.
