# =============================================================================
# dta_01_bivariate.R — Diagnostic test accuracy meta-analysis, one test at a time
# =============================================================================
# Bivariate binomial-normal GLMM (exact binomial within-study likelihood,
# correlated random effects for logit sensitivity and logit specificity),
# as recommended by the Cochrane Handbook for DTA Reviews v2 (2023, ch. 10).
# A singular (boundary) fit is kept: it is a converged maximum-likelihood fit.
# When the GLMM errors, does not converge or has no finite estimate, sensitivity
# and specificity are pooled in two univariate random-effects logistic models
# (exact binomial, no continuity correction) [takwoingi2017]. Only when those
# have no usable estimate either (a cell that is zero in every study) does the
# script use the Reitsma normal-approximation model (mada). The model, the
# reason and any continuity correction are written to the table, the report
# and the Methods paragraph. For each test: pooled sensitivity/specificity (95% CI),
# 95% prediction region, SROC plot with confidence and prediction ellipses,
# DOR, LR+ / LR-, paired forest plot, and consequences per 1,000 tested at
# the stated prevalence (GRADE for DTA: TP, FP, FN, TN per 1,000).
#
# Input CSV: study, test, TP, FP, FN, TN   (test may be a single value)
# Usage (from 06_analysis/):
#   Rscript dta_01_bivariate.R [infile] [tag]
#   defaults: ../05_extraction/dta_input.csv main
# Configuration (environment variables):
#   DTA_PREV      comma-separated prevalences for per-1,000 tables (default 0.05,0.10,0.20)
#   DTA_TARGET    target condition label (default "the target condition")
# Outputs: tables/dta_pooled_<tag>.csv, tables/dta_per1000_<tag>.csv,
#          figures/dta_sroc_<tag>_<test>.png, figures/dta_forest_<tag>_<test>.png,
#          tables/dta_not_pooled_<tag>.csv (tests with one study: listed, not pooled),
#          dta_<tag>.md, manuscript_snippets/dta_<tag>_{methods,results}.md
# =============================================================================
suppressPackageStartupMessages({ library(lme4); library(ggplot2) })
env <- function(k, d) { v <- Sys.getenv(k); if (nzchar(v)) v else d }
args   <- commandArgs(trailingOnly = TRUE)
infile <- if (length(args) >= 1) args[1] else "../05_extraction/dta_input.csv"
tag    <- if (length(args) >= 2) args[2] else "main"
PREV   <- as.numeric(strsplit(env("DTA_PREV", "0.05,0.10,0.20"), ",")[[1]])
TARGET <- env("DTA_TARGET", "the target condition")
for (dd in c("tables", "figures", "manuscript_snippets")) dir.create(dd, showWarnings = FALSE)

d <- read.csv(infile)
.mp <- Sys.getenv("MP_RECORD_INPUTS", "../../../tooling/r/mp_record_inputs.R")  # A06.1 staleness record
if (file.exists(.mp)) source(.mp) else mp_record_inputs <- function(...) warning(
  "mp_record_inputs.R not found (set MP_RECORD_INPUTS): inputs not recorded, stage assertion A06.1 will fail")
mp_record_inputs(infile, run = tag)
stopifnot(all(c("study", "TP", "FP", "FN", "TN") %in% names(d)))
if (!"test" %in% names(d)) d$test <- "Index test"
d$test <- as.character(d$test)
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
safe <- function(s) gsub("[^A-Za-z0-9]+", "_", s)

