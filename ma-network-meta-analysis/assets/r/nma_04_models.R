# =============================================================================
# nma_04_models.R — Fit Bayesian NMA Models (Primary Analysis)
# =============================================================================
# Purpose: Fit Bayesian NMA with gemtc (primary); frequentist netmeta (supplement)
# Input: nma_data from nma_02_data_prep.R
# Output: bayes_re (Bayesian random-effects, primary), net_re (frequentist, supplement)
# Priors: Turner/Rhodes empirical priors or vague priors
# =============================================================================

source("nma_02_data_prep.R")

# =============================================================================
# SECTION A: BAYESIAN NMA (PRIMARY ANALYSIS)
# =============================================================================

# --- 1. Prepare gemtc network ---
cat("=== Bayesian NMA (Primary Analysis) ===\n")

# The reference treatment must be a treatment name: netmeta stops on NULL.
if (is.null(NMA_REF_TREAT)) {
  NMA_REF_TREAT <- sort(unique(c(nma_data$treat1, nma_data$treat2)))[1]
  message("NMA_REF_TREAT not set in nma_01_setup.R: using '", NMA_REF_TREAT, "'.")
}

# Contrast rows (netmeta format) -> gemtc relative-effect rows.
# gemtc needs one baseline row per study (diff = NA). In a multi-arm study the baseline
# row also carries the standard error of the baseline arm, which is the square root of
# the covariance between that study's contrasts: (v_ab + v_ac - v_bc) / 2
# (Franchini 2012; van Valkenhoef 2012; Dias 2013, NICE TSD2).
nma_contrasts_to_gemtc <- function(d) {
  d$treat1 <- as.character(d$treat1); d$treat2 <- as.character(d$treat2)
  out <- vector("list", 0)
  for (s in unique(d$studlab)) {
    r <- d[d$studlab == s, , drop = FALSE]
    arms <- unique(c(r$treat1, r$treat2))
    if (nrow(r) != choose(length(arms), 2)) {
      stop("Study ", s, ": ", length(arms), " arms need ", choose(length(arms), 2),
           " contrast rows, found ", nrow(r), ".")
    }
    contrast <- function(a, b) {          # effect and variance of a vs b
      i <- which(r$treat1 == a & r$treat2 == b)
      j <- which(r$treat1 == b & r$treat2 == a)
      if (length(i) == 1) return(c(r$TE[i], r$seTE[i]^2))
      if (length(j) == 1) return(c(-r$TE[j], r$seTE[j]^2))
      stop("Study ", s, ": no single contrast row for ", a, " vs ", b, ".")
    }
    base <- names(sort(-table(r$treat2)))[1]
    others <- setdiff(arms, base)
    eff <- t(vapply(others, function(a) contrast(a, base), numeric(2)))
    base_se <- NA_real_
    if (length(others) > 1) {
      v <- (eff[1, 2] + eff[2, 2] - contrast(others[1], others[2])[2]) / 2
      if (!is.finite(v) || v <= 0) {
        stop("Study ", s, ": the contrast standard errors give no positive baseline-arm variance.")
      }
      base_se <- sqrt(v)
    }
    out[[length(out) + 1]] <- data.frame(
      study = s, treatment = c(base, others), diff = c(NA, eff[, 1]),
      std.err = c(base_se, sqrt(eff[, 2])), stringsAsFactors = FALSE)
  }
  do.call(rbind, out)
}

# For contrast-based data (relative effects)
gemtc_data <- nma_contrasts_to_gemtc(nma_data)

# For arm-based data (events + totals), use instead:
# gemtc_data <- data.frame(
#   study     = arm_data$study_id,
#   treatment = arm_data$treatment,
#   responders = arm_data$events,
#   sampleSize = arm_data$total_n
# )

network <- mtc.network(data.re = gemtc_data)
cat("Network summary:\n")
summary(network)

# --- 2. Fit consistency model (random effects) ---
cat("\nFitting Bayesian consistency model (random-effects)...\n")

# Option A: Vague priors (results ≈ frequentist)
model_re <- mtc.model(
  network,
  type         = "consistency",
  linearModel  = "random",
  n.chain      = MCMC_N_CHAINS
)

