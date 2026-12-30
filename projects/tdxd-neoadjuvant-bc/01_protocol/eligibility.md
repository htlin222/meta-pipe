# Eligibility criteria

Assembled 2026-12-30 from the two documents the first run used, unchanged in substance: `03_screening/round-01/screening_criteria.md` (title/abstract) and `04_fulltext/nma_eligibility.md` (full text).

## Part 1: title/abstract screening

Review question: neoadjuvant HER2-directed therapy in early breast cancer; NMA of pCR anchored on trastuzumab deruxtecan (T-DXd).

## INCLUDE (any one category)
- **A. tdxd_prospective**: prospective trial (RCT or single-arm, any phase) in stage I-III / inflammatory breast cancer
  with >=1 arm giving T-DXd (DS-8201, Enhertu) as NEOADJUVANT therapy, any HER2 level (positive, low, ultralow).
- **B. tdxd_retro**: retrospective / real-world cohort of neoadjuvant T-DXd (>=5 patients) reporting pCR or response.
- **C. comparator_rct**: RCT in HER2-positive early/locally advanced breast cancer randomising >=2 NEOADJUVANT
  HER2-targeted regimens, where at least one arm contains pertuzumab, T-DM1 or T-DXd, and pCR is an outcome.
  (e.g. NeoSphere, TRYPHAENA, KRISTINE, TRAIN-2, PREDIX HER2, neoCARH, PHERGain randomised part, etc.)
- **companion**: secondary/updated report of a trial in A or C (survival update, subgroup, biomarker, QoL, conference abstract).
  Include it; name the parent trial.

## EXCLUDE
- review, systematic review, meta-analysis, NMA, editorial, commentary, guideline, consensus
- case report or series <5 patients
- metastatic / advanced disease only
- adjuvant or post-neoadjuvant only (e.g. KATHERINE, DESTINY-Breast05) -> exclude
- preclinical, pharmacology, cost-effectiveness, modelling
- trial-in-progress / design-only abstract with no results (reason: "trial in progress", still note trial name)
- non-randomised comparisons of regimens that are not T-DXd (e.g. a retrospective THP vs TCHP cohort)
- HER2-negative neoadjuvant trials with no T-DXd arm

## When in doubt
Mark `unclear` (it advances to full text). A missing abstract alone is never a reason to exclude: judge on the title, and use `unclear` if undecidable.

## Part 2: full-text eligibility (applies at Stage 04b)

A report is INCLUDED at full text if it reports (a) a randomised trial eligible for the network below, (b) a companion report of such a trial, or (c) a prospective study of neoadjuvant T-DXd with pCR (narrative synthesis outside the network). Otherwise EXCLUDE with the matching reason.

Unit of analysis = trial (companion reports are linked to their parent and used only for missing data).

## Treatment nodes (regimen classes)
| node | definition |
|---|---|
| TDXd_THP | T-DXd x4 followed by paclitaxel + trastuzumab + pertuzumab x4 (DESTINY-Breast11) |
| TDXd | T-DXd monotherapy x8 |
| A_HP | anthracycline-containing chemotherapy (sequential or concurrent) with trastuzumab + pertuzumab during the taxane/platinum phase (ddAC-THP, EC-THP, FEC-THP, FEC+HP->THP, FEC-HP->PTC-HP) |
| TCbHP | taxane + carboplatin + trastuzumab + pertuzumab, no anthracycline (TCHP, PCbHP, PTC-HP) |
| THP | taxane + trastuzumab + pertuzumab, no anthracycline / platinum |
| TDM1P | T-DM1 + pertuzumab |
| TDM1 | T-DM1 alone (with or without endocrine therapy) |
| HP | trastuzumab + pertuzumab without chemotherapy (with or without endocrine therapy) |
| TH | taxane + trastuzumab (no pertuzumab) |
| TP | docetaxel + pertuzumab (no trastuzumab) |
| SHRA1811 | trastuzumab rezetecan (SHR-A1811) monotherapy |

## Eligible for the NMA
- RCT, HER2-positive stage I-III (incl. inflammatory), arms mapping to >=2 different nodes above, pCR reported per arm.
- Arms that map to no node (adding atezolizumab, palbociclib, pyrotinib, lapatinib, metformin, other investigational agents) are dropped; the trial stays if >=2 of its arms still map to nodes.
- Not eligible: biosimilar or route (IV vs SC) trials, trials where every arm is the same node (e.g. nab- vs sb-paclitaxel, concurrent vs sequential anthracycline), non-randomised arms, HER2-negative trials.
- PET/response-adaptive designs (PHERGain): use the randomised groups as randomised (ITT), map by initial regimen.

## Outcome
- Primary: total pCR ypT0/is ypN0 in the ITT (randomised) population. If only another definition exists, record it and flag it.
- Secondary: breast pCR ypT0/is; grade >=3 AEs; EFS HR where reported.
