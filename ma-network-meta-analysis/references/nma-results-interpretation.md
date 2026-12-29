# Reading the outputs (結果判讀)

Use this when writing the results text or answering "what does this show?".
Report what the numbers support and nothing more: an NMA is observational across
comparisons, so state uncertainty and quality alongside every claim.

## Fig 1: Network graph (網絡圖)
- Nodes = treatments, sized by participants (arm data) or by number of studies (contrast data).
- Edge width and number = studies directly comparing the pair. Shaded polygons = multi-arm trials.
- Check: Is it star-shaped (everything only vs placebo)? Then nearly all head-to-head estimates are
  indirect, and incoherence cannot be tested. Are there treatments hanging on one study? Their
  estimates and ranks are fragile. Missing edges between commonly used treatments are evidence gaps
  worth naming in the discussion.

## Fig 2: League table (聯盟表)
- Cell = **row treatment vs column treatment**. Lower-left triangle = NMA; upper-right = direct only.
- Ratio measures: < 1 means the row has lower odds/risk/hazard. Whether that is good depends on
  `small_values`. The colour already accounts for direction: blue favours the row, orange the column.
- Bold = 95% CI excludes the null. Comparing NMA (lower) with direct (mirror cell in upper)
  is a quick eyeball check for incoherence: big disagreements should match netsplit flags.
- Ordered by P-score, so the top-left is the best-ranked treatment.

## Fig 3: Forest plot vs reference (森林圖)
- Every treatment vs the common comparator, ordered by P-score.
- Black bar = 95% CI (where the average effect lies). Grey bar = 95% prediction interval (where the
  effect in a new setting would lie, including heterogeneity). If the CI excludes the null but the PI
  does not, the benefit is not consistent across settings: say so.
- "Direct studies" = number of trials directly comparing with the reference; 0 means the estimate is
  purely indirect.

## Fig 4: Beading plot (串珠圖)
- Three strings of beads: P-score (frequentist analogue of SUCRA), SUCRA (from resampling) and
  P(best). 0 = worst, 1 = best.
- Agreement across the three strings = robust ranking. P(best) is unstable and favours imprecise
  treatments (wide CIs give a chance of being best): never rank on P(best) alone.
- Beads clustered together = treatments that cannot be distinguished. Say "ranked similarly", not
  "A is better than B", unless the league table shows a CI excluding the null.
- With more than 7 treatments the beads carry numbers (P-score order); the key names them.

## Supplementary
- **figS1 netsplit**: direct vs indirect vs network estimate for each comparison with both sources.
  p < 0.10 marks local incoherence; look for effect modifiers (population, dose, year, risk of bias).
- **figS2 rankogram**: full rank-probability distribution; a flat row = very uncertain rank.
- **figS3 funnel** (>= 10 studies): comparison-adjusted; asymmetry with Egger p < 0.10 suggests
  small-study effects when comparisons are ordered from newer/active to older/control.

## Quality checklist (`report.md`, `summary.json -> flags`)

| Check | Rule used | What to do if flagged |
|---|---|---|
| heterogeneity | I^2 >= 50% some, >= 75% major | Report tau^2 and PIs; explore with network meta-regression or subgroups |
| inconsistency_global | design-by-treatment Q (random), p < 0.10 some, < 0.05 major | Do not pool blindly; check transitivity, run netsplit, consider removing designs |
| inconsistency_local | any netsplit p < 0.10 | Name the loop; check effect modifiers |
| small_study | Egger on comparison-adjusted funnel, p < 0.10; "not assessable" with fewer than 10 studies or when the test could not be run | Sensitivity analysis excluding small trials; when not assessable, say that small-study effects could not be examined |
| sparse | any treatment in only one study, or density < 0.25 | Down-weight conclusions on those nodes |
| ranking | top treatment changes in > 10% of leave-one-study-out runs; "not assessable" when no such run was possible (every study is the only link to a treatment, `loo = FALSE`, or fewer than 4 studies) | Report ranking as fragile; name influential studies; when not assessable, say that the ranking rests on single studies and was not stress-tested |

Transitivity cannot be tested statistically. Before trusting any NMA, compare the distribution of
effect modifiers (age, severity, baseline risk, dose, follow-up, year) across comparisons; say in the
paper that this was done.

## CINeMA-style table (`tables/cinema_preassessment.csv`)
Automated pre-assessment of each pairwise NMA estimate in up to four of the six CINeMA domains:
- **Imprecision**: CI vs null and, if `mid` is given, vs ±MID (crossing both MID limits = major).
- **Heterogeneity**: does the prediction interval change the conclusion the CI gives? "not assessed"
  under the common-effect model or when there is no prediction interval.
- **Incoherence**: netsplit p-value for that comparison ("not assessable" without both sources).
- **Within-study bias**: only when a `rob` column exists; RoB of each direct comparison weighted by
  its contribution (netcontrib) to the network estimate. Otherwise "not assessed".
- **Reporting bias** and **indirectness** are always "not assessed": the reviewer must judge them.

`domains_assessed` counts the domains that were judged ("3 of 6"). `confidence` is **"not rated"**
whenever a domain was not assessed, which for the automated table is always: a domain that was not
assessed is not a domain without concerns, so the table gives no High / Moderate / Low. CINeMA's
output is the table of concerns; summarising it (start at High, one level down per "some concerns",
two per "major concerns", related domains judged jointly) is the reviewer's step, once every domain
has a judgement [@nikolakopoulou2020]. Use the table to seed the CINeMA assessment
(`08_reviews/`), and label it as a pre-assessment in the supplement.

## Wording templates
- Significant: "Group counselling increased abstinence compared with no contact (OR 2.38, 95% CI 1.15–4.94)."
- Not significant: "There was no clear difference between X and Y (OR 0.93, 0.42–2.06)."
  Do not write "X was equivalent to Y."
- Ranking: "X had the highest P-score (0.85), but its 95% CI overlapped with Y's, and it remained
  top-ranked in 96% of leave-one-study-out analyses."
