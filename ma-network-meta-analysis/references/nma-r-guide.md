# Network Meta-Analysis in R: Step-by-Step Guide

**Time**: 30-45 minutes
**Primary**: gemtc (Bayesian) | **Sensitivity**: netmeta (frequentist)
**Stage**: 06 (Analysis)

---

## Quick Start

```r
# PRIMARY: Bayesian NMA
library(gemtc)
network <- mtc.network(data.re = nma_data)
model <- mtc.model(network, type = "consistency", linearModel = "random")
results <- mtc.run(model, n.adapt = 5000, n.iter = 50000, thin = 10)
summary(results)
rank.probability(results)  # Rankings
sucra(rank.probability(results))  # SUCRA

# SENSITIVITY: Frequentist NMA (supplement)
library(netmeta)
net <- netmeta(TE, seTE, treat1, treat2, studlab, data = nma_data,
               sm = "RR", random = TRUE, method.tau = "REML")
```

---

## Prerequisites

1. **JAGS installed**: https://mcmc-jags.sourceforge.io/
2. R packages: `gemtc`, `rjags`, `coda`, `netmeta`, `meta`

---

## Step 1: Data Preparation

NMA data can be in **contrast-based** or **arm-based** format.

### Contrast-Based (Relative Effects)

For gemtc:
```r
gemtc_data <- data.frame(
  study     = c("Trial1", "Trial1", "Trial2"),
  treatment = c("DrugA", "Placebo", "DrugB"),
  diff      = c(0.23, NA, 0.35),     # log-scale for RR/OR
  std.err   = c(0.11, NA, 0.14)
)
network <- mtc.network(data.re = gemtc_data)
```

### Arm-Based (Events + Totals)

```r
arm_data <- data.frame(
  study      = c("Trial1", "Trial1", "Trial2", "Trial2"),
  treatment  = c("DrugA", "Placebo", "DrugB", "Placebo"),
  responders = c(45, 30, 50, 28),
  sampleSize = c(100, 100, 120, 120)
)
network <- mtc.network(data.ab = arm_data)
```

---

## Step 2: Network Connectivity

```r
# Use netmeta utility for connectivity check
library(netmeta)
nc <- netconnection(treat1, treat2, studlab, data = nma_data)
print(nc)  # Must show: n.subnets = 1
```

---

## Step 3: Network Graph

```r
# netmeta has the best visualization
net <- netmeta(TE, seTE, treat1, treat2, studlab, data = nma_data,
               sm = "RR", random = TRUE, method.tau = "REML")

netgraph(net,
         number.of.studies = TRUE,
         thickness = "number.of.studies",
         cex.points = 3)
```

---

## Step 4: Fit Bayesian NMA (Primary)

### Random-Effects with Vague Priors

```r
library(gemtc)
model_re <- mtc.model(network,
                       type = "consistency",
                       linearModel = "random",
                       n.chain = 4)

results <- mtc.run(model_re,
                    n.adapt = 5000,
                    n.iter = 50000,
                    thin = 10)
```

### With Empirical Priors (Turner/Rhodes)

```r
# Log-OR, pharmacological vs placebo/control, all-cause mortality: LN(-3.95, 1.34^2) on tau^2
# (Turner 2015, Table IV). Arguments: type first ("var"), then the distribution.
hn.prior <- mtc.hy.prior("var", "dlnorm", -3.95, 1.34^(-2))

model_re <- mtc.model(network,
                       type = "consistency",
                       linearModel = "random",
                       n.chain = 4,
                       hy.prior = hn.prior)

results <- mtc.run(model_re, n.adapt = 5000, n.iter = 50000, thin = 10)
```

### Convergence Diagnostics (Mandatory)

```r
library(coda)

# Gelman-Rubin (all Rhat must be < 1.05)
gelman.diag(results)

# Effective sample size (should be > 1000)
effectiveSize(results)

# Trace plots (visual check for mixing)
plot(results)
```

