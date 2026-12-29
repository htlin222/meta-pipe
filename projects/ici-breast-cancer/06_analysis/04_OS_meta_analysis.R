#!/usr/bin/env Rscript
# ============================================================================
# OS Meta-Analysis: ICI + Chemotherapy vs Chemotherapy Alone in TNBC
# ============================================================================
# Purpose: Pool hazard ratios for overall survival across RCTs
# Method: Generic inverse-variance random-effects meta-analysis
# Date: 2026-02-07
# Note: Only 2 trials with mature OS data (KEYNOTE-522, GeparNuevo)
# ============================================================================

library(meta)
library(metafor)
library(dplyr)
library(readr)
library(ggplot2)

# Set working directory
# Run from projects/ici-breast-cancer/06_analysis/ (paths below are relative to it)

# ============================================================================
# 1. Load and prepare data
# ============================================================================

# Read extraction data
data <- read_csv("../05_extraction/round-02_extraction.csv")

# Filter studies with OS data
os_data <- data %>%
  select(
    study_id,
    trial_name,
    first_author,
    publication_year,
    n_randomized_total,
    n_intervention,
    n_control,
    ici_agent,
    OS_HR,
    OS_HR_95CI_lower,
    OS_HR_95CI_upper,
    OS_p_value,
    OS_5yr_intervention_pct,
    OS_5yr_control_pct,
    median_followup_months
  ) %>%
  # Convert "NR" to NA and ensure numeric types
  mutate(
    OS_HR = ifelse(OS_HR == "NR", NA, OS_HR),
    OS_HR_95CI_lower = ifelse(OS_HR_95CI_lower == "NR", NA, OS_HR_95CI_lower),
    OS_HR_95CI_upper = ifelse(OS_HR_95CI_upper == "NR", NA, OS_HR_95CI_upper),
    OS_5yr_intervention_pct = ifelse(OS_5yr_intervention_pct == "NR", NA, OS_5yr_intervention_pct),
    OS_5yr_control_pct = ifelse(OS_5yr_control_pct == "NR", NA, OS_5yr_control_pct),
    OS_HR = as.numeric(OS_HR),
    OS_HR_95CI_lower = as.numeric(OS_HR_95CI_lower),
    OS_HR_95CI_upper = as.numeric(OS_HR_95CI_upper),
    OS_5yr_intervention_pct = as.numeric(OS_5yr_intervention_pct),
    OS_5yr_control_pct = as.numeric(OS_5yr_control_pct)
  ) %>%
  # Filter out studies without OS HR data
  filter(!is.na(OS_HR))

cat("\n=== OS Data Extracted ===\n")
print(os_data)

if (nrow(os_data) < 2) {
  cat("\n⚠ WARNING: Only", nrow(os_data), "trial(s) with OS data.\n")
  cat("Meta-analysis requires at least 2 studies.\n")
  cat("Reporting individual trial results only.\n")
  quit(save = "no", status = 0)
}

# Calculate log(HR) and SE from CI
# Formula: SE = (log(upper) - log(lower)) / (2 * 1.96)
os_data <- os_data %>%
  mutate(
    log_HR = log(OS_HR),
    log_CI_lower = log(OS_HR_95CI_lower),
    log_CI_upper = log(OS_HR_95CI_upper),
    SE_log_HR = (log_CI_upper - log_CI_lower) / (2 * 1.96)
  )

cat("\n=== Calculated Log HR and SE ===\n")
print(os_data %>% select(trial_name, OS_HR, log_HR, SE_log_HR))

# ============================================================================
# 2. Perform generic inverse-variance meta-analysis
# ============================================================================

meta_os <- metagen(
  TE = log_HR,
  seTE = SE_log_HR,
  studlab = trial_name,
  data = os_data,
  sm = "HR",
  random = TRUE,
  common = FALSE,
  method.random.ci = "HK",  # Hartung-Knapp adjustment
  title = "OS: ICI+Chemo vs Chemo Alone in TNBC"
)

cat("\n=== Meta-Analysis Results ===\n")
print(summary(meta_os))

# ============================================================================
# 3. Forest plot
# ============================================================================

