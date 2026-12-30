# =============================================================================
# dta_02_nma_bayes.R — Network meta-analysis of diagnostic test accuracy (Bayesian)
# =============================================================================
# Arm-based "ANOVA" model of Nyaga, Aerts & Arbyn (Stat Methods Med Res 2018;
# 27:1766-84, doi:10.1177/0962280216669182). Every study contributes the tests
# it evaluated; tests sharing a study share a correlated bivariate study
# effect, so comparative (paired) studies inform the test contrasts and
# single-test studies still contribute. Exact binomial likelihoods; fitted in
# JAGS through rjags. Results are population-averaged (marginal) sensitivity
# and specificity per test, relative sensitivity / specificity against the
# reference test, Youden index, probability each test is best, and PPV / NPV
# at chosen prevalences.
#
# Use when ≥3 index tests (or test thresholds) target the same condition in
# the same population. Comparative accuracy studies (all patients receive
# every test) are the strongest evidence; mixing in single-test studies rests
# on the same exchangeability assumption as any NMA (see
# ../../ma-network-meta-analysis/references/nma-exchangeability.md). Use
# QUADAS-C for the comparative studies.
#
# Input CSV: study, test, TP, FP, FN, TN   (one row per study x test)
# Usage (from 06_analysis/):
#   Rscript dta_02_nma_bayes.R [infile] [tag]
#   defaults: ../05_extraction/dta_nma_input.csv main
# Configuration (environment variables):
#   DTA_REF_TEST  reference test for relative accuracy (default: test in most studies)
#   DTA_PREV      comma-separated prevalences for PPV / NPV (default 0.05,0.10,0.20)
#   DTA_TARGET    target condition label (default "the target condition")
#   DTA_ITER      iterations per chain after burn-in (default 20000); DTA_SEED (default 2026)
#                 The script stops (after writing tables and report) when max Rhat >= 1.05
#                 or the smallest effective sample size is below 400.
#   DTA_TAU       "common" (default): the SD of the test-within-study effect is shared by all
#                 tests (one for sensitivity, one for specificity). "by_test": one SD per test;
#                 refused when a test has a single study, because that SD is then not
#                 identified and the Uniform(0, 5) prior decides the test's estimate.
# Outputs: tables/dta_nma_<tag>.csv, tables/dta_nma_relative_<tag>.csv,
#          tables/dta_nma_predictive_<tag>.csv, figures/dta_nma_<tag>.png,
#          dta_nma_<tag>.md, manuscript_snippets/dta_nma_<tag>_{methods,results}.md
# =============================================================================
suppressPackageStartupMessages({ library(rjags); library(coda); library(ggplot2) })
env <- function(k, d) { v <- Sys.getenv(k); if (nzchar(v)) v else d }
args   <- commandArgs(trailingOnly = TRUE)
infile <- if (length(args) >= 1) args[1] else "../05_extraction/dta_nma_input.csv"
tag    <- if (length(args) >= 2) args[2] else "main"
PREV   <- as.numeric(strsplit(env("DTA_PREV", "0.05,0.10,0.20"), ",")[[1]])
TARGET <- env("DTA_TARGET", "the target condition")
ITER   <- as.integer(env("DTA_ITER", "20000")); SEED <- as.integer(env("DTA_SEED", "2026"))
TAU    <- env("DTA_TAU", "common")
if (!TAU %in% c("common", "by_test")) stop("DTA_TAU must be 'common' or 'by_test', not '", TAU, "'")
for (dd in c("tables", "figures", "manuscript_snippets")) dir.create(dd, showWarnings = FALSE)

d <- read.csv(infile, stringsAsFactors = FALSE)
.mp <- Sys.getenv("MP_RECORD_INPUTS", "../../../tooling/r/mp_record_inputs.R")  # A06.1 staleness record
if (file.exists(.mp)) source(.mp) else mp_record_inputs <- function(...) warning(
  "mp_record_inputs.R not found (set MP_RECORD_INPUTS): inputs not recorded, stage assertion A06.1 will fail")
mp_record_inputs(infile, run = tag)
stopifnot(all(c("study", "test", "TP", "FP", "FN", "TN") %in% names(d)))
counts <- d[c("TP", "FP", "FN", "TN")]
if (!nrow(d) || anyNA(d[c("study", "test")]) ||
    any(!nzchar(trimws(d$study))) || any(!nzchar(trimws(d$test))) ||
    anyDuplicated(d[c("study", "test")])) {
  stop("Each study/test must be present once. Resolve repeated thresholds or strata before fitting.")
}
valid_counts <- vapply(counts, function(x) is.numeric(x) &&
                        all(is.finite(x) & x >= 0 & x %% 1 == 0), logical(1))