If Rhat > 1.05: increase `n.iter` or `n.adapt`.

### Model Comparison (DIC)

```r
model_fe <- mtc.model(network, type = "consistency",
                       linearModel = "fixed", n.chain = 4)
results_fe <- mtc.run(model_fe, n.adapt = 5000, n.iter = 50000, thin = 10)

# Lower DIC = better model
summary(results)$DIC      # Random-effects
summary(results_fe)$DIC   # Fixed-effect
```

---

## Step 5: Inconsistency Assessment

### Node-Splitting (Bayesian)

```r
nodesplit <- mtc.nodesplit(network, linearModel = "random", n.chain = 4)
nodesplit_results <- mtc.nodesplit.comparisons(nodesplit)
summary(nodesplit_results)
# p < 0.10 suggests local inconsistency
```

### Design Decomposition (via netmeta)

```r
dd <- decomp.design(net)
# Q_between-designs p < 0.05 → significant global inconsistency
```

### Net Heat Plot

```r
netheat(net, random = TRUE)
```

---

## Step 6: Forest Plots

```r
# Bayesian forest plot
forest(results)

# Frequentist forest plot (more customizable)
forest(net, reference.group = "Placebo", sortvar = TE)
```

---

## Step 7: SUCRA Rankings + Rankograms

```r
# Rank probabilities from Bayesian posterior
ranks <- rank.probability(results)
print(ranks)

# SUCRA
sucra_values <- sucra(ranks)
print(sucra_values)

# Rankogram (rank probability plot)
plot(ranks)  # Built-in rankogram
```

SUCRA interpretation: 0 = definitely worst, 1 = definitely best. Present with caution — SUCRA quantifies ranking probability, not clinical significance.

---

## Step 8: League Table

**Orientation matters.** Two conventions coexist and are easy to mix up:

| Source | Cell `[row, col]` means | Triangles |
| --- | --- | --- |
| `gemtc::relative.effect.table(results)` | effect of **column** relative to **row** | both = network (reciprocal) |
| `netmeta::netleague(net)` (no `y`) | lower = network (**column vs row**); upper = **direct** estimate (row vs column) | different content! |
| `net$TE.random[i, j]` | treatment **i vs j** (row vs column) | both = network (reciprocal) |

`nma_10_tables.R` normalises everything to **row vs column, network estimate** before
writing CSVs or drawing the heatmap. Do not colour-code `netleague()$random` directly:
its lower and upper triangles hold different quantities in opposite directions.

```r
# Bayesian league table (primary): posterior medians + 95% CrI
ret <- relative.effect.table(results)    # array [t1, t2, c("2.5%","50%","97.5%")]
est <- t(ret[, , "50%"])                 # transpose -> [i, j] = i vs j
lo  <- t(ret[, , "2.5%"]); hi <- t(ret[, , "97.5%"])

# Frequentist (supplement): use the matrices, not the formatted strings
est_f <- net$TE.random; lo_f <- net$lower.random; hi_f <- net$upper.random

# Raw netmeta league table for the supplement (lower = network, upper = direct)
netleague(net, random = TRUE, seq = netrank(net, small.values = "desirable"),
          digits = 2, path = "tables/leaguetable.xlsx")   # Excel via writexl

# Efficacy + safety in one table: x = efficacy model, y = safety model
netleague(net_efficacy, net_safety, random = TRUE, digits = 2)
```

### League Table Heatmap

`nma_10_tables.R` builds the heatmap from the numeric matrices above (function
`league_long()` → `league_heatmap()`). Core idea:

