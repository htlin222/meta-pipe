# State-of-the-art methods for NMA of a binary outcome: gap analysis (2019-2026)

Reviewed December 2026 for the arm-level Bayesian template (`assets/r/nma_15_bayes_armlevel.R`). Worked case:
pCR in neoadjuvant HER2+ breast cancer, with 14 RCTs, 31 arms and 11 nodes. Two T-DXd nodes join the network
through a single three-arm trial (a spur).

**Verification key.** **[V]** means checked against the source's full text or a primary page during this review.
**[V-abs]** means checked against the PubMed abstract only. **[V-pkg]** means checked against the package source,
installed package or CRAN/pkgdown reference. **[U]** means unverified (from memory or secondary sources), so check it
before citing.

## 0. Where the guidance stands (December 2026)

- **Cochrane Handbook v6.5, chapter 11 (Undertaking NMA)** [V]. Content was last updated October 2019. It recommends
  SIDE/node-splitting as "a recommended local approach". It warns that "tests for incoherence have low power" and
  that "the absence of statistically significant incoherence is not evidence for the absence of incoherence". It
  endorses comparison-adjusted funnel plots for small-study effects, while stressing non-statistical considerations.
  It says inference "based solely on the probability of being ranked as the best" misleads. It also says a common
  tau is a judgement, not a default truth.
- **PRISMA-NMA 2015** (32 items) is still the current extension. An update aligned with PRISMA 2020 is in
  development: protocol 2025 [V-abs], scoping review JCE 2025 [V-abs]. The update will add transitivity/homogeneity
  methods, node definition and modern modelling. No PRISMA-NMA 2025/2026 statement has been published (web search,
  December 2026).
- **GRADE NMA series**:
  - Advances (2018).
  - Sparse-network imprecision (2019).
  - Incoherence (2019).
  - Minimally contextualised and partially contextualised conclusions (BMJ 2020).
  - GRADE 33 on imprecision (2021).
  - Concept 5 on intransitivity (2023).
  - Concept 6 on external indirect evidence (2023).

  All [V-abs]. The GRADE Working Group also announced GRADErater, an automated certainty-rating tool (JCE 2026)
  [V-abs].
- **AI in evidence synthesis**: in 2025, Cochrane, Campbell, JBI and the Collaboration for Environmental Evidence
  (CEE) issued a joint position statement endorsing **RAISE**. Authors remain accountable. AI may be used only where
  it does not weaken rigour. Any AI that "makes or suggests judgements" must be fully and transparently reported
  [V, from the published statement summary]. In 2025 the Cochrane Rapid Reviews Methods Group also said AI should
  not fully automate any step [V-abs].

## 1. Gap table

Severity levels:

- **C (critical)**: a BMJ/Lancet-level reviewer or the GRADE/CINeMA framework would flag it as a flaw.
- **I (important)**: expected in a 2024-2026 high-impact NMA.
- **N (nice-to-have)**.