if (!all(valid_counts) || any(d$TP + d$FN <= 0 | d$FP + d$TN <= 0)) {
  stop("Diagnostic counts must be nonnegative integers and include diseased and non-diseased participants.")
}
cnt <- sort(table(d$test), decreasing = TRUE)
REF <- env("DTA_REF_TEST", names(cnt)[1])
stopifnot(REF %in% d$test, length(cnt) >= 2)
tests <- c(REF, setdiff(names(cnt), REF))
d$t <- match(d$test, tests); d$s <- as.integer(factor(d$study))
K <- length(tests); NS <- max(d$s)
paired <- sum(tapply(d$t, d$s, function(x) length(unique(x)) > 1))
# The population-averaged accuracy below integrates over the random effects, so it depends
# on the SD of the test-within-study effect. With one SD per test, a test seen in one study
# has no information on its SD: the posterior is the Uniform(0, 5) prior and the averaged
# sensitivity and specificity are pulled towards 0.5 whatever the study observed. The model
# of [nyaga2018] has "a random error associated with various tests evaluated in a given
# study"; sharing its SD across tests is this pipeline's default (a pipeline setting).
single <- names(cnt)[cnt < 2]
if (TAU == "by_test" && length(single)) {
  stop("DTA_TAU=by_test needs at least 2 studies of every test; one study only: ", paste(single, collapse = ", "),
       ". Use DTA_TAU=common (the default) or leave the test out.")
}
d$g <- if (TAU == "common") 1L else d$t
G <- max(d$g)

model <- "
model {
  for (r in 1:N) {
    TP[r] ~ dbin(se[r], ND[r])
    TN[r] ~ dbin(sp[r], NN[r])
    logit(se[r]) <- mu[t[r], 1] + nu[s[r], 1] + delta[r, 1]
    logit(sp[r]) <- mu[t[r], 2] + nu[s[r], 2] + delta[r, 2]
    delta[r, 1] ~ dnorm(0, 1 / pow(sd_d[g[r], 1], 2))
    delta[r, 2] ~ dnorm(0, 1 / pow(sd_d[g[r], 2], 2))
  }
  for (i in 1:NS) {                      # shared study effect, correlated sens/spec
    nu[i, 1] ~ dnorm(0, 1 / pow(sd_s[1], 2))
    nu[i, 2] ~ dnorm(rho * sd_s[2] / sd_s[1] * nu[i, 1], 1 / (pow(sd_s[2], 2) * (1 - pow(rho, 2))))
  }
  for (j in 1:K) { for (k in 1:2) {
    mu[j, k] ~ dnorm(0, 1 / 9)           # logit scale, sd 3
  } }
  for (j in 1:G) { for (k in 1:2) {
    sd_d[j, k] ~ dunif(0, 5)
  } }
  for (k in 1:2) { sd_s[k] ~ dunif(0, 5) }
  rho ~ dunif(-1, 1)
}"
set.seed(SEED)
jd <- list(TP = d$TP, ND = d$TP + d$FN, TN = d$TN, NN = d$TN + d$FP, t = d$t, s = d$s,
           g = d$g, N = nrow(d), NS = NS, K = K, G = G)
inits <- lapply(1:3, function(c) list(.RNG.name = "base::Mersenne-Twister", .RNG.seed = SEED + c))
jm <- jags.model(textConnection(model), data = jd, inits = inits, n.chains = 3, quiet = TRUE)
update(jm, 5000, progress.bar = "none")
smp <- coda.samples(jm, c("mu", "sd_d", "sd_s", "rho"), n.iter = ITER, thin = max(1, ITER %/% 5000),
                    progress.bar = "none")
rhat <- gelman.diag(smp, multivariate = FALSE, autoburnin = FALSE)$psrf[, 1]
neff <- effectiveSize(smp)
write.csv(data.frame(parameter = names(rhat), rhat = unname(rhat), ess = unname(neff[names(rhat)])),
          file.path("tables", paste0("bayes_diagnostics_", tag, ".csv")), row.names = FALSE)
writeLines(c(capture.output(sessionInfo()), paste("JAGS", jags.version())),
           paste0("session_info_", tag, ".txt"))
M <- as.matrix(smp)

# population-averaged accuracy: E[expit(mu + u)] with u ~ N(0, sd_s^2 + sd_d^2),
# logistic-normal approximation (Zeger, Liang & Albert 1988)
cc <- 16 * sqrt(3) / (15 * pi)
marg <- function(j, k) {
  v <- M[, sprintf("sd_s[%d]", k)]^2 + M[, sprintf("sd_d[%d,%d]", if (TAU == "common") 1L else j, k)]^2
  plogis(M[, sprintf("mu[%d,%d]", j, k)] / sqrt(1 + cc^2 * v))
}
SE <- sapply(1:K, marg, k = 1); SP <- sapply(1:K, marg, k = 2); colnames(SE) <- colnames(SP) <- tests
YI <- SE + SP - 1
q3 <- function(x) quantile(x, c(0.5, 0.025, 0.975))
best <- function(X) tabulate(apply(X, 1, which.max), K) / nrow(X)
rank_y <- t(apply(-YI, 1, rank)); mean_rank <- colMeans(rank_y)
sucra <- (K - mean_rank) / (K - 1)

