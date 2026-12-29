# OS Meta-Analysis

Updated 2026-12-29 with the latest full reports of the included trials. Input: `05_extraction/round-02_extraction.csv`. Script: `04_OS_meta_analysis.R`. Model: inverse variance, random effects (REML), Hartung-Knapp.

| Trial | N | Follow-up (months) | HR (95% CI) | Source |
| --- | --- | --- | --- | --- |
| KEYNOTE-522 | 1174 | 75.1 | 0.66 (0.50-0.87) | 10.1056/NEJMoa2409932 |
| IMpassion031 | 333 | 39 | 0.56 (0.30-1.04) | 10.1038/s41591-025-03725-4 |
| GeparNuevo | 174 | 86.4 | 0.33 (0.14-0.79) | 10.1200/JCO-25-02311 |

**Pooled: HR 0.60 (0.33-1.11), p=0.070; I²=13.8%; 95% prediction interval 0.31-1.17.**

The estimate favors ICI but does not exclude no effect. KEYNOTE-522 is the only pooled trial with 5-year rates: 86.6% vs 81.7%.

The manuscript, the certainty rating (Supplementary Table 4) and the sensitivity analyses with NeoTRIPaPDL1 and GeparDouze (Supplementary Table 5) are in `07_manuscript/`. The earlier version of this report is in the git history.