```r
# long_df: one row per ordered pair (row_treat, col_treat) with
#   estimate / lower / upper on the natural scale, sig = interval excludes null,
#   fill_val signed so that NEGATIVE = favours row (flip sign when higher is better)
signed   <- if (is_ratio) log(estimate) else estimate     # < 0: row has lower values
fill_val <- if (small_values == "desirable") signed else -signed

ggplot(long_df, aes(col_treat, row_treat)) +
  geom_tile(aes(fill = fill_val), color = "white") +
  geom_text(aes(label = label, fontface = ifelse(sig, "bold", "plain")), size = 3) +
  scale_fill_gradient2(low = "#2166AC", mid = "white", high = "#B2182B", midpoint = 0,
                       breaks = c(-lim, lim), labels = c("Favours row", "Favours column")) +
  scale_x_discrete(position = "top") +
  theme_minimal() +
  theme(axis.text.x = element_text(angle = 45, hjust = 0), panel.grid = element_blank())
```

Order rows/columns by SUCRA (Bayesian) or P-score (frequentist), best first, and
state in the caption: "Each cell shows the row treatment versus the column treatment."

---

## Step 9: CINeMA (GRADE for NMA)

**This is non-negotiable for publication.** CINeMA rates certainty of evidence for each comparison across 6 domains:

1. Within-study bias (RoB)
2. Across-study bias (reporting/publication bias)
3. Indirectness (transitivity concerns)
4. Imprecision (width of credible intervals)
5. Heterogeneity (between-study variance)
6. Incoherence (inconsistency)

**Tool**: https://cinema.ispm.unibe.ch/ (web app)

Export your NMA results and RoB assessments, upload to CINeMA, rate each domain, and include the CINeMA summary table in your manuscript.

---

## Step 10: Frequentist Sensitivity (Supplement)

```r
# One run, place in supplement
net <- netmeta(TE, seTE, treat1, treat2, studlab,
               data = nma_data, sm = "RR",
               random = TRUE, method.tau = "REML")

# If results agree with Bayesian (they almost always will):
# "Frequentist sensitivity analysis using netmeta yielded
#  consistent results (Supplement Table SX)."
```

---

## Step 11: Component NMA (If Combination Treatments Exist)

If your network includes combination treatments (e.g., "DrugA+DrugB"), use CNMA to decompose effects:

```r
# Frequentist CNMA (primary) — additive model
cnma_add <- discomb(TE, seTE, treat1, treat2, studlab,
                    data = nma_data, sm = "RR",
                    random = TRUE, inactive = "placebo")
forest(cnma_add)

# Interaction model
cnma_int <- discomb(TE, seTE, treat1, treat2, studlab,
                    data = nma_data, sm = "RR",
                    random = TRUE, inactive = "placebo",
                    C.matrix = "full")

# Test interaction significance
q_diff <- cnma_add$Q - cnma_int$Q
df_diff <- cnma_add$df.Q - cnma_int$df.Q
p_interaction <- pchisq(q_diff, df = df_diff, lower.tail = FALSE)
# p > 0.05 → additive model sufficient
```

**Full template**: `nma_11_cnma.R` | **Guide**: [CNMA Guide](cnma-guide.md)

---

## Step 12: NMA Meta-Regression

Run it for every covariate in `analysis_plan.meta_regression` of the protocol:

```bash
NMA_REF_TREAT=Placebo Rscript nma_12_meta_regression.R ../05_extraction/nma_input.csv main ../05_extraction/study_covariates.csv
```

Copy `nma_parallel_chains.R` next to it. The model is a gemtc regression with one shared interaction versus the
reference, so only trials with a reference arm inform the slope (column `k_informative`). Planning and
interpretation: [meta-regression guide](../../ma-meta-analysis/references/meta-regression.md).

Do not call `netmetareg(net, formula = ...)`: netmeta has no formula interface, and that call only warns and returns
the unadjusted network, which looks like a covariate with no effect.

---

## Step 13: Statistical Transitivity Testing

Supplement clinical transitivity assessment with quantitative tests:

```r
# Compare effect modifier distributions across comparisons
kruskal.test(mean_age ~ comparison, data = nma_data)

# Meta-regression as transitivity proxy: nma_13 reads tables/meta_regression_<tag>.csv from Step 12

# Direct vs full NMA comparison (Salanti 2012)
ns <- netsplit(net_re)  # Already run in nma_05
```

