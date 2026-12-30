# Methods best practices (2024–2026 methodology literature)

What current methodology journals (Res Synth Methods, J Clin Epidemiol, BMJ, Ann Intern Med, Stat Med) treat
as best practice, and where each item lives in this pipeline. Items 1–10 are defaults; "Advanced" items are
used when the question needs them. Each row names the script or template that does the work.

## Defaults

| # | Practice | Why | Pipeline |
|---|---|---|---|
| 1 | **Pre-specify the estimand and the MID** | The model should follow the question (target population, summary measure, intercurrent events), not the other way round. The MID drives Bayesian P(beyond MID) and Core GRADE imprecision | `estimand:` block in `01_protocol/pico.yaml` (template: `ma-topic-intake/references/pico-template.yaml`). Phillippo 2025, doi:10.1017/rsm.2025.2; Remiro-Azócar 2026, doi:10.1017/rsm.2026.10107 |
| 2 | **REML + Hartung-Knapp, prediction interval, Q-profile CI for τ** | DerSimonian-Laird with Wald CIs is too narrow with few studies | Primary model in `ma-meta-analysis` scripts and `10_robustness.R` (Cochrane Handbook v6.5, ch. 10). The interval is never narrower than the conventional one (`MA_HK_ADHOC`, default `ci`; sources in `ma-meta-analysis/references/methods-audit.md`) |
| 3 | **Posterior probabilities against the MID** | "93% probability of benefit, 54% beyond the MID" is more informative than p = 0.07 | `10_robustness.R` (bayesmeta, half-normal τ priors 0.5 and 1.0 as prior sensitivity) |
| 4 | **Publication-bias set, never a single "corrected" estimate** | Each method assumes a different selection process | `10_robustness.R`: PET-PEESE, 3-parameter selection model, limit meta-analysis, trim-and-fill for comparison; **ROB-ME** (BMJ 2023, doi:10.1136/bmj-2023-076754) or ROB-MEN for NMA (template below) |
| 5 | **Zero-event-robust models** | A 0.5 continuity correction biases rare-event pooling; how to treat studies with no events in either arm has no consensus | Binary outcomes with events < 5 in any arm or a zero cell: `03_models.R` writes `tables/rare_events_sensitivity.csv` with Mantel-Haenszel without correction and a binomial GLMM (`metafor::rma.glmm(model = "UM.FS")`) next to the template's model; rely on the analyses without a correction where they disagree. A study with no events in either arm is in none of them (the GLMM drops it from the fit): it is listed in `tables/excluded_double_zero.csv` and must be named; a model that uses such studies (risk difference, beta-binomial) is a sensitivity analysis to add per project. Sources and what each supports: `ma-meta-analysis/references/methods-audit.md` (Sweeting 2004, Bradburn 2007, Cheng 2016, Xu 2021) |
| 6 | **Check exchangeability before choosing the NMA model** | Contrast-based, arm-based and causal estimators answer different questions | `nma_17_exchangeability.R` + `ma-network-meta-analysis/references/nma-exchangeability.md` (Tu & Hodges 2026) |
| 7 | **Core GRADE and minimally contextualised NMA conclusions** | SUCRA headlines overstate small differences; classify each treatment vs the reference by size and certainty | Core GRADE (BMJ 2025, doi:10.1136/bmj-2024-081903); GRADE NMA minimally contextualised framework (Brignardello-Petersen, BMJ 2020;371:m3900, doi:10.1136/bmj.m3900); CINeMA for NMA certainty. Rank only as secondary output |
| 8 | **Threshold analysis for NMA recommendations** | Shows how much the evidence would have to change to alter the decision | `nmathresh` (Phillippo 2018, Ann Intern Med / J R Stat Soc A); snippet below |
| 9 | **TSA only as a supplement** | Cochrane Handbook ch. 22 advises against sequential methods for main conclusions | `10_robustness.R` via `tsaskill`, RTSA cross-check |
| 11 | **Methods contract and content gates** | Even strong BMJ NMAs miss a time-point rule, direct/indirect shares, MID-based reading or a harms caveat; fixing these in the protocol and checking them mechanically keeps every project above that floor | `analysis_plan:` in `pico.yaml`; `methods_gate.py` (Stages 01, 05–08, 10); `select_timepoints.py`; `evidence_profile.py`. Case: Meng 2026, BMJ;395:e101057 (adhesive capsulitis NMA, time windows + direct-evidence caveats) |
| 10 | **RAISE-compliant AI disclosure** | Journals and Cochrane/JBI/Campbell now require it | `tooling/python/ai_disclosure.py` reads `00_overview/ai_use_log.jsonl` (written by every LLM step) and the dual-review files. RAISE, JBI Evid Synth 2025, doi:10.11124/JBIES-25-00480 |

## Advanced, when the question needs it