fit_bivariate <- function(x) {
  long <- rbind(data.frame(study = x$study, sens = 1, spec = 0, pos = x$TP, n = x$TP + x$FN),
                data.frame(study = x$study, sens = 0, spec = 1, pos = x$TN, n = x$TN + x$FP))
  m <- tryCatch(suppressWarnings(glmer(cbind(pos, n - pos) ~ 0 + sens + spec + (0 + sens + spec | study),
                                      data = long, family = binomial,
                                      control = glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 2e5)))),
                error = function(e) e)
  # A singular fit is a converged fit: with few studies maximum likelihood often puts a
  # between-study variance at 0 or the correlation at +1 / -1 [takwoingi2017]. It is not a
  # reason to leave the exact binomial model for a normal approximation, which needs a
  # continuity correction that biases accuracy downward exactly when data are sparse
  # [chu2006; takwoingi2017]. Only a real failure does that: an error, an optimiser or
  # gradient warning, or no finite estimate (no false negatives, or no false positives, in
  # any study: the pooled logit is infinite).
  why <- if (inherits(m, "error")) paste("the mixed model stopped:", conditionMessage(m)) else {
    msgs <- m@optinfo$conv$lme4$messages; msgs <- msgs[!grepl("singular", msgs)]
    V <- as.matrix(vcov(m))
    if (length(msgs) || m@optinfo$conv$opt != 0) paste("the mixed model did not converge:", sub("\n.*", "", c(msgs, "optimiser stopped early")[1]))
    else if (min(sum(x$FN), sum(x$TP), sum(x$FP), sum(x$TN)) == 0 || !all(is.finite(V)))
      "no finite estimate: one cell of the 2x2 table is zero in every study"
    else NULL
  }
  if (is.null(why)) {
    b <- fixef(m); vc <- VarCorr(m)$study; sing <- isSingular(m)
    return(list(method = paste0("bivariate GLMM (lme4)", if (sing) ", boundary estimate of the between-study variance or correlation" else ""),
                fallback_reason = "", continuity_correction = "none", model = "bivariate",
                mu = unname(b[c("sens", "spec")]),
                V = V[c("sens", "spec"), c("sens", "spec")], Sigma = as.matrix(vc)[c("sens", "spec"), c("sens", "spec")]))
  }
  # The bivariate model could not be fitted. The next model is the pair of univariate
  # random-effects logistic regressions, one for sensitivity and one for specificity:
  # exact binomial likelihood, no continuity correction, the between-study correlation
  # left out ("univariate random effects logistic regression models are appropriate
  # when a bivariate model cannot be fitted", [takwoingi2017]). This step used to go
  # straight to the Reitsma normal approximation, which adds 0.5 to every cell of
  # every study as soon as one cell is zero.
  uni <- fit_univariate(x)
  if (is.null(uni$why)) {
    message("univariate fallback: ", why)
    return(list(method = "two univariate random-effects logistic models (lme4); between-study correlation not estimated",
                fallback_reason = why, continuity_correction = "none", model = "univariate",
                mu = uni$mu, V = diag(uni$var), Sigma = diag(uni$tau2), no_rho = TRUE))
  }
  # Last resort, and only when the univariate models have no usable estimate either
  # (in practice: no false negative, or no false positive, in any study).
  why <- paste0(why, "; univariate models: ", uni$why)
  if (!requireNamespace("mada", quietly = TRUE)) stop("GLMM failed (", why, ") and mada is not installed")
  message("Reitsma fallback: ", why)
  zero <- any(x[c("TP", "FN", "FP", "TN")] == 0)   # mada then adds 0.5 to every cell of every study
  r <- mada::reitsma(data.frame(TP = x$TP, FN = x$FN, FP = x$FP, TN = x$TN))
  cf <- coef(r)   # tsens, tfpr (logit sens, logit fpr)
  V <- vcov(r)[1:2, 1:2]; J <- diag(c(1, -1))
  list(method = paste0("Reitsma bivariate (mada, normal approximation)",
                       if (zero) "; 0.5 added to every cell of every study" else ""),
       fallback_reason = why, continuity_correction = if (zero) "0.5 added to every cell of every study" else "none",
       model = "reitsma", mu = c(cf[1], -cf[2]), V = J %*% V %*% J, Sigma = J %*% r$Psi %*% J)
}

# One random-intercept logistic model per margin. `why` is NULL when both gave a
# converged, finite estimate (a variance estimated as zero is such a fit).
fit_univariate <- function(x) {
  one <- function(pos, neg, label) {
    if (sum(pos) == 0 || sum(neg) == 0) return(list(why = paste(label, "has a cell that is zero in every study")))
    dd <- data.frame(study = x$study, pos = pos, neg = neg)
    m <- tryCatch(suppressWarnings(glmer(cbind(pos, neg) ~ 1 + (1 | study), data = dd, family = binomial,
                                        control = glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 2e5)))),
                  error = function(e) e)
    if (inherits(m, "error")) return(list(why = paste(label, "model stopped:", conditionMessage(m))))
    msgs <- m@optinfo$conv$lme4$messages; msgs <- msgs[!grepl("singular", msgs)]
    v <- as.numeric(vcov(m))
    if (length(msgs) || m@optinfo$conv$opt != 0 || !is.finite(v)) return(list(why = paste(label, "model did not converge")))
    list(why = NULL, mu = unname(fixef(m)), var = v, tau2 = as.numeric(VarCorr(m)$study))
  }
  se <- one(x$TP, x$FN, "sensitivity"); sp <- one(x$TN, x$FP, "specificity")
  why <- c(se$why, sp$why)
  if (length(why)) return(list(why = paste(why, collapse = "; ")))
  list(why = NULL, mu = c(se$mu, sp$mu), var = c(se$var, sp$var), tau2 = c(se$tau2, sp$tau2))
}

