# Stage 04: full text (rerun of 2026-12-30)

State of this folder after the project was rerun on the current pipeline. The first run (2026-12-08) assessed
eligibility per trial, from abstracts, registry records and a few open full texts; its rules are in
`nma_eligibility.md` and its 45 trials in `trials_for_fulltext.csv`.

## Counts (`fulltext_decisions.csv`, 129 reports)

| | Reports | Basis of the decision |
|---|---|---|
| Sought, from the database searches | 129 | include or unclear in `03_screening/round-03` and `round-04` |
| Sought, from other sources | 1 | TALENT, ClinicalTrials.gov NCT04553770 (`other_sources.csv`) |
| Not retrieved | 43 | no abstract and no accessible full text; they advanced only because a record without an abstract is never excluded on its title. The first run had excluded 42 of them on the title; 2 are records the first run did not have |
| Excluded | 47 | 40: first-run trial-level decision. 5: first-run title/abstract exclusion (reviewer conflict, adjudicated then; the rerun resolves a conflict to the more inclusive decision). 2: both AI reviewers excluded the retrieved PDF |
| Included | 39 | 37: first-run trial-level decision (35 reports of the 14 network trials, 2 of I-SPY2.2). 1: TALENT. 1: GionM202450, see below |

## What the decisions rest on

- Publisher sites refused the downloads (`download_log.md`): 5 PDFs were retrieved, 80 reports have only an
  abstract. For a report without a readable full text the reviewer command records `unclear` without calling a
  model, so 81 of the 86 "agreements" in `ft_agreement.md` are that fixed answer. The kappa there (0.88) says
  nothing about eligibility judgement; the two AI reviewers judged 5 reports and agreed on 4.
- The 82 adjudications were not made in the rerun. `build_adjudication.py` copies each from the first run's record
  and `FT_Adjudication_Reason` names the files it came from. The first run's reviewers and extractors were AI
  agents; no person has read a full text. The project is in draft mode (`../DRAFT_MODE.md`).
- The exclusion codes are the pipeline's list (`ma-screening-quality/references/screening-labels.md`), which has no
  code for "not eligible for this network". C1, I1 and S1 are the nearest codes, and each reason says so. The
  first run's own categories are in `07_manuscript/supplementary/table_s2_excluded_studies.csv`.
- GionM202450 (Trop-2 analysis of PHERGain group A) is the one decision that differs from the first run, which
  excluded it at title/abstract. Its PDF was retrieved; it is a companion report of a network trial, so it is
  included and linked to PHERGain. No number comes from it. A person should confirm this.
- TALENT has no publication. Its report is the saved registry record
  (`05_extraction/rob_and_tdxd/registry/NCT04553770.json`); its results were read from a press release and a meeting
  report (`05_extraction/rob_and_tdxd/tdxd_evidence.md`).
- `record_id_map.csv` gives the first-run record ID and trial of every report. Eight papers were found by both search rounds; round-04's
  deduplication now removes them (`02_search/round-04/dedupe.log`), so each is screened once, in round-03.
  One of them, KhouryK202441, had advanced without an abstract in round-04 and was dropped from this stage:
  129 reports sought, 43 not retrieved.
