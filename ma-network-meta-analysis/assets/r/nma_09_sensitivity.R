# =============================================================================
# nma_09_sensitivity.R — Sensitivity Analyses & CINeMA (GRADE for NMA)
# =============================================================================
# Purpose: Frequentist sensitivity (netmeta), leave-one-out, CINeMA assessment
# Input: bayes_re, net_re, nma_data from previous scripts
# Output: sensitivity report, CINeMA framework summary
# =============================================================================

source("nma_04_models.R")

# =============================================================================
# SECTION A: FREQUENTIST vs BAYESIAN CONCORDANCE
# =============================================================================

cat("=== Frequentist vs Bayesian Concordance ===\n")
cat("Primary: Bayesian (gemtc) | Sensitivity: Frequentist (netmeta)\n\n")

# Compare key results
cat("Bayesian results (posterior medians):\n")
summary(bayes_re)

cat("\nFrequentist results (REML):\n")
summary(net_re)

cat("\nIf results are concordant, report in manuscript:\n")
cat("'Frequentist sensitivity analysis using netmeta (REML) yielded\n")
cat(" consistent results (Supplement Table SX), supporting robustness.'\n")

# =============================================================================
# SECTION B: LEAVE-ONE-OUT ANALYSIS
# =============================================================================

cat("\n=== Leave-One-Out Analysis ===\n")
studies <- unique(nma_data$studlab)
all_trts <- sort(unique(c(as.character(nma_data$treat1), as.character(nma_data$treat2))))

# One row for EVERY study. A study whose removal disconnects the network, or whose reduced
# network could not be fitted, used to be left out of the table (a console line for the first,
# nothing at all for the second: the error was turned into NULL), so the table read as a complete
# leave-one-out analysis. A removal that takes a treatment out of the network was reported like
# any other. Each of these is now a row that says so.
loo_one <- function(s) {
  data_loo <- nma_data[nma_data$studlab != s, ]
  row <- data.frame(Excluded = s, status = NA_character_, treatments_lost = "", tau2 = NA_real_, I2_pct = NA_real_,
                    stringsAsFactors = FALSE)
  lost <- setdiff(all_trts, unique(c(as.character(data_loo$treat1), as.character(data_loo$treat2))))
  row$treatments_lost <- paste(lost, collapse = "; ")
  nc_loo <- tryCatch(netconnection(data_loo$treat1, data_loo$treat2, data_loo$studlab),
                     error = function(e) conditionMessage(e))
  if (is.character(nc_loo)) { row$status <- paste("not fitted: connectivity check failed:", nc_loo); return(row) }
  if (nc_loo$n.subnets > 1) { row$status <- "not fitted: removal disconnects the network"; return(row) }
  # Use frequentist for speed in leave-one-out
  net_loo <- tryCatch(
    netmeta(TE, seTE, treat1, treat2, studlab, data = data_loo, sm = NMA_SM, random = TRUE, method.tau = "REML"),
    error = function(e) conditionMessage(e))
  if (is.character(net_loo)) { row$status <- paste("not fitted:", net_loo); return(row) }
  row$status <- if (length(lost)) "fitted without the lost treatment(s)" else "fitted"
  row$tau2 <- round(net_loo$tau2, 4); row$I2_pct <- round(net_loo$I2 * 100, 1)
  row
}
loo_df <- do.call(rbind, lapply(studies, loo_one))
n_fitted <- sum(grepl("^fitted", loo_df$status))
loo_note <- sprintf("Leave-one-out: %d of %d studies could be removed and the network refitted", n_fitted, nrow(loo_df))

cat("\n--- Leave-One-Out Results ---\n")
cat("Full model tau\u00b2 (frequentist):", round(net_re$tau2, 4), "\n")
cat("Full model I\u00b2:", round(net_re$I2 * 100, 1), "%\n\n")
print(loo_df, row.names = FALSE)
cat("\n", loo_note, "\n", sep = "")
not_fitted <- loo_df[!grepl("^fitted", loo_df$status), ]
if (nrow(not_fitted) > 0) {
  cat("NOT refitted (the result does not cover these studies):\n")
  cat(sprintf("  %s: %s\n", not_fitted$Excluded, sub("^not fitted: ", "", not_fitted$status)), sep = "")
}
if (any(nzchar(loo_df$treatments_lost))) {
  cat("Removing these studies takes a treatment out of the network (its estimate rests on that study alone):\n")
  cat(sprintf("  %s: %s\n", loo_df$Excluded[nzchar(loo_df$treatments_lost)], loo_df$treatments_lost[nzchar(loo_df$treatments_lost)]), sep = "")
}
write_csv(loo_df, file.path(TBL_DIR, "nma_leave_one_out.csv"))