| # | Component | SOTA recommendation (source) | Our practice | Sev. | R implementation | How to report |
|---|---|---|---|---|---|---|
| 1 | Heterogeneity prior | Use an informative empirical prior (Turner 2012 IJE; Turner 2015 Stat Med [V]) or a weakly informative half-normal (Röver 2021 [V]: HN(0.5) on tau for log-OR keeps P(tau>1)=4.6%) when studies per comparison are few. GRADE 2019: sparse networks with a common tau give "spuriously wide" intervals, so plan sensitivity analyses with informative priors and FE [V-abs]. | Uniform(0,2) on sd as primary; HN(0.5) as sensitivity | I (C for spur) | `gemtc::mtc.model(net, likelihood="binom", link="logit", linearModel="random", hy.prior=mtc.hy.prior("var","dlnorm",-2.29,0.401))` [V-pkg; dlnorm 2nd arg is a precision]; shortcut `mtc.hy.empirical.lor("semi-objective","pharma-pharma")` = LN(-3.23, 1.88²) [V-pkg]; `multinma::nma(..., prior_het=log_normal(-2.29,1.58), prior_het_type="var")` [V-pkg] | State the prior with its source, scale (tau² vs tau) and implied median/95% range. Report posterior tau with CrI under every prior. |
| 2 | Prediction intervals | Present prediction intervals routinely (Riley 2011; IntHout 2016). CINeMA's heterogeneity domain compares CI **and PI** with the range of equivalence; concern arises when the PI would change the conclusion (Nikolakopoulou 2020 [V]). | None | C | `multinma::relative_effects(fit, all_contrasts=TRUE, predictive_distribution=TRUE)` [V-pkg]. gemtc: from samples, draw `d_new ~ N(d_XY, sd.d^2)` per iteration. `netmeta(..., prediction=TRUE)` [V-pkg] | Add a 95% PrI column to the league table/forest. Say "PrI reflects the expected effect in a new trial setting." |
| 3 | Global inconsistency, Bayesian | Fit an unrelated mean effects (UME) model and compare it with the consistency model by posterior mean residual deviance and DIC. Use a deviance-deviance plot to find poorly fitting arms (NICE DSU TSD 4; Dias 2013 MDM 4). | Frequentist design-by-treatment (DBT) only | I | `gemtc::mtc.model(net, type="ume", ...)` [V-pkg: `mtc.model.ume` exists]; `multinma::nma(..., consistency="ume")` then `dic(fit_ume)` and `plot(dic(fit_cons), dic(fit_ume), show_uncertainty=FALSE)` [U for plot args] | Table of Dbar, pD and DIC for each model, plus the dev-dev plot in the supplement. |
| 4 | Local inconsistency | Use SIDE/node-splitting (Dias 2010; Cochrane ch 11 [V]). Low power means non-significance is not evidence of coherence [V]. | Bayesian node-split plus back-calculation | N | Already done. Add `netmeta::netheat(nm, random=TRUE)` and `decomp.design(nm)` (Krahn 2013) [V-pkg]. List contrasts that **cannot** be split (spur, multi-arm-only). | Report every splittable contrast (direct, indirect, network, p), and name the non-splittable ones explicitly. |
| 5 | Transitivity | Prespecify effect modifiers and compare their distribution across comparisons (Cochrane ch 11 [V]; Jansen & Naci 2013; Cope 2014). GRADE concept 5 weighs credibility, strength and distribution of effect modification [V-abs]. Spineli 2024 found statistical tests suboptimal. Spineli 2025 proposes Gower dissimilarities plus hierarchical clustering to locate intransitivity "hot spots" [V-abs]. | Tabulated phase/region/year only | C | Per-comparison modifier table (§2.3). `rnmamod::gower_distance(input)`, `rnmamod::comp_clustering(input, drug_names, threshold=0.13, get_plots=TRUE)`, `dendro_heatmap()` [V-pkg, rnmamod 0.5.1] | Methods: list modifiers with their rationale. Results: a modifier-by-comparison table, a dissimilarity heatmap and a judgement per comparison. |
| 6 | Network meta-regression / subgroup NMA | Use meta-regression on prespecified modifiers or baseline risk, with shared interaction coefficients (TSD 3; Dias 2013 MDM 3). When trials report subgroup counts, a stratified NMA avoids ecological bias. | None | I | `gemtc::mtc.model(net, type="regression", regressor=list(coefficient="shared", variable="prop_hrpos", control="TH"))` [V-pkg: `mtc.model.regression(model, regressor)`; regressor fields per gemtc docs, U]; `multinma::nma(..., regression=~.trt:prop_hrpos)` [U for AgD-only]. Subgroup NMA = rerun template on HR+/HR- arm counts. | Report beta (CrI), the change in tau and DIC versus no regression. Flag it as low-power and exploratory with 14 trials. |
| 7 | Certainty (all six domains) | CINeMA: within-study bias and indirectness through the contribution matrix; reporting bias; imprecision against a range of equivalence; heterogeneity through PI; incoherence through SIDE, or the global DBT test where only direct or only indirect evidence exists [V]. Downgrading is a judgement, not software arithmetic [V]. | 4/6 domains (no indirectness, no reporting bias) | C | `netmeta::netcontrib(nm)` [V-pkg] for the contribution matrix; CINeMA web app (frequentist netmeta engine) | One CINeMA table per contrast versus the reference, with a domain-level rationale. Disclose that CINeMA runs frequentist estimates alongside the Bayesian primary analysis. |
| 8 | Reporting bias across the network | ROB-MEN combines within-study missing results, across-study assessment, NMA contribution and small-study meta-regression. It is incorporated into CINeMA (Chiocchia 2021 [V-abs]). | Comparison-adjusted Egger | C | ROB-MEN Shiny app; trial-registry check (ClinicalTrials.gov results versus publication) for every included trial plus known unpublished trials | A ROB-MEN table that feeds the CINeMA reporting-bias domain. |
| 9 | Small-study effects | Asymmetry tests need ≥10 studies per comparison (Sterne 2011). Comparison-adjusted funnel plots need a meaningful ordering such as newer versus older (Chaimani 2013; Cochrane ch 11 [V]). | Egger-type test on the whole network | I | `netmeta::funnel(nm, order=<new-to-old>, method.bias="Egger", linreg=TRUE)` [V-pkg args]; present it descriptively | "With <10 trials per comparison, tests were not interpreted inferentially." |
| 10 | Drawing conclusions | GRADE minimally contextualised (threshold = null) or partially contextualised (thresholds = MID): group interventions into categories by effect versus reference **and** certainty (Brignardello-Petersen BMJ 2020 m3900/m3907 [V-abs]). Used by Lancet 2024 obesity NMA ("categorise interventions") [V-abs]. | SUCRA plus P(best) as headline | C | Custom: from posterior draws compute OR and absolute RD versus reference, P(RD>MID), then a category × CINeMA level table (no package) | A colour-coded summary table (Vitruvian-style or GRADE NMA table) as the main display. Ranking goes to the supplement. |
| 11 | Ranking | State the treatment hierarchy question and choose a metric to match (Salanti 2022 AJE [V-abs]; Papakonstantinou 2022). Report uncertainty around the hierarchy, using POTH (Wigle 2025 Stat Med [V-abs]) or rank CrIs. MID-adjusted ranks are an option (Curteis 2025 [V-abs]). SUCRA without effect sizes misleads (Mbuagbaw 2017; Cochrane ch 11 [V]). | SUCRA, P(best) | I | `gemtc::rank.probability(res, preferredDirection=1)`; `multinma::posterior_ranks(fit, lower_is_better=FALSE)`, `posterior_rank_probs(fit, cumulative=TRUE)` [U for arg names]; `netmeta::netrank(nm, method="SUCRA", nsim=10000)` [V-pkg]; POTH: implementation [U] | Give the hierarchy question in the methods. Report median rank (95% CrI), SUCRA and POTH, alongside the effects. |
| 12 | Imprecision thresholds | Set CI/CrI against prespecified thresholds, then consider optimal information size (OIS) (GRADE 33, 2021 [V-abs]). Use the absolute scale. | Not prespecified | I | Absolute RD = expit(logit(p_ref)+d) − p_ref per draw; p_ref from a meta-analysis of reference arms. `multinma::predict(fit, baseline=distr(qnorm, m, s), type="response")` [U args] | Prespecify an MID for pCR (for example 5 or 10 percentage points; justify it) in the protocol. |
| 13 | Threshold analysis | Report how much an estimate or study would have to change before the decision changes (Phillippo 2018 JRSS-A; 2019 Ann Intern Med [V-abs]). | `assets/r/nma_18_decision_threshold.R` (exact marginal RE GLS `V_re = V_lik + E[tau^2]*I`, verifying `max|H*X - I| < 1e-10`) | I | `Rscript assets/r/nma_18_decision_threshold.R <contrast_csv> [gemtc_rds]` using `nmathresh::nma_thresh(..., nmatype="fixed", lhood=V_re, post=solve(t(X)%*%solve(V_re)%*%X), X=X, trt.code=...)` [V-pkg] | A 3-column aligned forest plot of decision-invariant intervals per study or contrast alongside MID `P(effect > MID)` and 95% PrI. Highlight trials whose switch threshold lies inside their own 95% CI. |
| 14 | Surrogate endpoint framing | pCR (ypT0/is ypN0) is prognostic for the patient but **not** validated at trial level. CTNeoBC: R² for EFS 0.03, for OS 0.24 (Cortazar 2014 [V-abs]). In 54 RCTs, R² for DFS was 0.14 and for OS 0.08, with no surrogacy in HER2+ (Conforti 2021 BMJ [V-abs]). Surrogate claims need trial-level validation (Ciani 2017; bivariate NMA, Bujkiewicz 2019 [V-abs]). | Discussed qualitatively | I | Optional: bivariate NMA pCR-EFS where EFS exists (Bujkiewicz 2019; NICE DSU TSD 20) | Discussion: "Differences in pCR should not be extrapolated to survival." Rate indirectness for the decision outcome. |
| 15 | Model fit and convergence | Report residual deviance versus number of data points, pD and DIC, plus leverage plots (TSD 2). Report PSRF/trace together with effective sample size and Monte Carlo error. | PSRF, traces, residual deviance | N | `coda::effectiveSize(res$samples)`, `summary(res)` time-series SE; multinma gives Rhat, bulk/tail ESS and divergences automatically | Table: Dbar vs n data points, pD, DIC, max PSRF, min ESS. |
| 16 | Software | multinma (Stan/HMC, Phillippo) brings consistency, UME, node-split, RE predictive, regression and ML-NMR into one framework. gemtc is still valid but JAGS-based. Cross-check with frequentist netmeta. | gemtc plus netmeta | N | `multinma::set_agd_arm(df, study, trt, r=r, n=n, trt_ref="TH")`, `nma(net, trt_effects="random", likelihood="binomial", link="logit", prior_het=half_normal(0.5))` [V-pkg] | Name the package versions and samplers. |
| 17 | Population adjustment / ML-NMR | ML-NMR (Phillippo 2020 JRSS-A) and TSD 18 apply when IPD is available for ≥1 trial. | None | N (not applicable without IPD) | `multinma::set_ipd()` + `add_integration()` | State that IPD were not available. |
| 18 | LLM-assisted screening and extraction | RAISE / joint 2025 position statement: humans stay accountable; report the tool, version, prompts, role and validation; AI that suggests judgements must be disclosed [V]. PRISMA 2020 asks for automation tools in methods (items 8-9). | Independent LLM instances, double | C | Pipeline logs: model ID/version, date, prompts (supplement), agreement metrics (kappa), human verification of 100% of the pCR counts and of all disagreements | Methods paragraph (upgrade 10). Name the human who verified the extracted numerators and denominators. |
| 19 | Absolute effects | GRADE NMA presentations give absolute effects per 1000 from a baseline risk (BMJ 2020 [V-abs]; TSD 5 [U]). | OR only | I | See row 12 | Summary-of-findings table: OR, RD per 1000 and certainty. |
| 20 | Reporting | PRISMA-NMA 2015 plus PRISMA 2020 items (an updated PRISMA-NMA is pending) [V-abs]. ISPOR good practice (Jansen 2011 [V-abs]). | PRISMA-NMA checklist | I | `nma-reporting-checklist.md` | Add PRISMA 2020 items for automation, certainty and the data-sharing statement. |

