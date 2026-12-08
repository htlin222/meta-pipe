# Example datasets (for demos and selftest.R)

| File | Format | Source |
|---|---|---|
| `example_binary_wide.csv` | wide arm-level, binary (smoking abstinence, 24 studies, 4 interventions, 2 three-arm) | `netmeta::smokingcessation` (Hasselblad 1998), treatment codes replaced by names |
| `example_contrast_md.csv` | contrast-level MD (HbA1c, 26 studies, 10 treatments) | `netmeta::Senn2013` |
| `example_continuous_long.csv` | long arm-level, continuous (OFF time, 7 studies, 5 treatments) | `netmeta::parkinson` (Franchini 2012) |

The `rob` column in `example_continuous_long.csv` is **randomly generated** and only exercises
the within-study-bias code path. It is not real risk-of-bias data.
