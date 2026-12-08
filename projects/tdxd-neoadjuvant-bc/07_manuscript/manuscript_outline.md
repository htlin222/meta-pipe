# Manuscript Outline & Checklist

> Phase 1 of `ma-manuscript-quarto`. The user asked for an uninterrupted end-to-end run, so this outline
> was filled and used directly, not held for approval. Review it before reusing the manuscript.

## 1. Project Info

- **Topic**: Neoadjuvant trastuzumab deruxtecan (T-DXd) for HER2-positive early breast cancer: Bayesian network meta-analysis of pCR
- **Target journal**: JAMA Oncology style (original investigation)
- **Word limit**: 3,000 (main text); abstract 350
- **Table/figure limits**: 3 tables, 3 main figures (+ supplement)
- **Date**: 2026-12-08
- **PROSPERO ID**: not registered (draft-mode prototype run)

## 2. Key Messages

1. T-DXd followed by THP ranks first for pCR among 11 neoadjuvant HER2-directed regimens (SUCRA 86%). Its advantage over anthracycline-based chemotherapy plus HP is consistent in direction and size (OR 1.60) across every model and sensitivity analysis.
2. That estimate rests on one trial (DESTINY-Breast11). Under a random-effects model its credible interval crosses 1, so certainty is moderate, not high.
3. T-DXd monotherapy (8 cycles) gives lower pCR than T-DXd-THP (OR 0.37, 95% CrI 0.17-0.80). It does not support chemotherapy-free T-DXd outside trials.
4. Against non-anthracycline regimens (THP, TCbHP), T-DXd-THP's advantage is indirect and imprecise. Direct comparisons are needed (ARIADNE, EXTEND and WSG ADAPT-HER2-IV are ongoing).
5. In HER2-low/negative disease, neoadjuvant T-DXd data are sparse and non-comparative (I-SPY2.2, TALENT).

## 3. Narrative Arc

- **Hook**: pCR after neoadjuvant therapy is prognostic, and residual disease drives escalation (T-DM1 in KATHERINE). Maximising pCR is a practical goal.
- **Gap**: DESTINY-Breast11 compared T-DXd-THP only with ddAC-THP, while many centres use anthracycline-free THP or TCbHP. How T-DXd ranks against those regimens is unknown.
- **Approach**: Two-database search, dual subagent screening, dual extraction, Bayesian arm-level NMA anchored through DESTINY-Breast11, frequentist and 7 sensitivity analyses, CINeMA pre-assessment.
- **Main finding**: T-DXd-THP ranks first (OR 1.60 vs anthracycline-THP; robust point estimate, imprecise interval). T-DXd alone is inferior to T-DXd-THP.
- **Significance**: Supports T-DXd-THP as an anthracycline-sparing option with the highest expected pCR, but indirect evidence against THP/TCbHP is weak.

## 4. Methods Checklist (PRISMA-NMA)

- [x] Eligibility (PICO, nodes) — `04_fulltext/nma_eligibility.md`
- [x] Sources: PubMed + Scopus, 2 rounds; ClinicalTrials.gov, FDA label for data
- [x] Screening: dual independent, kappa 0.906 (3-category)
- [x] Extraction: dual independent; 32/32 event counts concordant
- [x] RoB 2 for pCR
- [x] Bayesian RE (gemtc) primary; netmeta REML sensitivity
- [x] Inconsistency: node-splitting, design-by-treatment
- [x] Ranking: SUCRA, P(best)
- [x] Sensitivity analyses (7)
- [x] Certainty: CINeMA automated pre-assessment (4/6 domains)

## 5. Results Plan

| Section | Content | Display |
|---|---|---|
| Study selection | 690 → 492 → 77 reports → 14 RCTs | Fig 1 PRISMA |
| Characteristics | 14 RCTs, 31 arms, 5,471 pts, 11 nodes | Table 1, Fig 2 network |
| Primary | ORs vs anthracycline-THP, SUCRA | Table 2, Fig 3 forest |
| T-DXd contrasts | vs THP, TCbHP, T-DXd mono | text, league (supp) |
| Heterogeneity / inconsistency | tau, I2, node-split | text, supp |
| Sensitivity | 7 analyses | Table 3, supp fig |
| Safety / narrative | DB-11 AE/ILD; I-SPY2.2; TALENT | text |

## 6. Discussion Points

1. Principal findings and certainty.
2. Comparison with DESTINY-Breast11 alone and with prior pairwise analyses (anthracycline vs non-anthracycline: TRAIN-2, neoCARHP, HELEN-006).
3. Biological rationale: ADC payload delivery and front-loading of T-DXd.
4. T-DXd monotherapy and de-escalation.
5. Safety trade-off: fewer grade >=3 AE and LV dysfunction than ddAC-THP; ILD similar.
6. Limitations: single-trial anchor, open-label, pCR as surrogate, node lumping, abstract-only data, response-adapted designs, early arm closure.
7. Implications for research: head-to-head trials vs THP/TCbHP; EFS maturity.

## 7. Overclaim Guardrails

- Do not call T-DXd-THP "superior" to THP/TCbHP (indirect, CrI crosses 1).
- Do not say "significant" for RE estimates whose CrI crosses 1.
- pCR is a surrogate: no survival claims beyond immature EFS HR.
- TALENT figures come from meeting reports: label them as not peer-reviewed.
