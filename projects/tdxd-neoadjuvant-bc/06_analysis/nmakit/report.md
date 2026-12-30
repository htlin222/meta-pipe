# Network meta-analysis report — Primary outcome

_Generated 2026-12-30 12:37 by nmakit 1.2.0. Model: random effects, OR, reference = Anthracycline-THP, small values undesirable._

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

We performed a frequentist network meta-analysis based on graph theory using the R package netmeta (version 3.3.1; meta 8.2.1; R 4.3.3). A random-effects model was fitted with a common between-study heterogeneity variance (tau^2) across comparisons, estimated by restricted maximum likelihood; multi-arm trials were accounted for by adjusting standard errors. Effects are reported as odds ratios with 95% confidence intervals and 95% prediction intervals. Treatments were ranked by P-scores; SUCRA and the probability of being best were obtained from 10000 resamples. Global inconsistency was assessed with the design-by-treatment interaction model (Q between designs, random-effects with full design-by-treatment variance) and local inconsistency by separating indirect from direct evidence (back-calculation). Small-study effects were explored with a comparison-adjusted funnel plot ordered by ranking when at least 10 studies were available. Ranking stability was examined by leave-one-study-out re-estimation of P-scores with tau^2 fixed at its full-network value. Concerns about imprecision, heterogeneity, incoherence were pre-assessed for each estimate with CINeMA-style rules and require reviewer confirmation; within-study bias (risk of bias weighted by percentage contribution), reporting bias, indirectness, incoherence were not assessed for every comparison (see the table), and the rest were not assessed, so no overall confidence rating is given.

## Results (draft)

The network included 14 studies (5,471 participants) comparing 11 treatments (10 designs, 2 multi-arm). Direct evidence was available for 15 of 55 possible pairwise comparisons. Heterogeneity was low to moderate (tau^2 = 0.030; I^2 = 41% [95% CI 0%-74%]). There was no evidence of global inconsistency (design-by-treatment Q = 0.16, df = 3, p = 0.983), and 0 of 8 split comparison(s) showed direct-indirect disagreement at p < 0.10. Compared with Anthracycline-THP, 4 treatment(s) showed a statistically significant difference (T-DXd-THP: OR 1.60 (1.00–2.55); T-DXd: OR 0.59 (0.37–0.94); TP: OR 0.43 (0.18–0.98); HP (chemotherapy-free start): OR 0.24 (0.14–0.44)). T-DXd-THP ranked highest (P-score 0.90; SUCRA 0.90; P(best) 0.53), and remained top-ranked in 90% of the 10 leave-one-study-out analyses that were possible.

## Ranking

| Rank | Treatment | P-score | SUCRA | P(best) | Mean rank | LOO max shift |
| --- | --- | --- | --- | --- | --- | --- |
|  1 | T-DXd-THP | 0.90 | 0.90 | 0.53 | 2.0 | 1 |
|  2 | THP | 0.81 | 0.81 | 0.09 | 2.9 | 1 |
|  3 | T-DM1 | 0.75 | 0.75 | 0.23 | 3.5 | 1 |
|  4 | TCbHP | 0.69 | 0.68 | 0.01 | 4.2 | 2 |
|  5 | SHR-A1811 | 0.64 | 0.64 | 0.11 | 4.6 | 1 |
|  6 | Anthracycline-THP | 0.59 | 0.58 | 0.01 | 5.2 | 2 |
|  7 | T-DM1+P | 0.45 | 0.45 | 0.00 | 6.5 | 3 |
|  8 | T-DXd | 0.27 | 0.28 | 0.00 | 8.2 | 1 |
|  9 | TH | 0.24 | 0.24 | 0.00 | 8.6 | 1 |
| 10 | TP | 0.16 | 0.16 | 0.00 | 9.4 | 0 |
| 11 | HP (chemotherapy-free start) | 0.01 | 0.01 | 0.00 | 10.9 | 0 |

## Confidence in estimates (CINeMA-style pre-assessment)

_Automated rules for the domains shown as assessed; the reviewer must confirm them. Reporting bias and indirectness are never assessed here, and a domain shown as "not assessed" or "not assessable" is not a domain without concerns: no overall confidence is given until every domain has been judged._