### 1a. What recent high-impact NMAs report (abstracts only, [V-abs])

| Paper | Model | Certainty | Notable extras |
|---|---|---|---|
| Noetel, BMJ 2024 (exercise for depression) | Bayesian arm-based multilevel NMA | CINeMA | Duplicate screening, extraction and RoB |
| Karlsson, BMJ 2024 (acute migraine) | Random-effects NMA | CINeMA | Vitruvian plots; patient/clinician panel co-designed and interpreted the review |
| Shi, Lancet 2024 (obesity drugs) | Frequentist random effects | GRADE NMA | Absolute effects; interventions **categorised** (contextualised framework); PROSPERO |
| Ma, BMJ 2025 (EGFR-TKI cardiac AEs) | Frequentist random effects | CINeMA | Pairwise meta-analyses alongside the NMA |
| Ibrahim, BMJ 2025 (covid-19 non-severe) | NMA in a living-review framework | GRADE | Duplicate abstraction by pairs of reviewers |

The common core is duplicate human review, RE NMA, a formal certainty framework (CINeMA or GRADE NMA) with
**absolute effects**, and conclusions by category rather than by SUCRA.

## 2. Recommendations for this network

### 2.1 The single-trial spur (T-DXd nodes)

What the data can identify:

- The two T-DXd nodes connect only through one three-arm trial (T-DXd, T-DXd→THP and a comparator C). Every
  "T-DXd vs X" estimate (X ≠ C) is d(T-DXd,C) from that trial plus d(C,X) from the rest of the network.
