# Network meta-analysis of diagnostic test accuracy

Script: `assets/r/dta_02_nma_bayes.R` (arm-based ANOVA model, Nyaga et al., Stat Methods Med Res 2018,
doi:10.1177/0962280216669182).

## When to use it

- The protocol asks which of **three or more** index tests (or tools, or thresholds) is most accurate for the
  same target condition in the same population and role.
- At least some studies compared tests in the same participants. Without comparative studies, comparisons
  between tests rest entirely on between-study differences and are at high risk of confounding by setting and
  spectrum; say so and downgrade for indirectness.

## The model

- Each study x test row contributes binomial likelihoods for TP (of the diseased) and TN (of the non-diseased).
- logit(sensitivity) and logit(specificity) = test mean + a **study effect shared by all the tests that study
  evaluated** (bivariate, correlated) + a random effect for each test within a study. Its SD is common to all
  tests by default (`DTA_TAU=common`, one for sensitivity and one for specificity): a pipeline setting. With one
  SD per test (`DTA_TAU=by_test`) a test seen in a single study has no information on its SD, the Uniform(0, 5)
  prior decides it, and the population-averaged accuracy is pulled towards 0.5; the script refuses that case.
- The shared study effect is what lets comparative studies inform the contrasts between tests, in the same way
  a study baseline does in an arm-based treatment NMA. The exchangeability caveats of
  `ma-network-meta-analysis/references/nma-exchangeability.md` apply.
- Reported accuracies are population-averaged (marginal) over both random effects.

## Reporting

- Network plot of tests (nodes) with edges for comparative studies.
- Table: sensitivity, specificity, Youden index with 95% CrI; relative sensitivity and specificity versus the
  reference test with P(higher).
- Rankings (P(best), SUCRA on Youden) are secondary. A test with the best Youden index may still be the wrong
  test if the clinical role values sensitivity over specificity (triage) or the reverse (confirmation); present
  per-1,000 consequences for the role named in the protocol.
- Convergence: Gelman-Rubin < 1.05, effective sample size > 400, trace plots in the supplement.

## Alternatives

- `NMADiagT` (R, Lu et al. 2021): arm-based Bayesian DTA-NMA that also handles an imperfect reference standard.
- `MetaBayesDTA` (web app, Cerullo et al. 2023): latent class models for an imperfect reference standard.
- Comparative bivariate meta-regression (test as covariate, `lme4`) when only two tests are compared.

## References

- Nyaga VN, Aerts M, Arbyn M. ANOVA model for network meta-analysis of diagnostic test accuracy data.
  *Stat Methods Med Res* 2018;27:1766-84. doi:10.1177/0962280216669182
- Yang B, et al. QUADAS-C: a tool for assessing risk of bias in comparative diagnostic accuracy studies.
  *Ann Intern Med* 2021;174:1592-9. doi:10.7326/M21-2234
- Takwoingi Y, et al. Chapter 10: Undertaking meta-analysis. In: Cochrane Handbook for Systematic Reviews of
  Diagnostic Test Accuracy, version 2. Cochrane, 2023.