| comparison | estimate | prediction | within_study_bias | reporting_bias | indirectness | imprecision | heterogeneity | incoherence | domains_assessed | confidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T-DXd-THP vs THP | 1.24 (0.62–2.48) | 1.24 (0.49–3.14) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DXd-THP vs T-DM1 | 1.26 (0.49–3.24) | 1.26 (0.37–4.24) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DXd-THP vs TCbHP | 1.42 (0.76–2.64) | 1.42 (0.61–3.34) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DXd-THP vs SHR-A1811 | 1.50 (0.59–3.82) | 1.50 (0.45–4.99) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DXd-THP vs Anthracycline-THP | 1.60 (1.00–2.55) | 1.60 (0.80–3.22) | not assessed | not assessed | not assessed | no concerns | some concerns | not assessable | 2 of 6 | not rated |
| T-DXd-THP vs T-DM1+P | 1.93 (0.91–4.09) | 1.93 (0.72–5.22) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DXd-THP vs T-DXd | 2.73 (1.70–4.38) | 2.73 (1.35–5.51) | not assessed | not assessed | not assessed | no concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DXd-THP vs TH | 2.92 (1.29–6.62) | 2.92 (1.00–8.51) | not assessed | not assessed | not assessed | no concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DXd-THP vs TP | 3.75 (1.44–9.77) | 3.75 (1.10–12.78) | not assessed | not assessed | not assessed | no concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DXd-THP vs HP (chemotherapy-free start) | 6.54 (3.07–13.91) | 6.54 (2.41–17.76) | not assessed | not assessed | not assessed | no concerns | no concerns | not assessable | 2 of 6 | not rated |
| THP vs T-DM1 | 1.01 (0.53–1.94) | 1.01 (0.42–2.45) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| THP vs TCbHP | 1.14 (0.85–1.54) | 1.14 (0.66–1.97) | not assessed | not assessed | not assessed | some concerns | no concerns | no concerns | 3 of 6 | not rated |
| THP vs SHR-A1811 | 1.21 (0.56–2.58) | 1.21 (0.44–3.30) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| THP vs Anthracycline-THP | 1.29 (0.78–2.13) | 1.29 (0.62–2.68) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| THP vs T-DM1+P | 1.55 (0.93–2.60) | 1.55 (0.74–3.27) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| THP vs T-DXd | 2.19 (1.10–4.37) | 2.19 (0.87–5.54) | not assessed | not assessed | not assessed | no concerns | some concerns | not assessable | 2 of 6 | not rated |
| THP vs TH | 2.35 (1.49–3.69) | 2.35 (1.19–4.65) | not assessed | not assessed | not assessed | no concerns | no concerns | no concerns | 3 of 6 | not rated |
| THP vs TP | 3.02 (1.53–5.94) | 3.02 (1.21–7.53) | not assessed | not assessed | not assessed | no concerns | no concerns | no concerns | 3 of 6 | not rated |
| THP vs HP (chemotherapy-free start) | 5.26 (3.54–7.80) | 5.26 (2.80–9.86) | not assessed | not assessed | not assessed | no concerns | no concerns | no concerns | 3 of 6 | not rated |
| T-DM1 vs TCbHP | 1.13 (0.55–2.32) | 1.13 (0.43–2.95) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DM1 vs SHR-A1811 | 1.19 (0.44–3.25) | 1.19 (0.33–4.28) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DM1 vs Anthracycline-THP | 1.27 (0.56–2.91) | 1.27 (0.43–3.74) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DM1 vs T-DM1+P | 1.54 (0.67–3.53) | 1.54 (0.52–4.55) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DM1 vs T-DXd | 2.17 (0.84–5.60) | 2.17 (0.64–7.32) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DM1 vs TH | 2.32 (1.05–5.14) | 2.32 (0.82–6.59) | not assessed | not assessed | not assessed | no concerns | some concerns | not assessable | 2 of 6 | not rated |
| T-DM1 vs TP | 2.98 (1.17–7.65) | 2.98 (0.89–9.98) | not assessed | not assessed | not assessed | no concerns | some concerns | not assessable | 2 of 6 | not rated |
| T-DM1 vs HP (chemotherapy-free start) | 5.20 (2.43–11.15) | 5.20 (1.90–14.25) | not assessed | not assessed | not assessed | no concerns | no concerns | not assessable | 2 of 6 | not rated |
| TCbHP vs SHR-A1811 | 1.05 (0.52–2.13) | 1.05 (0.41–2.70) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| TCbHP vs Anthracycline-THP | 1.13 (0.75–1.69) | 1.13 (0.59–2.14) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| TCbHP vs T-DM1+P | 1.36 (0.89–2.07) | 1.36 (0.71–2.61) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| TCbHP vs T-DXd | 1.92 (1.03–3.57) | 1.92 (0.82–4.51) | not assessed | not assessed | not assessed | no concerns | some concerns | not assessable | 2 of 6 | not rated |
| TCbHP vs TH | 2.05 (1.21–3.50) | 2.05 (0.96–4.41) | not assessed | not assessed | not assessed | no concerns | some concerns | not assessable | 2 of 6 | not rated |
| TCbHP vs TP | 2.64 (1.27–5.47) | 2.64 (1.00–6.97) | not assessed | not assessed | not assessed | no concerns | some concerns | not assessable | 2 of 6 | not rated |
| TCbHP vs HP (chemotherapy-free start) | 4.60 (2.99–7.07) | 4.60 (2.37–8.91) | not assessed | not assessed | not assessed | no concerns | no concerns | no concerns | 3 of 6 | not rated |
| SHR-A1811 vs Anthracycline-THP | 1.07 (0.47–2.40) | 1.07 (0.37–3.08) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| SHR-A1811 vs T-DM1+P | 1.29 (0.57–2.92) | 1.29 (0.44–3.75) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| SHR-A1811 vs T-DXd | 1.82 (0.71–4.64) | 1.82 (0.55–6.05) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| SHR-A1811 vs TH | 1.95 (0.81–4.70) | 1.95 (0.62–6.09) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| SHR-A1811 vs TP | 2.50 (0.91–6.88) | 2.50 (0.69–9.07) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| SHR-A1811 vs HP (chemotherapy-free start) | 4.36 (1.92–9.93) | 4.36 (1.49–12.77) | not assessed | not assessed | not assessed | no concerns | no concerns | not assessable | 2 of 6 | not rated |
| Anthracycline-THP vs T-DM1+P | 1.21 (0.67–2.17) | 1.21 (0.53–2.74) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| Anthracycline-THP vs T-DXd | 1.70 (1.07–2.72) | 1.70 (0.85–3.43) | not assessed | not assessed | not assessed | no concerns | some concerns | not assessable | 2 of 6 | not rated |
| Anthracycline-THP vs TH | 1.83 (0.93–3.57) | 1.83 (0.74–4.53) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| Anthracycline-THP vs TP | 2.34 (1.02–5.41) | 2.34 (0.79–6.96) | not assessed | not assessed | not assessed | no concerns | some concerns | not assessable | 2 of 6 | not rated |
| Anthracycline-THP vs HP (chemotherapy-free start) | 4.09 (2.26–7.39) | 4.09 (1.79–9.32) | not assessed | not assessed | not assessed | no concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DM1+P vs T-DXd | 1.41 (0.67–2.99) | 1.41 (0.52–3.81) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DM1+P vs TH | 1.51 (0.77–2.98) | 1.51 (0.60–3.78) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DM1+P vs TP | 1.94 (0.84–4.51) | 1.94 (0.65–5.81) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DM1+P vs HP (chemotherapy-free start) | 3.39 (1.85–6.18) | 3.39 (1.47–7.80) | not assessed | not assessed | not assessed | no concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DXd vs TH | 1.07 (0.47–2.43) | 1.07 (0.37–3.12) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DXd vs TP | 1.38 (0.53–3.59) | 1.38 (0.40–4.69) | not assessed | not assessed | not assessed | some concerns | no concerns | not assessable | 2 of 6 | not rated |
| T-DXd vs HP (chemotherapy-free start) | 2.40 (1.13–5.11) | 2.40 (0.88–6.52) | not assessed | not assessed | not assessed | no concerns | some concerns | not assessable | 2 of 6 | not rated |
| TH vs TP | 1.28 (0.63–2.63) | 1.28 (0.49–3.35) | not assessed | not assessed | not assessed | some concerns | no concerns | no concerns | 3 of 6 | not rated |
| TH vs HP (chemotherapy-free start) | 2.24 (1.28–3.91) | 2.24 (1.02–4.92) | not assessed | not assessed | not assessed | no concerns | no concerns | no concerns | 3 of 6 | not rated |
| TP vs HP (chemotherapy-free start) | 1.74 (0.84–3.61) | 1.74 (0.66–4.60) | not assessed | not assessed | not assessed | some concerns | no concerns | no concerns | 3 of 6 | not rated |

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
| fig1_network | TRUE |  | 0.724 | 0.839 | 6.50 | 4.19 | 2 |
| fig2_league | TRUE |  | 0.983 | 0.977 | 7.15 | 7.75 | 1 |
| fig3_forest | TRUE |  | 0.978 | 0.976 | 7.20 | 4.42 | 1 |
| fig4_beading | TRUE |  | 0.964 | 0.828 | 7.20 | 2.90 | 1 |
| figS1_netsplit | TRUE |  | 0.973 | 0.935 | 7.20 | 4.08 | 1 |
| figS2_rankogram | TRUE |  | 0.959 | 0.955 | 6.22 | 4.40 | 1 |
| figS3_funnel | TRUE |  | 0.959 | 0.954 | 4.50 | 3.60 | 1 |