ellipse_pts <- function(mu, S, level = 0.95, n = 200) {
  r <- sqrt(qchisq(level, 2)); th <- seq(0, 2 * pi, length.out = n)
  e <- t(mu + t(chol(S)) %*% rbind(cos(th), sin(th)) * r)
  data.frame(sens = plogis(e[, 1]), fpr = 1 - plogis(e[, 2]))
}

# A test with one study cannot be pooled. It is still a result of the review: it goes
# into tables/dta_not_pooled_<tag>.csv, the report and the Results paragraph, with the
# study's own counts. (It used to be dropped with a console message only.) When no test
# has two studies there is nothing to pool and the script stops before writing anything.
n_by_test <- table(factor(d$test, levels = unique(d$test)))
single <- d[d$test %in% names(n_by_test)[n_by_test < 2], ]
if (all(n_by_test < 2)) {
  stop("No test has 2 or more studies (", paste(sprintf("%s: %d", names(n_by_test), as.integer(n_by_test)), collapse = "; "),
       "): there is nothing to pool. Report the single studies narratively. No output was written.")
}
NP <- data.frame(test = single$test, study = single$study, participants = single$TP + single$FP + single$FN + single$TN,
                 TP = single$TP, FP = single$FP, FN = single$FN, TN = single$TN,
                 sens = single$TP / (single$TP + single$FN), spec = single$TN / (single$TN + single$FP),
                 reason = rep("one study: not pooled", nrow(single)))
write.csv(NP, file.path("tables", paste0("dta_not_pooled_", tag, ".csv")), row.names = FALSE)