png("figures/forest_plot_OS.png", width = 3000, height = 2000, res = 300)

forest(
  meta_os,
  sortvar = TE,
  prediction = TRUE,
  print.tau2 = TRUE,
  print.I2 = TRUE,
  leftcols = "studlab",
  leftlabs = "Trial",
  rightcols = c("effect", "ci"),
  rightlabs = c("HR", "95% CI"),
  xlab = "Hazard Ratio (OS)",
  smlab = "Overall Survival Benefit",
  col.square = "navy",
  col.diamond = "maroon",
  col.predict = "red",
  fontsize = 12,
  spacing = 1.5,
  digits = 2,
  ref = 1
)

dev.off()
cat("\n✓ Forest plot saved: figures/forest_plot_OS.png\n")

# ============================================================================
# 4. Heterogeneity assessment
# ============================================================================

cat("\n=== Heterogeneity Assessment ===\n")
cat(sprintf("I² = %.1f%%\n", meta_os$I2 * 100))
cat(sprintf("τ² = %.4f\n", meta_os$tau2))
cat(sprintf("Cochran's Q = %.2f (df=%d, p=%s)\n",
            meta_os$Q, meta_os$df.Q,
            ifelse(meta_os$pval.Q < 0.001, "<0.001", sprintf("%.3f", meta_os$pval.Q))))

# ============================================================================
# 5. Sensitivity analysis (if k >= 2)
# ============================================================================

if (nrow(os_data) >= 2) {
  # Leave-one-out analysis
  loo <- metainf(meta_os, pooled = "random")

  png("figures/os_leave_one_out.png", width = 3000, height = 2000, res = 300)
  forest(loo,
         leftcols = c("studlab"),
         leftlabs = c("Omitted Trial"),
         xlab = "Hazard Ratio (Leave-One-Out)",
         col.square = "steelblue",
         col.diamond = "darkred",
         ref = 1)
  dev.off()
  cat("\n✓ Leave-one-out plot saved: figures/os_leave_one_out.png\n")

  # Influence diagnostics using metafor
  rma_model <- rma(yi = log_HR, sei = SE_log_HR, data = os_data, method = "REML")
  inf <- influence(rma_model)

  cat("\n=== Influential Studies (DFBETAS) ===\n")
  print(inf$inf)
}

# ============================================================================
# 6. Publication bias assessment
# ============================================================================

# Note: Publication bias tests NOT recommended for k < 10
cat("\n=== Publication Bias Assessment ===\n")
cat("⚠ WARNING: Only", nrow(os_data), "trials included.\n")
cat("Publication bias tests require ≥10 studies for reliable interpretation.\n")
cat("Funnel plot and Egger's test NOT performed due to small k.\n")

# ============================================================================
# 7. Export results table
# ============================================================================

results_table <- data.frame(
  Trial = os_data$trial_name,
  First_Author = paste0(os_data$first_author, " ", os_data$publication_year),
  ICI_Agent = os_data$ici_agent,
  N_Total = os_data$n_randomized_total,
  N_ICI = os_data$n_intervention,
  N_Control = os_data$n_control,
  HR = sprintf("%.2f", os_data$OS_HR),
  CI_95 = sprintf("%.2f-%.2f", os_data$OS_HR_95CI_lower, os_data$OS_HR_95CI_upper),
  P_value = sapply(os_data$OS_p_value, function(p) {
    if (is.na(p) || p == "NR") return("NR")
    if (p == "<0.001") return("<0.001")
    p_num <- suppressWarnings(as.numeric(p))
    if (!is.na(p_num) && p_num < 0.001) return("<0.001")
    if (!is.na(p_num)) return(sprintf("%.4f", p_num))
    return(as.character(p))
  }),
  OS_5yr_ICI_pct = ifelse(is.na(os_data$OS_5yr_intervention_pct),
                          "NR",
                          sprintf("%.1f%%", as.numeric(os_data$OS_5yr_intervention_pct))),
  OS_5yr_Control_pct = ifelse(is.na(os_data$OS_5yr_control_pct),
                              "NR",
                              sprintf("%.1f%%", as.numeric(os_data$OS_5yr_control_pct))),
  Followup_months = os_data$median_followup_months
)

