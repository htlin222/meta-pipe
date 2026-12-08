# Risk of bias, certainty and reporting for DTA reviews

## Risk of bias

| Tool | Use for | Domains |
|---|---|---|
| **QUADAS-3** (Ann Intern Med 2026, doi:10.7326/ANNALS-25-02104) | Every primary accuracy study | Participants; index test; target condition and reference standard; analysis. Signalling questions → risk of bias per domain, plus applicability concerns for the first three |
| QUADAS-2 (Ann Intern Med 2011, doi:10.7326/0003-4819-155-8-201110180-00009) | Reviews whose protocol was registered before QUADAS-3 | Same four domains |
| **QUADAS-C** (Ann Intern Med 2021, doi:10.7326/M21-2234) | Comparative accuracy studies (two or more index tests) | Adds comparison-specific questions to each domain: were all participants given every test (or randomised between tests)? were tests interpreted blind to each other? same reference standard for both? |

Template (`05_extraction/quadas3.csv`): `study, domain, signalling_answers, risk_of_bias (low/high/unclear),
applicability (low/high/unclear), support`. For comparative studies add `quadas_c_risk`.

Present the judgements as a traffic-light table and a summary bar chart (one bar per domain); do not compute a
total score.

## Certainty: GRADE for test accuracy

- Rate sensitivity and specificity **separately**, because their evidence can differ (GRADE Guidance 21 parts 1
  and 2, J Clin Epidemiol 2020, doi:10.1016/j.jclinepi.2019.12.020 and doi:10.1016/j.jclinepi.2019.12.021).
- Start at high certainty for cross-sectional or cohort accuracy studies of consecutive participants.
- Domains: risk of bias (QUADAS), indirectness (population, test, reference standard, role in the pathway),
  inconsistency (prediction region, not I²), imprecision (CI for TP/FN and FP/TN per 1,000 against a decision
  threshold), publication bias (Deeks' funnel test only with many studies; usually not rated down on tests alone).
- Judge imprecision and inconsistency against thresholds for the per-1,000 numbers that would change the
  decision (a contextualised approach), as part 2 describes.
- Summary of findings table: TP, FN, FP, TN per 1,000 at two or three realistic prevalences, with certainty for
  each row (`dta_per1000_<tag>.csv` already holds the numbers).

## Reporting

- PRISMA-DTA (JAMA 2018, doi:10.1001/jama.2017.19163): 27 items plus the abstract checklist.
- STARD 2015 for each primary study's reporting quality is optional context, not a risk-of-bias tool.
- Cochrane Handbook for Systematic Reviews of Diagnostic Test Accuracy, version 2 (2023): chapter 10 for the
  bivariate and HSROC models and meta-regression.

## Things reviewers object to

- Pooling sensitivity and specificity separately with univariate models.
- Reporting I² for sensitivity or specificity as the main heterogeneity measure; show the prediction region.
- Mixing thresholds without saying so; use one study-specific threshold per analysis or model thresholds
  explicitly (`diagmeta`).
- Reporting PPV/NPV only at the pooled study prevalence.
