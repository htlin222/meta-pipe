# Exchangeability check

Reference: Anthracycline-THP. Margin for disagreement: ratio of ORs outside 0.80-1.25.

| Check | Result |
|---|---|
| Trial risk level differs by treatment (Kruskal-Wallis, descriptive) | P = 0.39 |
| Comparator-arm risk vs log OR (weighted slope) | -0.14 (P = 0.95) |
| Arm-based vs contrast-based disagree | T-DM1, TH, THP, TP |
| Direct-only vs network disagree | none (compared: T-DXd, T-DXd-THP, TCbHP; no direct comparison with Anthracycline-THP: HP (chemotherapy-free start), SHR-A1811, T-DM1, T-DM1+P, TH, THP, TP) |

## How to read this
- Look at the figures before the numbers. If arm levels shift with a modifier but within-trial gaps stay parallel, contrasts are exchangeable and the contrast-based model is the defensible primary analysis.
- If treatments were tested in trials of different risk level (figure 2) and arm-based/causal estimates disagree with contrast-based ones, the average-risk estimators partly reflect *where* each treatment was tested. Report the contrast-based NMA as primary, show the disagreement, and discuss transitivity.
- If within-trial gaps change with a modifier (non-parallel lines; slope in figure 3), relative effects are not exchangeable: use meta-regression on that modifier (nma_12) or restrict the network, and downgrade for intransitivity in CINeMA.
- A model running cleanly with plausible intervals does not show its assumptions hold (Tu & Hodges 2026).

Figures: exchangeability_arms.png, exchangeability_baseline.png, exchangeability_labbe.png, exchangeability_models.png.