# Option B: Empirical priors (Turner et al. / Rhodes et al.)
# Uncomment and adapt based on outcome type:
# Log-normal priors on tau^2 for log odds ratios [turner2015, Table IV]. Read the
# pair (mu, sigma) for your outcome and comparison type from
# bayesmeta::TurnerEtAlPrior(outcome, comparator1, comparator2); do not retype it.
# gemtc takes the precision 1 / sigma^2 and the type ("var") comes first:
# All-cause mortality, pharmacological vs placebo/control: LN(-3.95, 1.34^2)
#   hn.prior <- mtc.hy.prior("var", "dlnorm", -3.95, 1.34^(-2))
# Subjective outcomes, pharmacological vs placebo/control: LN(-2.70, 1.52^2)
#   hn.prior <- mtc.hy.prior("var", "dlnorm", -2.70, 1.52^(-2))
# Any outcome, any comparison (general distribution): LN(-2.56, 1.74^2)
#   hn.prior <- mtc.hy.prior("var", "dlnorm", -2.56, 1.74^(-2))
# model_re <- mtc.model(network, type = "consistency", linearModel = "random",
#                        n.chain = MCMC_N_CHAINS, hy.prior = hn.prior)

# Run MCMC
bayes_re <- mtc.run(
  model_re,
  n.adapt = MCMC_N_ADAPT,
  n.iter  = MCMC_N_ITER,
  thin    = MCMC_THIN
)

# --- 3. Convergence diagnostics ---
cat("\n=== Convergence Diagnostics ===\n")

# Gelman-Rubin (Rhat)
gelman <- gelman.diag(bayes_re)
cat("Gelman-Rubin diagnostics:\n")
print(gelman)

max_rhat <- max(gelman$psrf[, "Point est."])
cat("\nMax Rhat:", round(max_rhat, 3), "\n")
if (max_rhat > 1.05) {
  warning("Rhat > 1.05 detected. Consider increasing n.iter or n.adapt.")
} else {
  cat("All Rhat < 1.05: convergence adequate.\n")
}

# Effective sample size
ess <- effectiveSize(bayes_re$samples)   # coda needs the mcmc.list, not the mtc.result
cat("\nEffective sample sizes:\n")
print(ess)
cat("Min ESS:", min(ess), "\n")

# Trace plots
png(file.path(FIG_DIR, "nma_trace_plots.png"),
    width = 12, height = 10, units = "in", res = FIG_DPI)
plot(bayes_re)
dev.off()
cat("Trace plots saved to", file.path(FIG_DIR, "nma_trace_plots.png"), "\n")

# --- 4. Model summary ---
cat("\n=== Bayesian NMA Results ===\n")
summary(bayes_re)

# --- 5. Fit fixed-effect model (for comparison) ---
cat("\nFitting Bayesian fixed-effect model...\n")
model_fe <- mtc.model(
  network,
  type        = "consistency",
  linearModel = "fixed",
  n.chain     = MCMC_N_CHAINS
)

bayes_fe <- mtc.run(
  model_fe,
  n.adapt = MCMC_N_ADAPT,
  n.iter  = MCMC_N_ITER,
  thin    = MCMC_THIN
)

# --- 6. Model comparison (DIC) ---
cat("\n=== Model Comparison (DIC) ===\n")
# summary()$DIC is a vector (Dbar, pD, DIC, data points): compare the DIC element.
dic_re <- summary(bayes_re)$DIC[["DIC"]]
dic_fe <- summary(bayes_fe)$DIC[["DIC"]]
cat("Random-effects DIC:", dic_re, "\n")
cat("Fixed-effect DIC:", dic_fe, "\n")
cat("Difference (RE - FE):", dic_re - dic_fe, "\n")
# A DIC difference under about 3 to 5 does not separate two models [spiegelhalter2002; dias2013].
if (abs(dic_re - dic_fe) < 3) {
  cat("DIC difference under 3: the data do not separate the two models. Keep the\n")
  cat("pre-specified model (random effects unless the protocol says otherwise).\n")
} else if (dic_re < dic_fe) {
  cat("Random-effects model preferred (lower DIC).\n")
} else {
  cat("Fixed-effect model preferred (lower DIC).\n")
}

# =============================================================================
# SECTION B: FREQUENTIST NMA (SENSITIVITY / SUPPLEMENT)
# =============================================================================

cat("\n=== Frequentist NMA (Sensitivity Analysis for Supplement) ===\n")
net_re <- netmeta(
  TE, seTE, treat1, treat2, studlab,
  data       = nma_data,
  sm         = NMA_SM,          # set in nma_01_setup.R
  random     = TRUE,
  common     = TRUE,
  method.tau = "REML",
  reference.group = NMA_REF_TREAT
)

cat("Frequentist summary (for supplement):\n")
summary(net_re)

# --- 7. Save model summaries ---
sink("nma_model_summary.txt")
cat("========================================\n")
cat("PRIMARY ANALYSIS: Bayesian NMA (gemtc)\n")
cat("========================================\n\n")
summary(bayes_re)
cat("\n\nConvergence diagnostics:\n")
print(gelman.diag(bayes_re))
cat("\n\n========================================\n")
cat("SENSITIVITY: Frequentist NMA (netmeta)\n")
cat("========================================\n\n")
summary(net_re)
sink()
cat("\nModel summaries saved to nma_model_summary.txt\n")
