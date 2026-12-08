# Network meta-analysis report — Outcome

_Generated 2026-12-08 17:37 by nmakit 1.2.0. Model: random effects, OR, reference = Anthracycline-THP, small values undesirable._

## Quality checklist

| check | result |
| --- | --- |
| heterogeneity | no concerns |
| inconsistency_global | no concerns |
| inconsistency_local | no concerns |
| small_study | no concerns |
| sparse | some concerns |
| ranking | no concerns |

## Methods (draft)

We performed a frequentist network meta-analysis based on graph theory using the R package netmeta (version 2.9.0; meta 9.0.0; R 4.3.3). A random-effects model was fitted with a common between-study heterogeneity variance (tau^2) across comparisons, estimated by restricted maximum likelihood; multi-arm trials were accounted for by adjusting standard errors. Effects are reported as odds ratios with 95% confidence intervals and 95% prediction intervals. Treatments were ranked by P-scores; SUCRA and the probability of being best were obtained from 10000 resamples. Global inconsistency was assessed with the design-by-treatment interaction model (Q between designs, random-effects with full design-by-treatment variance) and local inconsistency by separating indirect from direct evidence (back-calculation). Small-study effects were explored with a comparison-adjusted funnel plot ordered by ranking when at least 10 studies were available. Ranking stability was examined by leave-one-study-out re-estimation of P-scores with tau^2 fixed at its full-network value. Confidence in each estimate was pre-assessed with CINeMA-style rules (imprecision, heterogeneity, incoherence, within-study bias weighted by percentage contribution) and requires reviewer confirmation.

## Results (draft)

The network included 14 studies (5,471 participants) comparing 11 treatments (10 designs, 2 multi-arm). Direct evidence was available for 15 of 55 possible pairwise comparisons. Heterogeneity was low to moderate (tau^2 = 0.030; I^2 = 41% [95% CI 0%-74%]). There was no evidence of global inconsistency (design-by-treatment Q = 0.16, df = 3, p = 0.983), and 0 of 8 split comparison(s) showed direct-indirect disagreement at p < 0.10. Compared with Anthracycline-THP, 4 treatment(s) showed a statistically significant difference (T-DXd-THP: OR 1.60 (1.00–2.55); T-DXd: OR 0.59 (0.37–0.94); TP: OR 0.43 (0.18–0.98); HP (chemotherapy-free): OR 0.24 (0.14–0.44)). T-DXd-THP ranked highest (P-score 0.90; SUCRA 0.90; P(best) 0.52), and remained top-ranked in 90% of leave-one-study-out analyses.

## Ranking

| Rank | Treatment | P-score | SUCRA | P(best) | Mean rank | LOO max shift |
| --- | --- | --- | --- | --- | --- | --- |
|  1 | T-DXd-THP | 0.90 | 0.90 | 0.52 | 2.0 | 1 |
|  2 | THP | 0.81 | 0.81 | 0.09 | 2.9 | 1 |
|  3 | T-DM1 | 0.75 | 0.76 | 0.24 | 3.4 | 1 |
|  4 | TCbHP | 0.69 | 0.68 | 0.01 | 4.2 | 2 |
|  5 | SHR-A1811 | 0.64 | 0.64 | 0.11 | 4.6 | 1 |
|  6 | Anthracycline-THP | 0.59 | 0.58 | 0.01 | 5.2 | 2 |
|  7 | T-DM1+P | 0.45 | 0.46 | 0.01 | 6.4 | 3 |
|  8 | T-DXd | 0.27 | 0.27 | 0.00 | 8.3 | 1 |
|  9 | TH | 0.24 | 0.24 | 0.00 | 8.6 | 1 |
| 10 | TP | 0.16 | 0.16 | 0.00 | 9.4 | 0 |
| 11 | HP (chemotherapy-free) | 0.01 | 0.01 | 0.00 | 10.9 | 0 |

## Confidence in estimates (CINeMA-style pre-assessment)

