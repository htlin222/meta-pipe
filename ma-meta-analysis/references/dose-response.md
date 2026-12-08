# Dose-response meta-analysis

Script: `assets/r/11_dose_response.R`, which uses `dosresmeta`. Use it when studies report the outcome
across several exposure levels, for example intake categories, doses or duration bands. Typical uses are
nutrition and lifestyle exposures, drug doses, and fluid intake against kidney function.

## Recommended practice (2023–2026)

| Step | Recommendation | Reference |
|---|---|---|
| Covariance | Use Greenland-Longnecker for the correlation between estimates that share a reference group. Use Hamling's method when the reference group is not the lowest category. | Orsini 2012; Hamling 2008 |
| Model | **One-stage** random-effects model as the primary analysis: it keeps studies with only two categories and is more stable with sparse data. Use the two-stage model as a sensitivity analysis. | Crippa et al., *Stat Methods Med Res* 2019, doi:10.1177/0962280218773122 |
| Shape | Fit a linear trend plus a restricted cubic spline with 3 knots at the 10th/50th/90th percentiles. Test non-linearity with a Wald test. Fractional polynomials (`fracpol`) are an alternative. | Crippa & Orsini, *J Stat Softw* 2016, doi:10.18637/jss.v072.c01 |
| Dose assignment | Open-ended categories get the category midpoint, with the width of the adjacent category. Convert units before pooling and document every conversion in `05_extraction`. | |
| Continuous outcomes | For eGFR slopes and other mean differences, use `dosresmeta` with `sd` and `n` (MD or SMD), or a random-effects meta-regression of study-level slopes, as in the *Am J Nephrol* 2026 fluid-intake review. | |
| Across agents in an NMA | Use `MBNMAdose` for dose-response NMA (Emax or spline). | Pedder et al. |
| Certainty | GRADE Guidance 38: a dose-response gradient can rate up observational evidence only when it is not explained by confounding or bias. | doi:10.1016/j.jclinepi.2023.09.011 |
| Risk of bias | Use ROBINS-E for exposure studies and ROBINS-I for interventions. | |

## Input format

Use one row per exposure level, with the reference level first in each study.

```
id,author,type,dose,cases,n,logrr,se
1,Smith 2019,ci,0,120,4000,0,
1,Smith 2019,ci,1.5,95,4100,-0.18,0.13
```

`type` takes one of three values: `cc` (case-control), `ci` (cumulative incidence) or `ir` (incidence rate,
with `n` = person-time). The CI bounds `lb` and `ub` can replace `se`.

## Manuscript

`manuscript_snippets/dose_response_<tag>_{methods,results}.md` holds the paragraphs. The figure (spline,
linear trend, knots, dose rug) goes in the main text when dose-response is a primary question, or in the
supplement otherwise. Report the predicted RRs at clinically meaningful doses, not only the per-unit slope.
