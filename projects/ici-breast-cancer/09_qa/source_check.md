# Source check, 2026-12-28

The extraction (`05_extraction/round-01_extraction.csv`) came from web searches. It was compared with the PubMed abstracts of the
included reports (PMID 39282906, 40467898, 35961599, 35182721, 39671272, 32966830).

## Corrected

- DOIs of KEYNOTE-522, NeoTRIPaPDL1 and CamRelief in the extraction file.
- Pooled pCR counts in the Results (843/1397 vs 468/1005), heterogeneity statistics, leave-one-out ranges and the weight column of the pCR table.
- Absolute EFS and OS benefits: modelled values (+9.2%, +9.3%) replaced by the 5-year rates observed in KEYNOTE-522 (+9.0%, +4.9%).
- GeparNuevo survival rates are 3-year rates. Round 01 holds them under a 5-year name; round 02 removes them.
- The claim that these data validate pCR as a surrogate endpoint was removed.

## Re-analysis, 2026-12-29

The Methods use the most recent and complete report of each trial. Round 02 of the extraction applies that rule:

| Trial | Round 01 | Round 02 | Source |
| --- | --- | --- | --- |
| GeparNuevo, iDFS (used as EFS) | HR 0.54 (0.27-1.09), 36 months | HR 0.56 (0.32-0.99), 86.4 months | PMID 42008768 |
| GeparNuevo, OS | HR 0.26 (0.09-0.79) | HR 0.33 (0.14-0.79) | PMID 42008768 |
| IMpassion031, OS | not extracted | HR 0.56 (0.30-1.04) | PMC12283416 |

| Outcome | Before | After |
| --- | --- | --- |
| EFS | 0.66 (0.51-0.86), p=0.021 | 0.66 (0.51-0.85), p=0.020 |
| OS | 0.48 (0.00-128.74), k=2 | 0.60 (0.33-1.11), p=0.070, k=3 |

The certainty of EFS was lowered from moderate to low: NeoTRIPaPDL1 reported no EFS benefit (HR 1.076, P=0.76, conference only) and
with it the pooled interval includes 1. OS stays low.

## Open: the search needs an update

NSABP B-59/GeparDouze (NCT03281954, N=1550, PMID 42680950, published 1 September 2026) meets the eligibility criteria. It was presented at
SABCS 2024, inside the conference period named in the Methods, but no search or screening file mentions it. It is only in a sensitivity
analysis (`06_analysis/06_sensitivity_later_evidence.R`):

| Outcome | Main analysis | Plus GeparDouze |
| --- | --- | --- |
| pCR | RR 1.26 (1.16-1.37) | RR 1.20 (1.10-1.32) |
| EFS | HR 0.66 (0.51-0.85) | HR 0.71 (0.57-0.88) |
| OS | HR 0.60 (0.33-1.11) | HR 0.67 (0.41-1.08) |

Including it properly needs an updated search, screening, risk of bias assessment, and new tables, PRISMA flow and certainty ratings.
A 2026 network meta-analysis (doi:10.21037/tcr-2026-1521) counts six neoadjuvant trials and a toripalimab regimen, so other trials may also be missing.