f2 <- function(x) formatC(x, format = "f", digits = 2)
ci <- function(x) { q <- q3(x); sprintf("%s (%s-%s)", f2(q[1]), f2(q[2]), f2(q[3])) }
n_st <- tapply(d$study, d$test, function(x) length(unique(x)))[tests]
n_pt <- tapply(d$TP + d$FP + d$FN + d$TN, d$test, sum)[tests]
res <- data.frame(test = tests, studies = as.integer(n_st), participants = as.integer(n_pt),
                  sens = apply(SE, 2, median), sens_lo = apply(SE, 2, quantile, 0.025), sens_hi = apply(SE, 2, quantile, 0.975),
                  spec = apply(SP, 2, median), spec_lo = apply(SP, 2, quantile, 0.025), spec_hi = apply(SP, 2, quantile, 0.975),
                  youden = apply(YI, 2, median), p_best_sens = best(SE), p_best_spec = best(SP), p_best_youden = best(YI),
                  sucra_youden = sucra, row.names = NULL)
write.csv(res, file.path("tables", paste0("dta_nma_", tag, ".csv")), row.names = FALSE)

rel <- do.call(rbind, lapply(tests[-1], function(tt) {
  rs <- SE[, tt] / SE[, REF]; rp <- SP[, tt] / SP[, REF]
  data.frame(test = tt, reference = REF,
             rel_sens = median(rs), rel_sens_lo = quantile(rs, 0.025), rel_sens_hi = quantile(rs, 0.975),
             p_sens_higher = mean(rs > 1),
             rel_spec = median(rp), rel_spec_lo = quantile(rp, 0.025), rel_spec_hi = quantile(rp, 0.975),
             p_spec_higher = mean(rp > 1), row.names = NULL)
}))
write.csv(rel, file.path("tables", paste0("dta_nma_relative_", tag, ".csv")), row.names = FALSE)

pv <- do.call(rbind, lapply(PREV, function(p) do.call(rbind, lapply(tests, function(tt) {
  ppv <- SE[, tt] * p / (SE[, tt] * p + (1 - SP[, tt]) * (1 - p))
  npv <- SP[, tt] * (1 - p) / (SP[, tt] * (1 - p) + (1 - SE[, tt]) * p)
  data.frame(prevalence = p, test = tt,
             TP = round(1000 * p * median(SE[, tt])), FN = round(1000 * p * (1 - median(SE[, tt]))),
             FP = round(1000 * (1 - p) * (1 - median(SP[, tt]))), TN = round(1000 * (1 - p) * median(SP[, tt])),
             PPV = median(ppv), NPV = median(npv))
}))))
write.csv(pv, file.path("tables", paste0("dta_nma_predictive_", tag, ".csv")), row.names = FALSE)

g <- ggplot(res, aes(1 - spec, sens, colour = test)) +
  geom_abline(linetype = 3, colour = "grey70") +
  geom_errorbar(aes(ymin = sens_lo, ymax = sens_hi), width = 0) +
  geom_errorbar(aes(xmin = 1 - spec_hi, xmax = 1 - spec_lo), width = 0, orientation = "y") +
  geom_point(size = 2.6) +
  coord_equal(xlim = c(0, 1), ylim = c(0, 1)) +
  labs(x = "1 - specificity", y = "Sensitivity", colour = NULL,
       title = sprintf("DTA network: %d tests, %d studies (%d comparative)", K, NS, paired),
       subtitle = "Population-averaged estimates with 95% credible intervals") +
  theme_minimal(base_size = 9) + theme(plot.title.position = "plot", legend.position = "bottom")
ggsave(file.path("figures", paste0("dta_nma_", tag, ".png")), g, width = 5.2, height = 5.6, dpi = 300, bg = "white")

