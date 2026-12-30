# Data dictionary: 05_extraction/extraction.csv

One row per arm. Written 2026-12-30 by `build_extraction.py`; it extracts nothing new.

- Network arms (`in_network = yes`, 31 rows, 14 trials): `arms_final.csv` row by row, with the source, quote and
  notes that extractor 1 recorded for that arm (`extractor_1/arms.csv`) and a comparison with extractor 2.
- Arms outside the network (`in_network = no`, 6 rows: I-SPY2.2 and TALENT, narrative synthesis only): section 4 of
  `rob_and_tdxd/tdxd_evidence.md`.

The analysis does not read this file. It reads `nma_input.csv` and its sensitivity variants, which hold the same
`event` and `n` as `arms_final.csv`.

## Study and report

- `study_id`: study label, as in `arms_final.csv` column `study` (I-SPY2.2 and TALENT have no year suffix)
- `trial`: trial name, as in `arms_final.csv` column `trial`
- `record_id`: the included report the row is linked to (ID in `04_fulltext/fulltext_decisions.csv`); other reports
  of the same study are in `study_map.csv`
- `in_network`: yes / no
- `region`, `rob`: as in `arms_final.csv` (overall risk of bias of the arm's comparison: low / some; table in
  `rob_and_tdxd/rob2.csv`)

## Arm

- `arm_label`: arm name as published; "A + B" when two arms of one node were summed
- `regimen`: short description (extractor 1)
- `treatment`: network node (definitions: `analysis_plan.nodes` in `01_protocol/pico.yaml`); empty outside the network

## Outcome: pathological complete response (pCR)

- `event`: patients with pCR (`arms_final.csv`); NR when the source gives only a percentage
- `n`: patients randomised (main analysis denominator); outside the network, the N the source gives
- `n_eval`: patients in whom pCR was analysed (sensitivity analysis `nma_input_sens_evaluable.csv`); NR when not stated
- `pcr_pct_reported`: percentage as printed in the source; text when extractor 1 added the denominator
- `pcr_definition`: definition as reported (primary: ypT0/is ypN0)

## Source

- `source_locator`: where the numbers were read. For most trials this is the abstract of the PubMed record, a
  ClinicalTrials.gov results record, the FDA label or a table of an open full text, as stated; no page number
  exists for a number read from an abstract or a registry. Publisher full texts were not accessible.
- `source_quote`: verbatim text that gives the number (25 words or fewer)
- `source_extractor_2`: sources extractor 2 recorded for the same arm
- `extractors`: whether the two extractors recorded the same `event` and `n`
- `notes`: extractor 1's notes (derivations from percentages, denominators, discrepancies between sources)

## Critical Fields (Must Not Be Missing)

1. `study_id`
2. `record_id`
3. `in_network`
4. `arm_label`
5. `source_locator`