# =============================================================================
# SECTION C: EXCLUDE HIGH RISK-OF-BIAS STUDIES
# =============================================================================

cat("\n=== High RoB Sensitivity ===\n")
# Uncomment and adapt when RoB data available:
# high_rob_studies <- c("Study1", "Study2")
# data_low_rob <- nma_data[!nma_data$studlab %in% high_rob_studies, ]
#
# # Bayesian sensitivity on low-RoB subset
# gemtc_low_rob <- data.frame(
#   study = data_low_rob$studlab,
#   treatment = data_low_rob$treat1,
#   diff = data_low_rob$TE,
#   std.err = data_low_rob$seTE
# )
# network_low_rob <- mtc.network(data.re = gemtc_low_rob)
# model_low_rob <- mtc.model(network_low_rob, type = "consistency",
#                             linearModel = "random", n.chain = MCMC_N_CHAINS)
# bayes_low_rob <- mtc.run(model_low_rob, n.adapt = MCMC_N_ADAPT,
#                           n.iter = MCMC_N_ITER, thin = MCMC_THIN)
# summary(bayes_low_rob)
cat("Adapt this section with your risk-of-bias classifications.\n")

# =============================================================================
# SECTION D: CINeMA (GRADE FOR NMA) — FRAMEWORK
# =============================================================================

cat("\n=== CINeMA Assessment Framework (GRADE for NMA) ===\n")
cat("CINeMA evaluates certainty of evidence for each comparison in NMA.\n\n")

cat("The 6 CINeMA domains:\n")
cat("1. Within-study bias (from RoB assessments)\n")
cat("2. Across-study bias (reporting bias, comparison-adjusted funnel)\n")
cat("3. Indirectness (transitivity concerns)\n")
cat("4. Imprecision (width of credible intervals)\n")
cat("5. Heterogeneity (between-study variance)\n")
cat("6. Incoherence (inconsistency between direct and indirect)\n")

cat("\nRating scale: No concerns | Some concerns | Major concerns\n")
cat("Overall: High | Moderate | Low | Very low\n\n")

cat("IMPORTANT: CINeMA is the #3 reviewer rejection reason (after\n")
cat("inconsistency handling and transitivity assessment).\n\n")

cat("Tools for CINeMA:\n")
cat("- Web app: https://cinema.ispm.unibe.ch/\n")
cat("- R package: Not yet available as standalone (use web app)\n")
cat("- Input: netmeta or gemtc results + RoB assessments\n\n")

# Generate CINeMA input template
cinema_treatments <- sort(unique(c(nma_data$treat1, nma_data$treat2)))
n_treat <- length(cinema_treatments)
n_comparisons <- n_treat * (n_treat - 1) / 2

cat("Your network has", n_treat, "treatments and", n_comparisons, "pairwise comparisons.\n")
cat("Prepare CINeMA assessment for all", n_comparisons, "comparisons.\n")

# Create CINeMA template
cinema_template <- expand.grid(
  treat1 = cinema_treatments,
  treat2 = cinema_treatments,
  stringsAsFactors = FALSE
) %>%
  filter(treat1 < treat2) %>%
  mutate(
    within_study_bias = NA_character_,
    across_study_bias = NA_character_,
    indirectness      = NA_character_,
    imprecision       = NA_character_,
    heterogeneity     = NA_character_,
    incoherence       = NA_character_,
    overall_certainty = NA_character_
  )

write_csv(cinema_template, file.path(TBL_DIR, "cinema_template.csv"))
cat("CINeMA template saved to", file.path(TBL_DIR, "cinema_template.csv"), "\n")
cat("Fill in each domain rating and overall certainty.\n")

# =============================================================================
# SECTION E: SAVE SENSITIVITY REPORT
# =============================================================================

sink("nma_sensitivity_report.txt")
cat("=== NMA Sensitivity Analysis Report ===\n\n")

cat("--- Bayesian vs Frequentist Concordance ---\n")
cat("Primary: gemtc (Bayesian, random-effects)\n")
cat("Sensitivity: netmeta (frequentist, REML)\n\n")

cat("--- Leave-One-Out ---\n")
cat(loo_note, "\n")
print(loo_df, row.names = FALSE)

cat("\n--- CINeMA Status ---\n")
cat("Template generated:", file.path(TBL_DIR, "cinema_template.csv"), "\n")
cat("Comparisons to rate:", n_comparisons, "\n")
sink()
cat("\nSensitivity report saved to nma_sensitivity_report.txt\n")
