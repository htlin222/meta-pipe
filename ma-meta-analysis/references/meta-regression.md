# Meta-regression

**When**: every pairwise meta-analysis and NMA. Plan it in the protocol; Stage 06 fits it or records why it could not.

## 1. Plan (Stage 01)

```yaml
analysis_plan:
  meta_regression:
    applicable: true
    covariates:
      - {name: hr_positive_pct, type: continuous, per: 10, rationale: "HR status modifies pCR"}
      - {name: china_only, type: categorical, rationale: "regional practice"}
```

- `name` is the column name in `05_extraction/study_covariates.csv` (one row per study, column `study`) or in the
  analysis input. Extract it at Stage 05.
- Choose few covariates, each with a reason. Every extra one adds a chance of a false finding.
- "Few trials" is not a reason for `applicable: false`: the number is unknown before screening.

## 2. Run (Stage 06, from `06_analysis/`)

| Analysis | Command | Model |
|---|---|---|
| Pairwise | `Rscript 12_meta_regression.R [infile] [tag] [covariate_csv]` | `metafor::rma`, REML + Hartung-Knapp (never narrower than the conventional interval, `MA_HK_ADHOC`), permutation P, Holm across the covariates analysed |
| Network | `Rscript nma_12_meta_regression.R [infile] [tag] [covariate_csv]` | gemtc, one shared interaction versus the reference |

Options are listed in each script's header. Without a protocol: `MR_COVARIATES="hr_positive_pct:continuous:10"`.

| `status` in `tables/meta_regression_<tag>.csv` | Meaning | Stage 06 gate |
|---|---|---|
| `fitted` | slope estimated | pass |
| `too_few_studies`, `no_variation`, `disconnected` | the data cannot support it; report that | pass |
| `missing_column` | the covariate was never extracted | **fail** |
| `failed` | wrong type, more than two levels (NMA), no convergence, no value in any trial | **fail** |

A covariate file in which no `study` label matches the outcome file stops both scripts: nothing is written.
Trials without a value are counted in `k_missing` and in the reason of a `too_few_studies` or `no_variation` row.

## 3. Read

- The coefficient is a ratio of RRs/ORs/HRs (or a difference in MD/SMD) per `per` units.
- **Ecological bias**: trial averages cannot show that the effect differs between patients. Within-trial subgroup
  data are stronger evidence.
- An interval that includes no change is not evidence that the covariate has no influence, least of all with few trials.
- In the network model, only trials with a reference arm inform the slope (`k_informative`), and effects between two
  non-reference treatments do not change with the covariate. Check that this assumption makes clinical sense.
- Do not enter the control-group event rate as an ordinary covariate: it is part of the effect estimate, so the
  slope is biased by regression to the mean. It needs a baseline-risk model.

## References

- Cochrane Handbook, section 10.11 (at least 10 studies per covariate).
- Dias S, et al. NICE DSU Technical Support Document 3: heterogeneity, subgroups, meta-regression, bias adjustment.
- Higgins JPT, Thompson SG. Controlling the risk of spurious findings from meta-regression. Stat Med 2004;23:1663-82.