pooled <- list(); per1000 <- list()
for (tt in unique(d$test)) {
  x <- d[d$test == tt, ]
  if (nrow(x) < 2) { message("not pooled, one study: ", tt); next }
  f <- fit_bivariate(x)
  se <- sqrt(diag(f$V)); z <- qnorm(0.975)
  sens <- plogis(f$mu[1] + c(0, -z, z) * se[1]); spec <- plogis(f$mu[2] + c(0, -z, z) * se[2])
  # delta-method intervals for DOR and LRs on the log scale
  g_dor <- c(1, 1); ldor <- sum(f$mu); se_dor <- sqrt(drop(t(g_dor) %*% f$V %*% g_dor))
  ps <- sens[1]; pp <- spec[1]
  lrp <- ps / (1 - pp); lrn <- (1 - ps) / pp
  g_lrp <- c(1 - ps, pp); g_lrn <- c(-ps, -(1 - pp))
  se_lrp <- sqrt(drop(t(g_lrp) %*% f$V %*% g_lrp)); se_lrn <- sqrt(drop(t(g_lrn) %*% f$V %*% g_lrn))
  pooled[[tt]] <- data.frame(test = tt, studies = nrow(x), participants = sum(x$TP + x$FP + x$FN + x$TN), method = f$method,
    sens = sens[1], sens_lo = sens[2], sens_hi = sens[3], spec = spec[1], spec_lo = spec[2], spec_hi = spec[3],
    dor = exp(ldor), dor_lo = exp(ldor - z * se_dor), dor_hi = exp(ldor + z * se_dor),
    lr_pos = lrp, lr_pos_lo = exp(log(lrp) - z * se_lrp), lr_pos_hi = exp(log(lrp) + z * se_lrp),
    lr_neg = lrn, lr_neg_lo = exp(log(lrn) - z * se_lrn), lr_neg_hi = exp(log(lrn) + z * se_lrn),
    tau_sens = sqrt(f$Sigma[1, 1]), tau_spec = sqrt(f$Sigma[2, 2]),
    rho = if (!isTRUE(f$no_rho) && min(diag(f$Sigma)) > 0) f$Sigma[1, 2] / sqrt(f$Sigma[1, 1] * f$Sigma[2, 2]) else NA_real_,
    fallback_reason = f$fallback_reason, continuity_correction = f$continuity_correction, fallback_model = f$model)
  for (p in PREV) per1000[[paste(tt, p)]] <- data.frame(test = tt, prevalence = p,
    TP = round(1000 * p * ps), FN = round(1000 * p * (1 - ps)),
    FP = round(1000 * (1 - p) * (1 - pp)), TN = round(1000 * (1 - p) * pp),
    PPV = p * ps / (p * ps + (1 - p) * (1 - pp)), NPV = (1 - p) * pp / ((1 - p) * pp + p * (1 - ps)))

  # SROC: study points, summary point, 95% confidence and prediction regions
  obs <- data.frame(sens = x$TP / (x$TP + x$FN), fpr = x$FP / (x$FP + x$TN), n = x$TP + x$FP + x$FN + x$TN)
  conf <- ellipse_pts(f$mu, f$V); pred <- ellipse_pts(f$mu, f$V + f$Sigma)
  g <- ggplot() +
    geom_abline(slope = 1, intercept = 0, colour = "grey80", linetype = 3) +
    geom_point(data = obs, aes(fpr, sens, size = n), shape = 1, colour = "grey30") +
    geom_path(data = pred, aes(fpr, sens), linetype = 2, colour = "#B2182B") +
    geom_path(data = conf, aes(fpr, sens), colour = "#2166AC") +
    annotate("point", x = 1 - spec[1], y = sens[1], shape = 18, size = 4, colour = "#2166AC") +
    scale_size_area(max_size = 6, guide = "none") +
    coord_equal(xlim = c(0, 1), ylim = c(0, 1)) +
    labs(x = "1 - specificity", y = "Sensitivity", title = sprintf("%s: SROC space (%d studies)", tt, nrow(x)),
         subtitle = sprintf("Summary sens %.2f, spec %.2f.\nSolid: 95%% confidence region; dashed: 95%% prediction region.", sens[1], spec[1])) +
    theme_minimal(base_size = 9) + theme(plot.title.position = "plot")
  ggsave(file.path("figures", sprintf("dta_sroc_%s_%s.png", tag, safe(tt))), g, width = 5.2, height = 5.4, dpi = 300, bg = "white")

  # paired forest plot (Wilson intervals per study)
  wil <- function(k, n) { p <- k / n; z2 <- qnorm(0.975)^2; c0 <- (p + z2 / (2 * n)) / (1 + z2 / n)
    h <- sqrt(p * (1 - p) / n + z2 / (4 * n^2)) * sqrt(z2) / (1 + z2 / n); cbind(p, c0 - h, c0 + h) }
  fs <- rbind(data.frame(study = x$study, what = "Sensitivity", wil(x$TP, x$TP + x$FN)),
              data.frame(study = x$study, what = "Specificity", wil(x$TN, x$TN + x$FP)))
  names(fs)[3:5] <- c("est", "lo", "hi")
  pool <- data.frame(what = c("Sensitivity", "Specificity"), est = c(sens[1], spec[1]), lo = c(sens[2], spec[2]), hi = c(sens[3], spec[3]))
  gf <- ggplot(fs, aes(est, reorder(study, -seq_along(study)))) +
    geom_errorbar(aes(xmin = lo, xmax = hi), width = 0.25, orientation = "y") + geom_point(size = 1.6) +
    geom_rect(data = pool, aes(xmin = lo, xmax = hi, ymin = -Inf, ymax = Inf), inherit.aes = FALSE, alpha = 0.12, fill = "#2166AC") +
    geom_vline(data = pool, aes(xintercept = est), colour = "#2166AC") +
    facet_wrap(~what) + scale_x_continuous(limits = c(0, 1)) +
    labs(x = "Estimate (95% CI); band = pooled 95% CI", y = NULL, title = sprintf("%s: paired forest plot", tt)) +
    theme_minimal(base_size = 9) + theme(plot.title.position = "plot")
  ggsave(file.path("figures", sprintf("dta_forest_%s_%s.png", tag, safe(tt))), gf, width = 7.2, height = 1.6 + 0.22 * nrow(x), dpi = 300, bg = "white")
}
P <- do.call(rbind, pooled); K <- do.call(rbind, per1000)
write.csv(P, file.path("tables", paste0("dta_pooled_", tag, ".csv")), row.names = FALSE)
write.csv(K, file.path("tables", paste0("dta_per1000_", tag, ".csv")), row.names = FALSE)