| Situation | Practice | Pipeline / package |
|---|---|---|
| Dose or exposure gradient | One-stage spline dose-response (Crippa 2019), GRADE Guidance 38 for the gradient | `11_dose_response.R`; `MBNMAdose` for dose-response **NMA** |
| Test accuracy | Bivariate GLMM, SROC with prediction region, QUADAS-3/QUADAS-C, GRADE DTA per 1,000 | `ma-diagnostic-accuracy` (`dta_01`, `dta_02` DTA-NMA) |
| Several correlated outcomes or effect sizes per study | Multilevel / multivariate model with robust variance estimation | `metafor::rma.mv` + `clubSandwich::coef_test(vcov = "CR2")` (Pustejovsky & Tipton 2022) |
| Observational exposures | ROBINS-E (2024) for exposures; ROBINS-I V2 for interventions | `rob_tool` in `pico.yaml`; ROBINS-I V2 is web-only (riskofbias.info) |
| Cross-trial population differences, IPD for one trial only | Population adjustment: ML-NMR (preferred), MAIC or STC (anchored only) | Decision tree below; `multinma` for ML-NMR, `maicplus` for MAIC. NICE TSD 18 |
| Unmeasured confounding in observational pooling | E-value per pooled estimate; DAG of assumed confounders in the protocol | `EValue::evalues.RR()`; report next to each observational estimate |
| Causal target-population estimate | Causal meta-analysis estimators as sensitivity only | `CaMeA` (CRAN) when exchangeability of absolute risks is plausible; see `nma-exchangeability.md` |
| Component NMA (multicomponent interventions) | Additive CNMA, then interaction CNMA | `netmeta::netcomb` |
| Prior information | Informative priors with explicit elicitation, reported per PRIOR | Turner et al. τ² priors by outcome type; report prior and sensitivity |
| Narrative synthesis without meta-analysis | SWiM reporting | `ma-manuscript-quarto` SWiM checklist |
| Prediction-model reviews | TRIPOD-SRMA, PROBAST+AI | Out of scope; flag at topic intake |

## Templates

### ROB-ME (risk of bias due to missing evidence), one row per meta-analysis

`08_reviews/rob_me.csv`:

```
outcome, comparison, n_studies_pooled, n_studies_eligible_not_pooled, reason_not_pooled,
known_unpublished_or_unreported, small_study_effects_evidence, bias_adjusted_estimates_spread,
risk_of_bias (low/some concerns/high), support
```

Fill `bias_adjusted_estimates_spread` from `06_analysis/tables/robustness_<tag>.csv`. Studies registered
(ClinicalTrials.gov, CTIS) but unpublished, and studies that measured the outcome but did not report it,
both count as missing evidence.

### Minimally contextualised NMA conclusion

For each treatment vs the reference: place the point estimate in a category against the MID (`estimand.mid`),
then state certainty:

| Category | Rule | Wording |
|---|---|---|
| Among the most effective | Better than reference by ≥ MID, and better than at least one other intervention | "probably / may be among the most effective" (moderate / low certainty) |
| Inferior to the most effective but superior to reference | ≥ MID better than reference only | "probably / may be better than [reference]" |
| Not convincingly different from reference | Within ± MID | "probably / may make little or no difference" |
| Worse than reference | ≥ MID worse | "probably / may be worse" |

Only high- and moderate-certainty evidence goes in the top category; low or very low certainty is reported
separately.

### Threshold analysis (contrast-level, frequentist NMA)

```r
library(nmathresh)
# d_hat: posterior / frequentist basic parameters vs reference; V: their covariance
# lhood: likelihood covariance of the data points (study contrasts)
thr <- nma_thresh(mean.dk = d_hat, lhood = V_lik, post = V_post,
                  nmatype = "fixed", opt.max = TRUE)   # opt.max: higher = better
thresh_forest(thr, ...)   # which study contrasts could change the recommendation, and by how much
```

Report the invariant intervals: the range over which each study's estimate could move before the optimal
treatment changes. Narrow intervals near a study's estimate flag fragile recommendations.

### Population-adjustment decision tree

1. Effect modifiers differ between trial populations (exchangeability plot, Table 1)? If not, standard NMA.
2. IPD available for at least one trial?
   - No: meta-regression on aggregate modifiers (weak with few trials); rate down for indirectness.
   - Yes, connected network: **ML-NMR** (`multinma`), which gives estimates in any target population.
   - Yes, two trials only with a common comparator: anchored MAIC or STC; report effective sample size and
     the target population. Unanchored comparisons only with an explicit case that all prognostic factors and
     effect modifiers are adjusted for.
3. State the target population (`estimand.target_population`) whatever the method.

## Key references

- Core GRADE 1: overview of the Core GRADE approach. BMJ 2025. doi:10.1136/bmj-2024-081903
- Page MJ, Sterne JAC, Boutron I, et al. ROB-ME: a tool for assessing risk of bias due to missing evidence.
  BMJ 2023;383:e076754. doi:10.1136/bmj-2023-076754
- Phillippo DM, et al. Res Synth Methods 2025. doi:10.1017/rsm.2025.2 (estimands in evidence synthesis)
- Remiro-Azócar A, et al. Res Synth Methods 2026. doi:10.1017/rsm.2026.10107 (estimands, population adjustment)
- Thomas J, Flemyng E, Noel-Storr A, et al. RAISE. JBI Evid Synth 2025. doi:10.11124/JBIES-25-00480
- Tu YK, Hodges JS. Value Health 2026. doi:10.1016/j.jval.2026.04.013 (exchangeability in NMA)
- Crippa A, et al. Stat Methods Med Res 2019. doi:10.1177/0962280218773122 (one-stage dose-response)
- Nyaga VN, et al. Stat Methods Med Res 2018. doi:10.1177/0962280216669182 (DTA-NMA)
- Yang B, et al. QUADAS-C. Ann Intern Med 2021. doi:10.7326/M21-2234
- Schünemann HJ, et al. GRADE guidelines 21, parts 1 and 2. J Clin Epidemiol 2020.
  doi:10.1016/j.jclinepi.2019.12.020; doi:10.1016/j.jclinepi.2019.12.021