- No independent loop passes through the T-DXd nodes. A multi-arm trial's internal loop is coherent by construction
  (Higgins 2012).
- So for every T-DXd contrast:
  - node-splitting is **impossible**;
  - DBT and UME carry **no information**;
  - local coherence cannot be assessed.

Report these contrasts as "incoherence not assessable". Do not report them as "no evidence of inconsistency"
(Cochrane ch 11 [V]).

- The between-trial variability of T-DXd effects is **not estimable** from the data. Under the common-tau
  assumption it is borrowed from the other comparisons.
- In an RE model the spur trial's effect is a draw from N(d, tau²). The posterior SD of d(T-DXd,C) is therefore
  roughly √(se² + tau²). The width of these intervals is largely prior-driven, which is the GRADE 2019 "spurious
  imprecision" mechanism [V-abs].

What can be concluded:

- **Can**: the within-trial comparison of the two T-DXd strategies and C (randomised, unbiased within trial).
- **Can, with lower certainty**: indirect statements T-DXd vs X. These are only as credible as the transitivity
  between the spur trial's population and the trials that inform C vs X.
- **Cannot**:
  - a claim that T-DXd regimens are "best" overall from P(best)/SUCRA alone;
  - any statement about heterogeneity or replicability of the T-DXd effect;
  - survival inference (see §2.4).

Certainty (GRADE / CINeMA):

- **Within-study bias**: the spur trial contributes about 100% of the T-DXd–C information. Its RoB 2 judgement for
  pCR therefore sets this domain. Things to check: open label, whether pathology was assessed blind (pathologists
  usually are blind to arm), the early-closed arm and an ITT denominator.
- **Imprecision** (GRADE 33): judge the CrI against the prespecified MID on the absolute scale. A single trial
  rarely meets the optimal information size unless the effect is large.
- **Heterogeneity** (CINeMA): with one study there is no observed heterogeneity. Judge it from the **prediction
  interval** under the common tau, and compare the PrI with the CrI against the range of equivalence. If the PrI
  crosses the threshold and the CrI does not, rate "some concerns".
- **Incoherence**: for the direct T-DXd–C contrast, "no concerns" (direct only, no loop).
  - For indirect-only T-DXd–X contrasts, CINeMA uses the global DBT test [V]. Because DBT cannot see the spur, we
    recommend treating these as **"some concerns" by default**, documented as "not assessable".
  - Do **not** also rate down for intransitivity for the same reason. Avoid double counting (GRADE incoherence
    2019 [V-abs]; concept 5 2023 [V-abs]).
- **Indirectness / intransitivity**: the decisive domain for T-DXd–X. Compare the spur trial's effect modifiers
  (§2.3) with those of the trials that inform C–X. Expect at least "some concerns". A newer-era, higher-risk,
  centrally reviewed population versus older trials is a credible source of effect modification.
- **Expected outcome**: indirect T-DXd–X contrasts are seldom above **low** certainty. The direct T-DXd–C contrast
  may reach moderate or high.

Show robustness:

1. Report T-DXd contrasts under FE, Uniform(0,2), HN(0.5) and the Turner prior side by side.
2. Run a threshold analysis on the spur trial's contrast: how large a bias in d(T-DXd,C) would change the
   preferred treatment.
3. Run a leave-out of the early-closed arm (already done).
4. Run an ITT versus evaluable-denominator sensitivity on the spur trial specifically.

### 2.2 Heterogeneity prior: is Turner appropriate, and which parameters?

All values are [V]: Turner 2015 Table IV read from full text; Turner 2012 values read from the gemtc package tables.
The priors are log-normal on **tau²** for log-OR: log(tau²) ~ N(mu, sigma²). The logit link makes log-OR the right
scale.

