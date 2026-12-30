# Table S10 (notes). Rules used to rate confidence (CINeMA domains) in the Bayesian estimates

Rules were set after a first draft that rated the frequentist estimates, and applied identically to all 55 comparisons
(06_analysis/nma_05_cinema_bayes.R). Confidence starts at high and is lowered one level for each domain with some
concerns and two levels for each domain with major concerns.

- **Within-study bias:** risk of bias of each direct comparison (low 1, some concerns 2, high 3; the worse of its two
  arms), weighted by its contribution to the network estimate (netmeta contribution matrix, random effects). Mean below
  1.5 no concerns; up to 2.25 some concerns; above 2.25 major concerns.
- **Imprecision:** range of no clinically important difference odds ratio 0.80 to 1.25 (chosen post hoc; about 55 fewer
  to 53 more pCRs per 1000 at a baseline of 587 per 1000). 95% credible interval spanning both limits: major concerns;
  interval including 1 or crossing one limit: some concerns.
- **Heterogeneity:** some concerns when the 95% prediction interval would change the conclusion drawn from the credible
  interval (it includes 1 while the credible interval does not, or it spans the whole range while the credible interval
  does not).
- **Incoherence:** Bayesian node splitting P<0.05 major concerns, P<0.10 some concerns. Comparisons with no closed loop
  could not be assessed and were not downgraded (global design-by-treatment test P=0.98, with low power).
- **Indirectness:** indirectness of each trial (low 1, some concerns 2; the response adapted trials PHERGain and Neo-peaks
  had some concerns), weighted by its contribution to the network estimate. Mean below 1.5 no concerns, otherwise some concerns.
  Added after the main analysis (06_analysis/nma_07_indirectness.R).
- **Reporting bias:** not rated.
