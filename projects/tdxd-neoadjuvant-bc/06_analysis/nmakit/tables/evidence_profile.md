# Evidence profile vs Anthracycline-THP

Effect measure: OR; MID 1.25. A treatment is 'mostly indirect' when under 50% of its estimate comes from direct trials.

| Treatment | Effect (95% CI) | Direct trials | % direct | Restricted populations | Against MID | Flags |
|---|---|---|---|---|---|---|
| T-DXd-THP | 1.60 (1.00 to 2.55) | 1 | 100 |  | point estimate beyond MID; CI crosses MID | only 1 direct trial |
| THP | 1.29 (0.78 to 2.13) | 0 | 0 | China-only trial: 2/7 | point estimate beyond MID; CI crosses MID and null | no direct trial vs reference |
| T-DM1 | 1.27 (0.56 to 2.91) | 0 | 0 |  | point estimate beyond MID; CI crosses MID and null | no direct trial vs reference |
| TCbHP | 1.13 (0.75 to 1.69) | 2 | 100 | China-only trial: 3/8 | point estimate below MID; CI includes null | only 2 direct trials; 3 of 8 trials China-only trial; below MID |
| SHR-A1811 | 1.07 (0.47 to 2.40) | 0 | 0 | China-only trial: 1/1 | point estimate below MID; CI includes null | no direct trial vs reference; 1 of 1 trials China-only trial; below MID |
| T-DM1+P | 0.83 (0.46 to 1.49) | 0 | 0 |  | point estimate below MID; CI includes null | no direct trial vs reference; below MID |
| T-DXd | 0.59 (0.37 to 0.94) | 1 | 100 |  | point estimate beyond MID; CI crosses MID | only 1 direct trial |
| TH | 0.55 (0.28 to 1.07) | 0 | 0 |  | point estimate beyond MID; CI crosses MID and null | no direct trial vs reference |
| TP | 0.43 (0.18 to 0.98) | 0 | 0 |  | point estimate beyond MID; CI crosses MID | no direct trial vs reference |
| HP | 0.24 (0.14 to 0.44) | 0 | 0 |  | whole CI beyond MID | no direct trial vs reference |

## How to use this

- **No direct trial / mostly indirect**: the estimate depends on transitivity. Consider downgrading for indirectness or intransitivity (CINeMA), and say it in the results, e.g. "68% of this estimate came from indirect comparisons and two trials compared it directly with usual care".
- **Few direct trials**: check the direct estimate alone (netsplit) and whether it agrees with the indirect one.
- **Restricted populations**: if many of a treatment's trials enrolled one population (e.g. diabetes only), its estimate may not apply to everyone; run a sensitivity analysis without them or a meta-regression on the column.
- **Below MID**: an effect that is statistically clear but smaller than patients notice. Before calling a treatment ineffective, check when it was measured (`select_timepoints.py` timing report): a fast-acting treatment measured at the end of a window can look smaller than it is.
