# Source check, 2026-12-28

The extraction (`05_extraction/round-01_extraction.csv`) came from web searches. It was compared with the PubMed abstracts of the
included reports (PMID 39282906, 40467898, 35961599, 35182721, 39671272, 32966830).

## Corrected

- DOIs of KEYNOTE-522, NeoTRIPaPDL1 and CamRelief in the extraction file.
- Pooled pCR counts in the Results (843/1397 vs 468/1005), heterogeneity statistics, leave-one-out ranges and the weight column of the pCR table.
- Absolute EFS and OS benefits: modelled values (+9.2%, +9.3%) replaced by the 5-year rates observed in KEYNOTE-522 (+9.0%, +4.9%).
- GeparNuevo survival rates are 3-year rates. The columns `EFS_5yr_*` and `OS_5yr_*` hold them under a 5-year name.
- The claim that these data validate pCR as a surrogate endpoint was removed.

## Open: needs a decision and a re-analysis

| Trial | In the extraction | In the published abstract |
| --- | --- | --- |
| GeparNuevo, invasive disease-free survival (used as EFS) | HR 0.54 (0.27-1.09); 84.9% vs 76.9% | HR 0.48 (0.24-0.97); 85.6% vs 77.2% |
| GeparNuevo, OS | HR 0.26 (0.09-0.79); 95.1% vs 83.1% | HR 0.24 (0.08-0.72); 95.2% vs 83.5% |
| GeparNuevo, median follow-up | 36 months | 43.7 months |
| IMpassion031, OS | not extracted | HR 0.56 (0.30-1.04) |

With the published values (same model: REML, Hartung-Knapp) the pooled results would be:

| Outcome | Reported here | With the published values |
| --- | --- | --- |
| EFS (k=3) | 0.66 (0.51-0.86), P=0.021 | 0.65 (0.46-0.92), P=0.033 |
| OS | 0.48 (0.00-128.74), k=2 | 0.59 (0.26-1.32), P=0.11, k=3 |

The primary outcome (pCR) is not affected.
