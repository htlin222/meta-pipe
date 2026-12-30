# Input data formats

nmakit auto-detects the format from column names (case-insensitive; spaces, dots and
dashes become `_`). CSV (UTF-8, BOM ok), TSV, XLSX, RDS, or an R data.frame.

## 1. Long arm-level (one row per arm), recommended

| study | treatment | event | n | rob (optional) |
|---|---|---|---|---|
| Smith 2019 | Placebo | 12 | 100 | low |
| Smith 2019 | Drug A | 25 | 98 | low |

Continuous outcome: `study, treatment, mean, sd, n`. Rate outcome: `study, treatment, event, time`.

## 2. Wide arm-level (one row per study)

`study, treat1, event1, n1, treat2, event2, n2, treat3, event3, n3, ...` (or `mean1, sd1, n1, ...`).
Blank cells for absent arms.

## 3. Contrast-level (one row per comparison)

`study, treat1, treat2, TE, seTE`. TE must be on the analysis scale: **log** HR/OR/RR,
raw MD/SMD. Always pass `sm` (e.g. `sm = "HR"`). Multi-arm trials: give every pairwise
contrast of the trial (k(k-1)/2 rows) with the same study label.

## Recognised column aliases

| canonical | aliases |
|---|---|
| study | studlab, studyid, study_id, author, trial, id |
| treatment | treat, arm, intervention, trt, drug |
| event | events, r, responders, cases |
| n | total, sample_size, n_total, size |
| mean / sd | m, y / s, std, stdev |
| TE / seTE | yi, effect, estimate, logHR, logOR, lnHR / se, sei, stderr |
| rob | risk_of_bias, bias  (values: low / some concerns / high, with or without "risk" or "risk of bias", or 1 / 2 / 3; empty = not assessed. Any other label stops the run) |

## Automatic validation and repair

- `:` in treatment names is replaced with `-` (netmeta uses `:` internally); whitespace trimmed.
- Rows with missing required values are dropped and reported in `summary.json -> issues`.
- Hard errors (fix the data): event > n, SD <= 0, same treatment twice in one study.
- Single-arm studies are dropped with a note.
- Names differing only by letter case are flagged (likely the same treatment).
- Disconnected networks stop with the list of subnetworks; `allow_subnet = TRUE`
  analyses the largest one and says so.
- Zero-event arms: continuity correction 0.5 is applied by `meta::pairwise`; double-zero
  studies are excluded from that comparison automatically.

## Effect measure (`sm`) defaults

Binary -> OR, continuous -> MD, rate -> IRR. Choose RR when baseline risk is high
or for clinical communication; SMD when trials use different scales; HR for
time-to-event contrast data.

## `small_values`: always set it

- `"desirable"`: lower values are better (mortality, adverse events, pain score).
- `"undesirable"`: higher values are better (response, remission, abstinence).

It drives the ranking, the colour direction in the league table and the "Favours" labels.
If missing, nmakit warns and assumes "desirable".