conv_ok <- all(is.finite(rhat) & rhat < 1.05) && all(is.finite(neff) & neff >= 400)
md <- c(sprintf("# DTA network meta-analysis (%s)", tag), "",
        sprintf("- Tests: %d; studies: %d (%d evaluated more than one test); reference test: %s", K, NS, paired, REF),
        sprintf("- Convergence: max Rhat %.3f, min effective sample size %.0f (%s)", max(rhat, na.rm = TRUE),
                min(neff), if (conv_ok) "adequate" else "NOT adequate: increase DTA_ITER"),
        sprintf("- Between-study correlation of sens/spec (rho): %s", ci(M[, "rho"])),
        sprintf("- SD of the test-within-study effect: %s", if (TAU == "common") "common to all tests" else "one per test"),
        if (length(single)) sprintf("- One study only: %s. Its estimate rests on that study and on the heterogeneity of the other tests.", paste(single, collapse = ", ")),
        "",
        "| Test | Studies (participants) | Sensitivity | Specificity | Youden | P(best Youden) | SUCRA |",
        "|---|---|---|---|---|---|---|",
        sprintf("| %s | %d (%s) | %s | %s | %s | %.2f | %.2f |", res$test, res$studies, format(res$participants, big.mark = ","),
                sapply(tests, function(tt) ci(SE[, tt])), sapply(tests, function(tt) ci(SP[, tt])),
                f2(res$youden), res$p_best_youden, res$sucra_youden), "",
        sprintf("Relative accuracy vs %s:", REF), "",
        "| Test | Relative sensitivity | P(higher) | Relative specificity | P(higher) |", "|---|---|---|---|---|",
        sprintf("| %s | %s (%s-%s) | %.2f | %s (%s-%s) | %.2f |", rel$test, f2(rel$rel_sens), f2(rel$rel_sens_lo),
                f2(rel$rel_sens_hi), rel$p_sens_higher, f2(rel$rel_spec), f2(rel$rel_spec_lo), f2(rel$rel_spec_hi),
                rel$p_spec_higher))
writeLines(md, paste0("dta_nma_", tag, ".md"))

writeLines(paste0(
  "We compared the accuracy of the index tests with a Bayesian network meta-analysis of diagnostic accuracy, ",
  "using the arm-based ANOVA model of Nyaga et al. (2018). The model uses exact binomial likelihoods for true positives ",
  "and true negatives, a correlated bivariate random effect shared by all tests evaluated in the same study, and ",
  "a random effect for each test within a study, with a standard deviation ",
  if (TAU == "common") "common to all tests" else "specific to each test", " (separately for sensitivity and specificity). We report population-averaged sensitivity and specificity with 95% credible intervals, ",
  sprintf("relative sensitivity and specificity against %s, the Youden index and the probability that each test is best. ", REF),
  "Priors were N(0, 3^2) on logit-scale means and Uniform(0, 5) on standard deviations. We ran three chains with ",
  sprintf("5,000 burn-in and %s further iterations and checked convergence with the Gelman-Rubin statistic (target <1.05). ", format(ITER, big.mark = ",")),
  "Comparative studies were assessed with QUADAS-C, and certainty with GRADE for test accuracy. Rankings were treated ",
  "as secondary to the accuracy estimates and their consequences per 1,000 tested."),
  file.path("manuscript_snippets", paste0("dta_nma_", tag, "_methods.md")))
top <- res$test[which.max(res$youden)]
# A run that has not converged must not leave a clean Results paragraph behind: the tables
# and the report stay for diagnosis, the paragraph says why it is empty, and the script fails.
# Rhat < 1.05 and effective sample size >= 400 are this pipeline's settings.
conv_text <- sprintf("max Rhat %.3f, min effective sample size %.0f", max(rhat, na.rm = TRUE), min(neff))
if (!conv_ok) {
  writeLines(sprintf("[NOT CONVERGED: %s. No results are reported from this run; rerun with a larger DTA_ITER.]", conv_text),
             file.path("manuscript_snippets", paste0("dta_nma_", tag, "_results.md")))
  cat(paste(md, collapse = "\n"), "\n")
  stop("MCMC did not converge (", conv_text, "; needed: Rhat < 1.05 and effective sample size >= 400). ",
       "Tables and dta_nma_", tag, ".md were written for diagnosis; rerun with a larger DTA_ITER.", call. = FALSE)
}
writeLines(paste0(
  sprintf("The network included %d studies of %d tests for %s; %d studies evaluated more than one test. ", NS, K, TARGET, paired),
  paste(sprintf("%s had a sensitivity of %s and a specificity of %s", tests,
                sapply(tests, function(tt) sub(" \\(", " (95% CrI ", ci(SE[, tt]))),
                sapply(tests, function(tt) sub(" \\(", " (95% CrI ", ci(SP[, tt])))), collapse = "; "), ". ",
  sprintf("%s had the highest Youden index (probability of being best %.0f%%). ", top, 100 * max(res$p_best_youden)),
  sprintf("Consequences per 1,000 tested at prevalences of %s are given in the supplement.", paste0(100 * PREV, "%", collapse = ", "))),
  file.path("manuscript_snippets", paste0("dta_nma_", tag, "_results.md")))
cat(paste(md, collapse = "\n"), "\n")