_Automated rules; reviewer must confirm, and add indirectness and reporting-bias judgements._

| comparison | estimate | prediction | within_study_bias | imprecision | heterogeneity | incoherence | confidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| T-DXd-THP vs THP | 1.24 (0.62–2.48) | 1.24 (0.48–3.24) | some concerns | some concerns | no concerns | not assessable | Low |
| T-DXd-THP vs T-DM1 | 1.26 (0.49–3.24) | 1.26 (0.36–4.42) | some concerns | some concerns | no concerns | not assessable | Low |
| T-DXd-THP vs TCbHP | 1.42 (0.76–2.64) | 1.42 (0.59–3.44) | no concerns | some concerns | no concerns | not assessable | Moderate |
| T-DXd-THP vs SHR-A1811 | 1.50 (0.59–3.82) | 1.50 (0.43–5.20) | some concerns | some concerns | no concerns | not assessable | Low |
| T-DXd-THP vs Anthracycline-THP | 1.60 (1.00–2.55) | 1.60 (0.78–3.29) | no concerns | no concerns | some concerns | not assessable | Moderate |
| T-DXd-THP vs T-DM1+P | 1.93 (0.91–4.09) | 1.93 (0.69–5.40) | no concerns | some concerns | no concerns | not assessable | Moderate |
| T-DXd-THP vs T-DXd | 2.73 (1.70–4.38) | 2.73 (1.32–5.65) | no concerns | no concerns | no concerns | not assessable | High |
| T-DXd-THP vs TH | 2.92 (1.29–6.62) | 2.92 (0.97–8.83) | some concerns | no concerns | some concerns | not assessable | Low |
| T-DXd-THP vs TP | 3.75 (1.44–9.77) | 3.75 (1.05–13.34) | some concerns | no concerns | no concerns | not assessable | Moderate |
| T-DXd-THP vs HP | 6.54 (3.07–13.91) | 6.54 (2.33–18.39) | some concerns | no concerns | no concerns | not assessable | Moderate |
| THP vs T-DM1 | 1.01 (0.53–1.94) | 1.01 (0.40–2.53) | some concerns | some concerns | no concerns | not assessable | Low |
| THP vs TCbHP | 1.14 (0.85–1.54) | 1.14 (0.65–2.01) | some concerns | some concerns | no concerns | no concerns | Low |
| THP vs SHR-A1811 | 1.21 (0.56–2.58) | 1.21 (0.43–3.42) | some concerns | some concerns | no concerns | not assessable | Low |
| THP vs Anthracycline-THP | 1.29 (0.78–2.13) | 1.29 (0.60–2.75) | some concerns | some concerns | no concerns | not assessable | Low |
| THP vs T-DM1+P | 1.55 (0.93–2.60) | 1.55 (0.72–3.36) | some concerns | some concerns | no concerns | not assessable | Low |
| THP vs T-DXd | 2.19 (1.10–4.37) | 2.19 (0.84–5.72) | some concerns | no concerns | some concerns | not assessable | Low |
| THP vs TH | 2.35 (1.49–3.69) | 2.35 (1.16–4.76) | some concerns | no concerns | no concerns | no concerns | Moderate |
| THP vs TP | 3.02 (1.53–5.94) | 3.02 (1.17–7.77) | some concerns | no concerns | no concerns | no concerns | Moderate |
| THP vs HP | 5.26 (3.54–7.80) | 5.26 (2.74–10.08) | some concerns | no concerns | no concerns | no concerns | Moderate |
| T-DM1 vs TCbHP | 1.13 (0.55–2.32) | 1.13 (0.42–3.05) | some concerns | some concerns | no concerns | not assessable | Low |
| T-DM1 vs SHR-A1811 | 1.19 (0.44–3.25) | 1.19 (0.32–4.48) | some concerns | some concerns | no concerns | not assessable | Low |
| T-DM1 vs Anthracycline-THP | 1.27 (0.56–2.91) | 1.27 (0.42–3.88) | some concerns | some concerns | no concerns | not assessable | Low |
| T-DM1 vs T-DM1+P | 1.54 (0.67–3.53) | 1.54 (0.50–4.72) | some concerns | some concerns | no concerns | not assessable | Low |
| T-DM1 vs T-DXd | 2.17 (0.84–5.60) | 2.17 (0.62–7.63) | some concerns | some concerns | no concerns | not assessable | Low |
| T-DM1 vs TH | 2.32 (1.05–5.14) | 2.32 (0.79–6.83) | some concerns | no concerns | some concerns | not assessable | Low |
| T-DM1 vs TP | 2.98 (1.17–7.65) | 2.98 (0.86–10.41) | some concerns | no concerns | some concerns | not assessable | Low |
| T-DM1 vs HP | 5.20 (2.43–11.15) | 5.20 (1.84–14.76) | some concerns | no concerns | no concerns | not assessable | Moderate |
| TCbHP vs SHR-A1811 | 1.05 (0.52–2.13) | 1.05 (0.40–2.79) | some concerns | some concerns | no concerns | not assessable | Low |
| TCbHP vs Anthracycline-THP | 1.13 (0.75–1.69) | 1.13 (0.58–2.18) | some concerns | some concerns | no concerns | not assessable | Low |
| TCbHP vs T-DM1+P | 1.36 (0.89–2.07) | 1.36 (0.69–2.67) | some concerns | some concerns | no concerns | not assessable | Low |
| TCbHP vs T-DXd | 1.92 (1.03–3.57) | 1.92 (0.79–4.64) | no concerns | no concerns | some concerns | not assessable | Moderate |
| TCbHP vs TH | 2.05 (1.21–3.50) | 2.05 (0.93–4.52) | some concerns | no concerns | some concerns | not assessable | Low |
| TCbHP vs TP | 2.64 (1.27–5.47) | 2.64 (0.97–7.21) | some concerns | no concerns | some concerns | not assessable | Low |
| TCbHP vs HP | 4.60 (2.99–7.07) | 4.60 (2.32–9.12) | some concerns | no concerns | no concerns | no concerns | Moderate |
| SHR-A1811 vs Anthracycline-THP | 1.07 (0.47–2.40) | 1.07 (0.36–3.20) | some concerns | some concerns | no concerns | not assessable | Low |
| SHR-A1811 vs T-DM1+P | 1.29 (0.57–2.92) | 1.29 (0.43–3.90) | some concerns | some concerns | no concerns | not assessable | Low |
| SHR-A1811 vs T-DXd | 1.82 (0.71–4.64) | 1.82 (0.52–6.31) | some concerns | some concerns | no concerns | not assessable | Low |
| SHR-A1811 vs TH | 1.95 (0.81–4.70) | 1.95 (0.60–6.33) | some concerns | some concerns | no concerns | not assessable | Low |
| SHR-A1811 vs TP | 2.50 (0.91–6.88) | 2.50 (0.66–9.49) | some concerns | some concerns | no concerns | not assessable | Low |
| SHR-A1811 vs HP | 4.36 (1.92–9.93) | 4.36 (1.44–13.26) | some concerns | no concerns | no concerns | not assessable | Moderate |
| Anthracycline-THP vs T-DM1+P | 1.21 (0.67–2.17) | 1.21 (0.52–2.81) | some concerns | some concerns | no concerns | not assessable | Low |
| Anthracycline-THP vs T-DXd | 1.70 (1.07–2.72) | 1.70 (0.83–3.51) | no concerns | no concerns | some concerns | not assessable | Moderate |
| Anthracycline-THP vs TH | 1.83 (0.93–3.57) | 1.83 (0.71–4.67) | some concerns | some concerns | no concerns | not assessable | Low |
| Anthracycline-THP vs TP | 2.34 (1.02–5.41) | 2.34 (0.76–7.23) | some concerns | no concerns | some concerns | not assessable | Low |
| Anthracycline-THP vs HP | 4.09 (2.26–7.39) | 4.09 (1.74–9.59) | some concerns | no concerns | no concerns | not assessable | Moderate |
| T-DM1+P vs T-DXd | 1.41 (0.67–2.99) | 1.41 (0.50–3.95) | no concerns | some concerns | no concerns | not assessable | Moderate |
| T-DM1+P vs TH | 1.51 (0.77–2.98) | 1.51 (0.59–3.90) | some concerns | some concerns | no concerns | not assessable | Low |
| T-DM1+P vs TP | 1.94 (0.84–4.51) | 1.94 (0.62–6.04) | some concerns | some concerns | no concerns | not assessable | Low |
| T-DM1+P vs HP | 3.39 (1.85–6.18) | 3.39 (1.43–8.03) | some concerns | no concerns | no concerns | not assessable | Moderate |
| T-DXd vs TH | 1.07 (0.47–2.43) | 1.07 (0.35–3.24) | some concerns | some concerns | no concerns | not assessable | Low |
| T-DXd vs TP | 1.38 (0.53–3.59) | 1.38 (0.39–4.89) | some concerns | some concerns | no concerns | not assessable | Low |
| T-DXd vs HP | 2.40 (1.13–5.11) | 2.40 (0.85–6.75) | some concerns | no concerns | some concerns | not assessable | Low |
| TH vs TP | 1.28 (0.63–2.63) | 1.28 (0.48–3.46) | some concerns | some concerns | no concerns | no concerns | Low |
| TH vs HP | 2.24 (1.28–3.91) | 2.24 (0.99–5.06) | some concerns | no concerns | some concerns | no concerns | Low |
| TP vs HP | 1.74 (0.84–3.61) | 1.74 (0.64–4.75) | some concerns | some concerns | no concerns | no concerns | Low |

