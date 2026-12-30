# Extraction log

## 2026-12-08: first run

- Two independent AI extractors read the abstracts, registry records and open full texts of the 45 trials
  (`extraction_instructions.md`); their arm-level files are `extractor_1/arms.csv` and `extractor_2/arms.csv`, with
  a source and a verbatim quote for every number. No person verified the numbers (project in draft mode).
- `arms_final.csv` holds the 31 arms of the 14 network trials. Every `event`, `n` and `n_eval` in it equals what
  extractor 1 recorded (checked by `build_extraction.py`). Extractor 2 recorded the same `event` and `n` for 29
  of the 31 rows; for the two TRYPHAENA rows (three arms) it found no total pCR (publisher full text not accessible), and the values are
  extractor 1's, derived from the percentages in the FDA label (see `notes` in `extraction.csv`). No written record
  of the reconciliation between the two extractors exists beyond these files.
- Derived values (events computed from a percentage, randomised N derived from analysed N) are flagged arm by arm in
  extractor 1's notes, copied to `notes` in `extraction.csv`; `nma_input_sens_noderived.csv` is the sensitivity
  analysis without them.
- TRYPHAENA arms A and B (41/73 and 41/75) map to the same node and are summed (82/148).
- T-DXd studies outside the network (I-SPY2.2, TALENT) were summarised by one AI agent in
  `rob_and_tdxd/tdxd_evidence.md`; TALENT results come from a press release and a meeting report, not peer reviewed.

## 2026-12-30: rerun on the current pipeline

- `extraction.csv`, `study_map.csv` and `data-dictionary.md` were assembled from the files above by
  `build_extraction.py`, so that the Stage 05 gate can read them. No number was extracted again or changed;
  `arms_final.csv`, `nma_input*.csv`, `study_covariates.csv` and `exchangeability_modifiers.csv` are untouched.
- `study_map.csv` links the 39 included reports to 16 studies. Record IDs are those of the rerun searches; the
  first-run IDs are in `04_fulltext/record_id_map.csv`.
- One report is linked that the first run did not have at this stage: GionM202450, a companion report of PHERGain
  (reason in `04_fulltext/fulltext_decisions.csv`). No number was taken from it.
- `source_locator` says where each number was read. Most are abstracts or registry records, so there is no page,
  table or figure to cite; the cell says "abstract" or names the registry record instead.