| Source / category | Comparison type | mu | sigma | Median tau² (tau) | 95% range tau |
|---|---|---|---|---|---|
| Turner 2012: semi-objective | pharma vs pharma | -3.23 | 1.88 | 0.040 (0.20) | 0.03-1.26 |
| Turner 2012: semi-objective | pharma vs control | -3.02 | 1.85 | 0.049 (0.22) | — |
| Turner 2015: signs/symptoms reflecting continuation/end of condition | pharma vs pharma | -2.29 | 1.58 | 0.101 (0.32) | 0.07-1.50 |
| Turner 2015: biological markers (dichotomised) | pharma vs pharma | -2.00 | 1.58 | 0.135 (0.37) | 0.08-1.73 |
| Turner 2015: cause-specific mortality/major morbidity/composite | pharma vs pharma | -3.95 | 1.79 | 0.019 (0.14) | — |

How to classify pCR:

- pCR is a histopathological, blinded-assessable binary endpoint.
- Turner 2012 has three groups (mortality, semi-objective, subjective) and pCR fits **semi-objective** there.
- Turner 2015 has 16 categories. pCR (absence versus continuation of invasive disease at surgery) maps most naturally
  to **"signs/symptoms reflecting continuation/end of condition"**. In that paper this category is grouped as
  "subjective", which gives a more conservative and wider prior.
- Every comparison here is active versus active on a trastuzumab-based backbone, so use the **pharmacological vs
  pharmacological** column.
- **Recommendation**: primary RE prior = Turner 2015 continuation/end of condition, pharma–pharma,
  **LN(-2.29, 1.58²) on tau²**:
  - gemtc: `mtc.hy.prior("var", "dlnorm", -2.29, 0.401)`
  - multinma: `prior_het = log_normal(-2.29, 1.58), prior_het_type = "var"`
- Sensitivity priors:
  - Turner 2012 semi-objective, pharma–pharma: LN(-3.23, 1.88²), the tighter option. gemtc
    `mtc.hy.empirical.lor("semi-objective", "pharma-pharma")`.
  - HN(0.5) on tau.
  - Uniform(0,2) on tau, demoted from primary. Röver 2021 notes that bounded uniform priors are hard to justify and
    can be anti-conservative or overly conservative [V].
- Caveats to state:
  - The priors come from Cochrane pairwise meta-analyses of all specialties. They are not oncology-specific or
    NMA-specific.
  - The outcome classification is a judgement.
  - Choose and register the prior **before** fitting.

### 2.3 Transitivity: effect modifiers for pCR in HER2+ disease

Prespecify the candidates in the protocol, with rationale. The two most important are:

- **pCR definition** (ypT0/is ypN0 vs ypT0 ypN0 vs breast-only ypT0/is). Cortazar 2014 showed the definitions are
  not interchangeable [V-abs].
- **HR status**. CTNeoBC found that pCR–outcome associations differ by HER2+/HR- vs HR+ subgroup [V-abs]. Baseline
  pCR rates are much lower in HR+ disease [U: well established, but cite a trial-level source].

| Modifier | Arm-level aggregate operationalisation | Why |
|---|---|---|
| HR status | % HR+ per trial; HR+/HR- pCR counts where reported | Strong modifier of pCR level and plausibly of the anti-HER2 effect |
| pCR definition | Categorical per trial: ypT0/is ypN0, ypT0 ypN0, ypT0/is | Outcome definition; mixing biases the contrasts |
| Stage / nodal status | % cT3-4, % cN+, inclusion of inflammatory BC, operable vs locally advanced | Higher-risk populations have different pCR rates and possibly different effects |
| Chemotherapy backbone | Anthracycline-containing vs not; platinum; taxane type | Part of the node definition; check lumping |
| Number of cycles / duration | Planned weeks of preoperative therapy; % completing | Exposure-response |
| HER2 blockade intensity | Single vs dual vs ADC | Node definition (transitivity across nodes) |
| HER2 testing and pathology review | Central vs local HER2 confirmation; central vs local pCR review | Measurement of eligibility and outcome |
| Denominator | ITT vs evaluable; response-adapted design | Methodological modifier, already a sensitivity analysis |
| Era / region | Accrual midpoint year; Asia-only | Proxy for staging, pathology and supportive care |
| Risk of bias | RoB 2 overall for pCR | CINeMA within-study bias |

How to assess these with arm-level data:

1. Tabulate each modifier by trial, then summarise by **direct comparison** (median/range) (Jansen & Naci 2013;
   Cope 2014).
2. Compute Gower dissimilarities and comparison clustering with `rnmamod::comp_clustering()` (Spineli 2025)
   [V-pkg]. Use the semi-objective/subjective thresholds the package documents. A 0.13 threshold appears in the
   example as a "general research setting" [V-pkg].
3. Where ≥50% of trials report HR-stratified pCR counts, fit the **HR-stratified NMA**: same model, separate
   networks or a shared-interaction model. This is preferred over meta-regression on %HR+ (ecological bias, 14
   trials).
4. Run meta-regression on %HR+ and accrual year as exploratory analyses only.
5. Make a judgement per comparison as GRADE concept 5 asks: credibility, strength and distribution.

