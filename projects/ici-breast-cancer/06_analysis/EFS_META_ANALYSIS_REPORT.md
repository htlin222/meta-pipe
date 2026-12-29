# EFS Meta-Analysis

Updated 2026-12-29 with the latest full reports of the included trials. Input: `05_extraction/round-02_extraction.csv`. Script: `03_EFS_meta_analysis.R`. Model: inverse variance, random effects (REML), Hartung-Knapp.

| Trial | N | Follow-up (months) | HR (95% CI) | Source |
| --- | --- | --- | --- | --- |
| KEYNOTE-522 | 1174 | 75.1 | 0.65 (0.51-0.83) | 10.1056/NEJMoa2409932 |
| IMpassion031 | 333 | 39 | 0.76 (0.47-1.21) | 10.1038/s41591-025-03725-4 |
| GeparNuevo (iDFS) | 174 | 86.4 | 0.56 (0.32-0.99) | 10.1200/JCO-25-02311 |

**Pooled: HR 0.66 (0.51-0.85), p=0.020; I²=0%; 95% prediction interval 0.42-1.02.**

Leave-one-out: 0.67 (0.10-4.53) without KEYNOTE-522, 0.63 (0.32-1.26) without IMpassion031, 0.67 (0.30-1.51) without GeparNuevo. KEYNOTE-522 is the only pooled trial with 5-year rates: 81.2% vs 72.2%.

The manuscript, the certainty rating (Supplementary Table 4) and the sensitivity analyses with NeoTRIPaPDL1 and GeparDouze (Supplementary Table 5) are in `07_manuscript/`. The earlier version of this report is in the git history.
