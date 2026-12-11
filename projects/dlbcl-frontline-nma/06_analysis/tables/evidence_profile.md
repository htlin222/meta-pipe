# Evidence profile vs RCHOP

Effect measure: HR; no MID given (`--mid`). A treatment is 'mostly indirect' when under 50% of its estimate comes from direct trials.

| Treatment | Effect (95% CI) | Direct trials | % direct | Restricted populations | Against MID | Flags |
|---|---|---|---|---|---|---|
| BortRCHOP | 0.81 (0.64 to 1.03) | 1 | 100 |  |  | only 1 direct trial |
| DA_EPOCH_R | 0.93 (0.68 to 1.27) | 1 | 100 |  |  | only 1 direct trial |
| GCHOP | 0.94 (0.78 to 1.13) | 1 | 100 |  |  | only 1 direct trial |
| IbrutRCHOP | 0.92 (0.71 to 1.18) | 1 | 100 | subtype_restricted: 1/1 |  | only 1 direct trial; 1 of 1 trials subtype_restricted |
| LenaRCHOP | 0.78 (0.61 to 1.00) | 2 | 100 | subtype_restricted: 1/2 |  | only 2 direct trials; 1 of 2 trials subtype_restricted |
| PolaRCHP | 0.77 (0.62 to 0.96) | 1 | 100 |  |  | only 1 direct trial |

## How to use this

- **No direct trial / mostly indirect**: the estimate depends on transitivity. Consider downgrading for indirectness or intransitivity (CINeMA), and say it in the results, e.g. "68% of this estimate came from indirect comparisons and two trials compared it directly with usual care".
- **Few direct trials**: check the direct estimate alone (netsplit) and whether it agrees with the indirect one.
- **Restricted populations**: if many of a treatment's trials enrolled one population (e.g. diabetes only), its estimate may not apply to everyone; run a sensitivity analysis without them or a meta-regression on the column.
- **Below MID**: an effect that is statistically clear but smaller than patients notice. Before calling a treatment ineffective, check when it was measured (`select_timepoints.py` timing report): a fast-acting treatment measured at the end of a window can look smaller than it is.