## Figure legends

**fig1_network** — Network of eligible comparisons. Node size is proportional to the number of participants randomised; edge width and numbers show the number of studies directly comparing each pair; shaded areas mark multi-arm trials.

**fig2_league** — League table of all pairwise comparisons (OR, 95% CI). Lower-left triangle: network estimates (row vs column); upper-right triangle: direct estimates. Bold: 95% CI excludes 1. Treatments ordered by P-score.

**fig3_forest** — Forest plot of network estimates for each treatment versus Anthracycline-THP (OR, 95% CI; grey lines: 95% prediction intervals), ordered by P-score.

**fig4_beading** — Beading plot of ranking metrics. Each bead is one treatment placed on a 0-1 scale for P-score, SUCRA and probability of being best; beads further right indicate better ranking.

**figS1_netsplit** — Direct, indirect and network estimates for comparisons informed by both sources, with the p-value for their disagreement.

**figS2_rankogram** — Rank probabilities for each treatment (rankogram).

**figS3_funnel** — Comparison-adjusted funnel plot: each point is a study-specific effect centred at its comparison-specific pooled effect (comparisons oriented by ranking); dashed lines show the pseudo 95% confidence region; Egger-type test P value shown.

## Figure QC

| figure | pass | clipped_edges | fill_w | fill_h | width_in | height_in | iteration |
| --- | --- | --- | --- | --- | --- | --- | --- |
| fig1_network | TRUE |  | 0.766 | 0.877 | 6.50 | 4.08 | 1 |
| fig2_league | TRUE |  | 0.981 | 0.983 | 7.15 | 7.40 | 1 |
| fig3_forest | TRUE |  | 0.978 | 0.976 | 7.20 | 4.42 | 1 |
| fig4_beading | TRUE |  | 0.964 | 0.828 | 7.20 | 2.90 | 1 |
| figS1_netsplit | TRUE |  | 0.974 | 0.935 | 7.20 | 4.08 | 1 |
| figS2_rankogram | TRUE |  | 0.959 | 0.955 | 6.22 | 4.40 | 1 |
| figS3_funnel | TRUE |  | 0.959 | 0.954 | 4.50 | 3.60 | 1 |
