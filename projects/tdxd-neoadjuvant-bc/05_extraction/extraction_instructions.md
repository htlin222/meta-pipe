# Dual data extraction instructions (extractor X writes to 05_extraction/extractor_X/)

Inputs
- Eligibility + node definitions: 04_fulltext/nma_eligibility.md (read first)
- Trials and their records: 04_fulltext/trials_for_fulltext.csv (45 trials; record ids, PMIDs, DOIs)
- Abstracts: 03_screening/round-01/enriched_all.csv (column abstract)

Sources you may use: the abstracts in the CSV, PubMed tools (get_article_metadata, get_full_text_article for PMC full text,
find_related_articles, search_articles), ClinicalTrials.gov tools, and web fetch of the publisher/PMC page.
NEVER fill a number from memory. Every number must come from a source you read in this task; record that source.
If you cannot find a number, leave it blank and say why.

## Output 1: arms.csv (one row per randomised arm of EVERY trial, including trials you judge ineligible)
columns:
trial, pmid_source, arm_label (as published), regimen (short description), node (from nma_eligibility.md, or NONE),
n_randomised (ITT), pcr_events (total pCR ypT0/is ypN0, ITT), pcr_definition (exact as reported), pcr_pct_reported,
bpcr_events (ypT0/is), hr_positive_pct, phase, region (global/Europe/China/Japan/US...), stage_or_risk,
nma_eligible (yes/no), exclusion_reason, source_quote (<=25 words verbatim from the source that gives the pCR number), notes
- If only a % is reported, compute events = round(pct*N) and say "derived from %" in notes.
- If the paper reports pCR in an evaluable (not ITT) population, record that N and flag in notes.

## Output 2: report.md
- trials judged eligible for the NMA, with node mapping; trials excluded with reason
- any numbers you were unsure of