# Add pooled estimate
pooled_row <- data.frame(
  Trial = "Pooled (Random-Effects)",
  First_Author = "",
  ICI_Agent = "",
  N_Total = sum(os_data$n_randomized_total),
  N_ICI = sum(os_data$n_intervention),
  N_Control = sum(os_data$n_control),
  HR = sprintf("%.2f", exp(meta_os$TE.random)),
  CI_95 = sprintf("%.2f-%.2f", exp(meta_os$lower.random), exp(meta_os$upper.random)),
  P_value = ifelse(meta_os$pval.random < 0.001,
                   "<0.001",
                   sprintf("%.4f", meta_os$pval.random)),
  OS_5yr_ICI_pct = "—",
  OS_5yr_Control_pct = "—",
  Followup_months = ""
)

results_table <- rbind(results_table, pooled_row)

write_csv(results_table, "tables/OS_meta_analysis_results.csv")
cat("\n✓ Results table saved: tables/OS_meta_analysis_results.csv\n")

# ============================================================================
# 8. Clinical interpretation
# ============================================================================

pooled_HR <- exp(meta_os$TE.random)
pooled_CI_lower <- exp(meta_os$lower.random)
pooled_CI_upper <- exp(meta_os$upper.random)
pooled_p <- meta_os$pval.random

cat("\n╔════════════════════════════════════════════════════════════════╗\n")
cat("║            OS META-ANALYSIS SUMMARY                            ║\n")
cat("╚════════════════════════════════════════════════════════════════╝\n\n")

cat(sprintf("Pooled HR: %.2f (95%% CI: %.2f-%.2f, p=%s)\n",
            pooled_HR, pooled_CI_lower, pooled_CI_upper,
            ifelse(pooled_p < 0.001, "<0.001", sprintf("%.4f", pooled_p))))

cat(sprintf("Heterogeneity: I² = %.1f%%, τ² = %.4f\n",
            meta_os$I2 * 100, meta_os$tau2))

cat("\n╔════════════════════════════════════════════════════════════════╗\n")
cat("║            CLINICAL INTERPRETATION                             ║\n")
cat("╚════════════════════════════════════════════════════════════════╝\n\n")

if (pooled_p < 0.05 && pooled_CI_upper < 1) {
  cat("✓ Statistically significant OS benefit with ICI + chemotherapy\n")
} else if (pooled_CI_lower < 1 && pooled_CI_upper > 1) {
  cat("○ Trend toward OS benefit but not statistically significant\n")
  cat("  (May be due to limited follow-up, small sample size, or immature data)\n")
} else {
  cat("⚠ No clear OS benefit detected\n")
  cat("  (Requires cautious interpretation given pCR and EFS benefits)\n")
}

cat("\n=== By Individual Trial ===\n")
for (i in 1:nrow(os_data)) {
  cat(sprintf("\n%s:\n", os_data$trial_name[i]))
  cat(sprintf("  HR %.2f (95%% CI %.2f-%.2f)\n",
              os_data$OS_HR[i],
              os_data$OS_HR_95CI_lower[i],
              os_data$OS_HR_95CI_upper[i]))
  if (!is.na(os_data$OS_5yr_intervention_pct[i])) {
    cat(sprintf("  5-year OS: %.1f%% (ICI) vs %.1f%% (Control)\n",
                os_data$OS_5yr_intervention_pct[i],
                os_data$OS_5yr_control_pct[i]))
  }
  cat(sprintf("  Follow-up: %s months\n", os_data$median_followup_months[i]))
  if (!is.na(os_data$OS_p_value[i]) && os_data$OS_p_value[i] != "NR") {
    cat(sprintf("  P-value: %s\n", os_data$OS_p_value[i]))
  }
}

cat("\n════════════════════════════════════════════════════════════════\n")
cat("Analysis complete. Files generated:\n")
cat("  - figures/forest_plot_OS.png\n")
if (nrow(os_data) >= 2) {
  cat("  - figures/os_leave_one_out.png\n")
}
cat("  - tables/OS_meta_analysis_results.csv\n")
cat("════════════════════════════════════════════════════════════════\n")