f2 <- function(x) formatC(x, format = "f", digits = 2)
md <- c(sprintf("# Diagnostic accuracy (%s)", tag), "",
        "| Test | Studies (n) | Sensitivity (95% CI) | Specificity (95% CI) | LR+ | LR- | Model |", "|---|---|---|---|---|---|---|",
        sprintf("| %s | %d (%s) | %s (%s-%s) | %s (%s-%s) | %s | %s | %s |", P$test, P$studies, format(P$participants, big.mark = ","),
                f2(P$sens), f2(P$sens_lo), f2(P$sens_hi), f2(P$spec), f2(P$spec_lo), f2(P$spec_hi), f2(P$lr_pos), f2(P$lr_neg), P$method),
        "", "Per 1,000 people tested (GRADE for DTA):", "",
        "| Test | Prevalence | TP | FN | FP | TN | PPV | NPV |", "|---|---|---|---|---|---|---|---|",
        sprintf("| %s | %.0f%% | %d | %d | %d | %d | %.0f%% | %.0f%% |", K$test, 100 * K$prevalence, K$TP, K$FN, K$FP, K$TN, 100 * K$PPV, 100 * K$NPV))
if (nrow(NP)) md <- c(md, "", "Not pooled (one study each; the study's own counts):", "",
                      "| Test | Study | n | TP | FP | FN | TN | Sensitivity | Specificity |", "|---|---|---|---|---|---|---|---|---|",
                      sprintf("| %s | %s | %d | %d | %d | %d | %d | %s | %s |", NP$test, NP$study, NP$participants,
                              NP$TP, NP$FP, NP$FN, NP$TN, f2(NP$sens), f2(NP$spec)))
writeLines(md, paste0("dta_", tag, ".md"))
# Say which model produced each estimate, not which one might have.
fb <- P[nzchar(P$fallback_reason), ]
fallback_text <- if (!nrow(fb)) "" else paste0(paste(sprintf(
  "For %s the mixed model gave no usable estimate (%s) and %s.",
  fb$test, fb$fallback_reason,
  ifelse(fb$fallback_model == "univariate",
         "sensitivity and specificity were pooled in two separate univariate random-effects logistic regression models, which do not estimate their correlation",
         paste0("the Reitsma normal-approximation bivariate model was fitted instead",
                ifelse(fb$continuity_correction == "none", "", ", after adding 0.5 to every cell of every study, which biases accuracy downward")))),
  collapse = " "), " ")
writeLines(paste0(
  "We extracted 2x2 data (true positives, false positives, false negatives, true negatives) for each index test against the reference standard. ",
  "For each test we fitted a bivariate binomial-normal random-effects model (generalised linear mixed model with exact binomial within-study likelihood), ",
  "which jointly pools logit sensitivity and logit specificity and accounts for their correlation. ", fallback_text,
  "We report summary sensitivity and specificity with 95% confidence intervals, 95% prediction regions in SROC space, likelihood ratios, and the consequences per 1,000 people tested ",
  sprintf("at prevalences of %s, following GRADE guidance for test accuracy. ", paste0(100 * PREV, "%", collapse = ", ")),
  "Risk of bias and applicability were assessed with QUADAS-3 (QUADAS-C for comparative accuracy), and reporting follows PRISMA-DTA."),
  file.path("manuscript_snippets", paste0("dta_", tag, "_methods.md")))
not_pooled_text <- if (!nrow(NP)) character(0) else sprintf(
  "%s was evaluated in one study (%s, %s participants: %d of %d with and %d of %d without %s correctly classified), so no summary estimate was calculated.",
  NP$test, NP$study, format(NP$participants, big.mark = ","), NP$TP, NP$TP + NP$FN, NP$TN, NP$TN + NP$FP, TARGET)
writeLines(paste(c(sprintf("For %s (%d studies, %s participants), summary sensitivity was %s (95%% CI %s to %s) and specificity %s (%s to %s).",
                         P$test, P$studies, format(P$participants, big.mark = ","), f2(P$sens), f2(P$sens_lo), f2(P$sens_hi),
                         f2(P$spec), f2(P$spec_lo), f2(P$spec_hi)), not_pooled_text), collapse = " "),
           file.path("manuscript_snippets", paste0("dta_", tag, "_results.md")))
cat(paste(md, collapse = "\n"), "\n")
