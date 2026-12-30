# Robustness analyses for a pairwise meta-analysis

Script: `assets/r/10_robustness.R`. It is standalone: it reads one CSV and writes a table, figures, a report,
and Methods and Results paragraphs in `06_analysis/manuscript_snippets/`. Every analysis here is a
**sensitivity analysis**. The primary estimate stays REML with Hartung-Knapp, a prediction interval, and a
Q-profile CI for τ, following Cochrane Handbook v6.5, chapter 10.

## What it runs and why

| Question | Method | Package | Reporting rule |
|---|---|---|---|
| Is the effect probably meaningful? | Bayesian random effects, half-normal τ priors (0.5, 1.0), vague prior on μ; posterior P(benefit), P(beyond MID), P(harm beyond MID) | `bayesmeta` | Report the posterior probabilities next to the frequentist CI. Set the MID in the protocol (`MA_MID`). Priors: Röver 2021, doi:10.1002/jrsm.1475; thresholds for rating certainty: Zeng 2021, doi:10.1016/j.jclinepi.2021.03.026 (both in `methods.bib`). Reporting the probabilities beside the CI is a pipeline setting |
| Could random error explain it? | Trial sequential analysis: Lan-DeMets O'Brien-Fleming, futility, diversity-adjusted RIS, sensitivity grid | `tsaskill` (htlin222/trial-sequential-analysis-skill), cross-checked with `RTSA` | **Supplementary only.** Cochrane Handbook ch. 22 advises against sequential methods for the main conclusions. Report the anticipated effect and state when it was chosen post hoc. Wetterslev 2017, doi:10.1186/s12874-017-0315-7 |
| Small-study effects / publication bias | PET-PEESE; three-parameter selection model; limit meta-analysis; trim-and-fill for comparison only | `metafor::selmodel`, `metasens::limitmeta`; optional `RoBMA`, `metasens::copas` | Show every estimate side by side; never report one "corrected" value. Pair with a **ROB-ME** judgement (BMJ 2023, doi:10.1136/bmj-2023-076754), or ROB-MEN for an NMA. With fewer than 10 trials, interpret all of these as exploratory. Stanley & Doucouliagos 2014, doi:10.1002/jrsm.1095; Rücker 2011, doi:10.1093/biostatistics/kxq046; Bartoš 2023, doi:10.1002/jrsm.1594 |

## How to read disagreement

- **Bayesian and frequentist estimates agree, but the CI crosses 1.** Report the posterior probability of
  benefit, for example "93% probability of any benefit, 54% of exceeding the MID". The evidence is uncertain,
  not negative.
- **TSA says "false-positive risk" or "inconclusive" while p < 0.05.** Downgrade for imprecision under GRADE,
  and say that more trials are needed. Do not overturn the primary estimate.
- **Bias-adjusted estimates move towards the null, or past it.** Small-study effects are plausible. Rate
  publication bias in GRADE using the funnel plot, the adjustment set and the ROB-ME judgement together.
- **Bias-adjusted estimates disagree with each other.** This is common when k is small, because each method
  assumes a different selection process. Report the spread.

## Inputs and settings

- Binary input: `study, eI, nI, eC, nC`, optionally `rob`, and `year` (needed for the TSA). Generic input: `study, yi, sei`.
- `MA_MEASURE`: RR, OR, HR, MD or SMD.
- `MA_LOWER_IS_BETTER`: which direction favours the intervention.
- `MA_MID`: the minimal important difference.
- `MA_TAU_SCALE`: scale of the half-normal prior for the between-trial SD. Default 0.5 for ratios and SMD
  (second model: twice the scale). **Required for a mean difference**, in the unit of the outcome: the 0.5 and
  1.0 of Röver 2021 are for log ratios, and with them a mean difference in, say, mmHg is shrunk towards 0 and
  its interval is far too narrow. Without it the Bayesian analysis is a `NOT RUN` row.
- `TSA_RRR` and `TSA_PC`: the anticipated relative risk reduction and control-arm risk for the TSA.

Installing TSA: `git clone https://github.com/htlin222/trial-sequential-analysis-skill && R CMD INSTALL trial-sequential-analysis-skill`.
That repository also has its own full TSA workflow (`bin/tsa all <project>`) for a standalone TSA paper.

## Manuscript

`manuscript_snippets/robustness_<tag>_methods.md` and `_results.md` hold the paragraphs, written with the
real numbers. Paste them into the statistical-analysis and sensitivity-analysis subsections and edit them
into house style. Put `figures/robustness_<tag>.png`, `figures/tsa_<tag>.png` and
`tables/tsa_sensitivity_<tag>.csv` in the supplement.

An analysis of the set that could not be run (too few trials, an optimiser that did not converge, a package
that is not installed, no arm-level counts for the TSA) is a row with `status` "not run" and the reason in
`tables/robustness_<tag>.csv`, a `NOT RUN` line in the report, and is named at the end of the Methods
paragraph, which lists only the analyses that produced a result. Resolve each one or delete it from the
paragraph on purpose. The primary row's prediction interval uses k − 2 degrees of freedom and is "not
estimable" with fewer than 3 trials (`references/methods-audit.md`).

The Methods paragraph describes only what the script ran. A ROB-ME judgement and funnel plots (`08_bias.R`,
contour-enhanced included) are not part of it: the report lists them under "Not done by this script", and they go
into the Methods only when they were done. The TSA needs a `year` column (order of publication); without it the
TSA is a `NOT RUN` row. Posterior probabilities above 99.5% are written "more than 99%", never "100%".

The primary row's confidence interval is the Hartung-Knapp interval unless that is narrower than the
conventional (Wald) random-effects interval; then the conventional one is reported and the row's note and the
Results paragraph say so (`MA_HK_ADHOC`: `ci` default, `se`, `none`). The conventional interval is always the
second row of the table, the sensitivity analysis Jackson 2017 recommends.