### 2.4 Surrogate framing

- State that pCR is the analysed endpoint. Trial-level surrogacy for EFS/OS is not established (Cortazar 2014;
  Conforti 2021) [V-abs].
- Make no claims about survival.
- If EFS hazard ratios exist for ≥3-4 trials, consider a bivariate NMA (Bujkiewicz 2019) as a secondary analysis.
- When certainty is applied to decisions, rate down for indirectness with respect to the patient-important outcome.

## 3. Prioritised upgrade list (top 10), with BMJ-style methods wording

**1. Prediction intervals for all contrasts (C).** Add `predictive_distribution=TRUE` in multinma, or posterior
draws N(d, tau²) in gemtc, plus a PrI column in the league table and forest plot.
> We calculated 95% prediction intervals for every pairwise comparison from the posterior distribution of the
> random-effects model, to describe the range of effects expected in a new trial setting. Prediction intervals
> informed the heterogeneity domain of the certainty assessment.

**2. Prespecified empirical heterogeneity prior plus a prior sensitivity grid (I; C for spur).** Primary:
LN(-2.29, 1.58²) on tau². Grid: Turner 2012 semi-objective, HN(0.5), Uniform(0,2), FE. Implement as one template
argument `HY_PRIOR`.
> For the between-trial variance we used an informative log-normal prior (mean −2.29, SD 1.58 on the log
> variance scale). Turner and colleagues derived this distribution empirically for pharmacological comparisons of
> outcomes reflecting continuation or end of the condition. We chose it because most comparisons in the network
> were informed by a single trial. In sensitivity analyses we used an alternative empirical prior, a half-normal
> prior (scale 0.5) on the between-trial standard deviation, a uniform prior (0 to 2), and a fixed-effect model.

**3. Full six-domain CINeMA with ROB-MEN (C).** Add indirectness through the contribution matrix
(`netmeta::netcontrib`) and reporting bias through ROB-MEN and a registry check.
> We assessed confidence in each network estimate with CINeMA across six domains. The domains were within-study
> bias, reporting bias (using ROB-MEN), indirectness, imprecision, heterogeneity and incoherence. For within-study
> bias and indirectness we used the percentage contribution matrix. Two reviewers made judgements independently and
> resolved disagreements by discussion.

**4. GRADE contextualised conclusions instead of SUCRA headlines (C).** A script maps posterior draws to
categories: "among the most effective", "intermediate", "no different from reference", each by certainty.
> We drew conclusions with the GRADE minimally (and, using a prespecified minimal important difference of X
> percentage points in pCR, partially) contextualised framework. We grouped regimens by the magnitude of their
> effect relative to trastuzumab plus chemotherapy and by the certainty of evidence. Ranking metrics are reported
> as secondary.

**5. Structured transitivity assessment (C).** Add a prespecified modifier table, the comparison-level summary,
rnmamod Gower clustering and an HR-stratified NMA.
> Before analysis we prespecified the following potential effect modifiers: hormone receptor status, pCR
> definition, clinical stage and nodal status, chemotherapy backbone, duration of preoperative treatment, central
> pathology review, and accrual period. We compared their distribution across direct comparisons. We quantified
> dissimilarity between comparisons using Gower's distance with hierarchical clustering. Where trials reported pCR
> by hormone receptor status, we did network meta-analyses stratified by hormone receptor status.

**6. UME model plus DIC and dev-dev plot; flag non-assessable contrasts (I).** Add `type="ume"` in gemtc, the
net heat plot, and an auto-generated list of spur/non-splittable contrasts.
> We assessed global inconsistency by comparing the consistency model with an unrelated mean effects model, using
> posterior mean residual deviance and the deviance information criterion. We assessed local inconsistency by node
> splitting. Comparisons informed by a single trial, or only through multi-arm trials, could not be assessed for
> inconsistency. We report them as such.

**7. Absolute effects and prespecified imprecision thresholds (I).** Baseline pCR risk comes from an RE
meta-analysis of reference arms, giving RD per 1000 per draw. The MID goes in the protocol.
> We converted odds ratios into absolute differences in pCR per 1000 patients. The baseline risk came from a
> random-effects meta-analysis of the trastuzumab plus chemotherapy arms. We rated imprecision against a
> prespecified threshold of X per 1000, following GRADE guidance for network meta-analysis.

**8. Threshold analysis focused on the spur trial (I).** Use `nmathresh::nma_thresh(..., nmatype="random")`
and `thresh_forest`.
> To assess how robust the treatment decision was to bias or sampling variation, we did a threshold analysis. It
> calculated how much each trial's estimate, and in particular the single trial connecting the trastuzumab
> deruxtecan regimens, would need to change before the regimen with the highest expected pCR changed.

**9. Ranking with an explicit hierarchy question and uncertainty (I).** Report median rank (95% CrI), SUCRA and
POTH. P(best) is never reported alone.
> Our treatment hierarchy question was: "Which regimen yields the highest probability of pCR?" We summarised it
> with the median rank (95% credible interval) and SUCRA. We quantified certainty in the overall hierarchy with the
> precision of treatment hierarchy (POTH). Rankings were interpreted alongside effect estimates and certainty of
> evidence.