**Full template**: `nma_13_transitivity_tests.R`

---

## Common Pitfalls

1. **Skipping convergence diagnostics**: Always check Rhat, ESS, and trace plots
2. **Disconnected network**: Always check with `netconnection()` first
3. **Ignoring transitivity**: Document why populations are comparable across comparisons
4. **Over-interpreting SUCRA**: SUCRA quantifies ranking probability, not clinical significance
5. **Omitting CINeMA**: Top-3 reviewer rejection reason in 2026
6. **Wrong effect scale**: Use log-scale for RR/OR/HR in contrast data

---

## Turner/Rhodes Empirical Priors Reference

Log-normal priors for the between-study variance τ² of log odds ratios, Turner et al. 2015
(Stat Med 34:984, PMID 25475839), Table IV. The values below were read from
`bayesmeta::TurnerEtAlPrior()`, which carries the whole table (16 outcome categories × 3
comparison types): look your category up there instead of retyping numbers.

| Outcome category | Comparison | Prior on τ² | gemtc |
|---|---|---|---|
| Any outcome (general distribution) | any | LN(−2.56, 1.74²) | `mtc.hy.prior("var", "dlnorm", -2.56, 1.74^-2)` |
| All-cause mortality | pharmacological vs placebo/control | LN(−3.95, 1.34²) | `mtc.hy.prior("var", "dlnorm", -3.95, 1.34^-2)` |
| All-cause mortality | pharmacological vs pharmacological | LN(−4.18, 1.41²) | `mtc.hy.prior("var", "dlnorm", -4.18, 1.41^-2)` |
| Cause-specific mortality / major morbidity / composite | pharmacological vs placebo/control | LN(−3.71, 1.74²) | `mtc.hy.prior("var", "dlnorm", -3.71, 1.74^-2)` |
| Cause-specific mortality / major morbidity / composite | pharmacological vs pharmacological | LN(−3.95, 1.79²) | `mtc.hy.prior("var", "dlnorm", -3.95, 1.79^-2)` |
| Signs / symptoms reflecting continuation or end of condition | pharmacological vs pharmacological | LN(−2.29, 1.58²) | `mtc.hy.prior("var", "dlnorm", -2.29, 1.58^-2)` |
| Subjective outcomes (various) | pharmacological vs placebo/control | LN(−2.70, 1.52²) | `mtc.hy.prior("var", "dlnorm", -2.70, 1.52^-2)` |
| Adverse events | pharmacological vs placebo/control | LN(−1.87, 1.52²) | `mtc.hy.prior("var", "dlnorm", -1.87, 1.52^-2)` |

```r
p <- bayesmeta::TurnerEtAlPrior("all-cause mortality", "pharmacological", "placebo / control")
p$parameters["tau^2", ]   # mu, sigma
```

An earlier version of this table labelled LN(−3.95, 1.79²) "all-cause mortality, pharma vs
placebo" (it is cause-specific mortality, pharma vs pharma) and LN(−2.56, 1.74²)
"subjective outcomes" (it is the general distribution), and listed two rows that match no
row of the source table. Analyses that took a prior from it should check which category
they used. These priors are for log odds ratios; for standardised mean differences see
Rhodes et al. 2015 (`bayesmeta::RhodesEtAlPrior()`).

`mtc.hy.prior(type, distr, ...)` takes the precision 1/σ² for `dlnorm`.

---

## See Also

- [NMA Overview](nma-overview.md) — Decision criteria for NMA vs pairwise
- [NMA Assumptions](nma-assumptions.md) — Transitivity, consistency, homogeneity
- [NMA Reporting Checklist](nma-reporting-checklist.md) — PRISMA-NMA items
- [Package Comparison](nma-package-comparison.md) — gemtc vs netmeta vs multinma
- [Package Selection](../../ma-meta-analysis/references/r-guides/09-package-selection.md) — Full R package guide