**10. Transparent reporting of LLM-assisted screening and extraction (C).** Log the model ID, version, date and
prompts. Record kappa between instances, and have a human verify 100% of the arm-level counts.
> Title/abstract and full-text screening and data extraction were done independently by two instances of a large
> language model (model, version, dates) using prespecified prompts (supplementary appendix X). A reviewer (initials)
> resolved disagreements. The same reviewer checked every extracted numerator and denominator against the source
> publication. We report agreement between instances (Cohen's κ) and the number of corrections. AI use followed the
> RAISE recommendations, endorsed by Cochrane, Campbell, JBI and the Collaboration for Environmental Evidence, and
> the authors take responsibility for all judgements.

Lower-priority items, not in the top 10:

- Network meta-regression on %HR+ and year.
- ESS/MCSE reporting.
- DIC/leverage plots.
- multinma port.
- Bivariate pCR–EFS NMA.
- Descriptive-only funnel plot with an explicit "<10 trials" caveat.

## 4. References (PMID; DOI)

- Higgins JPT et al, eds. Cochrane Handbook v6.5, ch 11 (Chaimani A et al). training.cochrane.org/handbook [V]
- Dias S et al. NICE DSU TSD 2, 3, 4, 18, 20. sheffield.ac.uk/nice-dsu [V list]. Journal versions:
  - Dias 2013 MDM 2: 23104435; 10.1177/0272989X12458724
  - Dias 2013 MDM 3: 23804507; 10.1177/0272989X13485157
  - Dias 2013 MDM 4: 23804508; 10.1177/0272989X12455847
- Dias S et al. Checking consistency in mixed treatment comparison meta-analysis. Stat Med 2010. 20213715;
  10.1002/sim.3767
- Higgins JPT et al. Consistency and inconsistency in NMA: multi-arm studies. Res Synth Methods 2012. 26062084;
  10.1002/jrsm.1044
- Krahn U et al. Graphical tool for locating inconsistency (net heat). BMC Med Res Methodol 2013. 23496991;
  10.1186/1471-2288-13-35
- Turner RM et al. Predicting the extent of heterogeneity in meta-analysis. Int J Epidemiol 2012. 22461129;
  10.1093/ije/dys041
- Turner RM et al. Predictive distributions for between-study heterogeneity. Stat Med 2015. 25475839;
  10.1002/sim.6381
- Röver C et al. Weakly informative priors for heterogeneity. Res Synth Methods 2021. 33486828; 10.1002/jrsm.1475
- Riley RD et al. Interpretation of random effects meta-analyses. BMJ 2011. 21310794; 10.1136/bmj.d549
- IntHout J et al. Plea for routinely presenting prediction intervals. BMJ Open 2016. 27406637;
  10.1136/bmjopen-2015-010247
- Nikolakopoulou A et al. CINeMA. PLoS Med 2020. 32243458; 10.1371/journal.pmed.1003082
- Chiocchia V et al. ROB-MEN. BMC Med 2021. 34809639; 10.1186/s12916-021-02166-3
- Puhan MA et al. GRADE approach for NMA. BMJ 2014. 25252733; 10.1136/bmj.g5630
- Brignardello-Petersen R et al. Advances in GRADE for NMA. J Clin Epidemiol 2018. 29051107;
  10.1016/j.jclinepi.2017.10.005
- Brignardello-Petersen R et al. Spurious imprecision in sparse networks. J Clin Epidemiol 2019. 30253217;
  10.1016/j.jclinepi.2018.08.022
- Brignardello-Petersen R et al. Addressing incoherence. J Clin Epidemiol 2019. 30529648;
  10.1016/j.jclinepi.2018.11.025
- Brignardello-Petersen R et al. Minimally contextualised framework. BMJ 2020. 33177059; 10.1136/bmj.m3900
- Brignardello-Petersen R et al. Partially contextualised framework. BMJ 2020. 33172877; 10.1136/bmj.m3907
- Brignardello-Petersen R et al. GRADE guidelines 33: imprecision in NMA. J Clin Epidemiol 2021. 34293434;
  10.1016/j.jclinepi.2021.07.011
- Brignardello-Petersen R et al. GRADE concept 5: intransitivity. J Clin Epidemiol 2023. 37348573;
  10.1016/j.jclinepi.2023.06.010
- Hao Q et al. GRADE concept 6: external indirect evidence in NMA. J Clin Epidemiol 2023. 37739191;
  10.1016/j.jclinepi.2023.09.006
- Brignardello-Petersen R et al. Decision thresholds for ranking. J Clin Epidemiol 2018. 29454030;
  10.1016/j.jclinepi.2018.02.008
- Sousa-Pinto B et al. AI-enabled GRADE (GRADErater). J Clin Epidemiol 2026. 42413633;
  10.1016/j.jclinepi.2026.112411
- Salanti G et al. Introducing the treatment hierarchy question. Am J Epidemiol 2022. 35146500; 10.1093/aje/kwab278
- Papakonstantinou T et al. Answering complex hierarchy questions. BMC Med Res Methodol 2022. 35176997;
  10.1186/s12874-021-01488-3
- Rücker G, Schwarzer G. P-scores. BMC Med Res Methodol 2015. 26227148; 10.1186/s12874-015-0060-8
- Mbuagbaw L et al. Interpreting and choosing the best treatments in NMA. Syst Rev 2017. 28403893;
  10.1186/s13643-017-0473-z
- Wigle A et al. Precision of treatment hierarchy (POTH). Stat Med 2025. 40542622; 10.1002/sim.70176
- Curteis T et al. Ranking incorporating MIDs. BMC Med Res Methodol 2025. 40065217; 10.1186/s12874-025-02499-0
- Salanti G et al. Evaluation of NMA: assumptions. J Clin Epidemiol 2011. 20688472; DOI
  10.1016/j.jclinepi.2010.03.016 [U]
- Jansen JP, Naci H. Is NMA as valid as standard pairwise MA? BMC Med 2013. 23826681; DOI 10.1186/1741-7015-11-159
  [U]
- Cope S et al. Feasibility assessment of NMA. BMC Med 2014. 24898705; DOI 10.1186/1741-7015-12-93 [U]
- Jansen JP et al. ISPOR ITC good practices part 1. Value Health 2011. 21669366; 10.1016/j.jval.2011.04.002
- Spineli LM et al. Low awareness of transitivity (721 NMAs). BMC Med 2024. 38475826; 10.1186/s12916-024-03322-1
- Spineli LM. Intransitivity common; statistical tests suboptimal. BMC Med Res Methodol 2024. 39681853;
  10.1186/s12874-024-02436-7
- Spineli LM et al. Transitivity via dissimilarities and clustering. Stat Med 2025. 40207662; 10.1002/sim.70068
- Spineli LM et al. tracenma database. BMC Med Res Methodol 2025. 40745268; 10.1186/s12874-025-02634-x
- Phillippo DM et al. Sensitivity of treatment recommendations to bias (threshold analysis). JRSS-A 2018.
  30449954; 10.1111/rssa.12341
- Phillippo DM et al. Threshold analysis as an alternative to GRADE. Ann Intern Med 2019. 30909295;
  10.7326/M18-3542
- Phillippo DM et al. Multilevel network meta-regression. JRSS-A 2020. 32684669; 10.1111/rssa.12579
- Phillippo DM et al. Population-adjusted indirect comparisons (TSD 18 paper). Med Decis Making 2018. 28823204;
  10.1177/0272989X17725740
- Sterne JAC et al. Funnel plot asymmetry recommendations. BMJ 2011. 21784880; 10.1136/bmj.d4002
- Chaimani A et al. Graphical tools for NMA. PLoS One 2013. 24098547; 10.1371/journal.pone.0076654
- Cortazar P et al. CTNeoBC pooled analysis. Lancet 2014. 24529560; 10.1016/S0140-6736(13)62422-8
- Conforti F et al. pCR as surrogate endpoint. BMJ 2021. 34933868; 10.1136/bmj-2021-066381
- Ciani O et al. Surrogate end points in health policy. Value Health 2017. 28292495; 10.1016/j.jval.2016.10.011
- Bujkiewicz S et al. Bivariate NMA for surrogate evaluation. Stat Med 2019. 31131475; 10.1002/sim.8187
- Hutton B et al. PRISMA-NMA. Ann Intern Med 2015. 26030634; DOI 10.7326/M14-2385 [U]
- Veroniki AA et al. PRISMA-NMA/ScR/RR update protocol. JBI Evid Synth 2025. 39829235; 10.11124/JBIES-24-00308
- Veroniki AA et al. Updating PRISMA-NMA: scoping review. J Clin Epidemiol 2025. 40976519;
  10.1016/j.jclinepi.2025.111985
- Joint position statement on AI use in evidence synthesis (Cochrane, Campbell, JBI, CEE) 2025, endorsing RAISE.
  PMC12594113 (JBI Evid Synth); Campbell Syst Rev 10.1002/cl2.70074 [V via search; not read in full]
- Cochrane Rapid Reviews Methods Group. Responsible integration of AI in rapid reviews. Cochrane Evid Synth Methods
  2025. 10.1002/cesm.70063 [V via search]
- Example NMAs [V-abs]:
  - Noetel 2024 BMJ: 38355154; 10.1136/bmj-2023-075847
  - Karlsson 2024 BMJ: 39293828; 10.1136/bmj-2024-080107
  - Shi 2024 Lancet: 38582569; 10.1016/S0140-6736(24)00351-9
  - Ma 2025 BMJ: 40897431; 10.1136/bmj-2024-082834
  - Ibrahim 2025 BMJ: 40441732; 10.1136/bmj-2024-081165
- Software [V-pkg]:
  - gemtc 1.1.2 (`mtc.hy.empirical.lor`, `mtc.model` types consistency/ume/nodesplit/regression/use)
  - netmeta 2.9.0 (`netheat`, `netsplit`, `netcontrib`, `netrank`, `funnel`; `netmetareg` only in later versions [U])
  - multinma (pkgdown reference: `nma`, `relative_effects`, priors)
  - nmathresh (vignette)
  - rnmamod 0.5.1 (CRAN manual)
