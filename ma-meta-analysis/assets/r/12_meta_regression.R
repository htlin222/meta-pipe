# =============================================================================
# 12_meta_regression.R — Meta-regression for a pairwise meta-analysis
# =============================================================================
# Fits one random-effects meta-regression (REML + Hartung-Knapp) per covariate
# planned in the protocol, and writes a row for EVERY planned covariate: fitted,
# or the reason it was not. methods_gate.py (Stage 06) reads that table, so a
# planned meta-regression cannot be dropped silently.
#
# Input CSV, one row per trial (same file as 10_robustness.R), either
#   binary : study, eI, nI, eC, nC
#   generic: study, yi, sei          (yi on the analysis scale: log RR/OR/HR, MD, SMD)
# Covariates are columns of that file, or of a study-level CSV (study, <covariates>).
# Usage (from 06_analysis/):
#   Rscript 12_meta_regression.R [infile] [tag] [covariate_csv]
#   defaults: ../05_extraction/pairwise_input.csv main ../05_extraction/study_covariates.csv (if present)
# Covariates come from analysis_plan.meta_regression.covariates in
# ../01_protocol/pico.yaml, or from MR_COVARIATES. Configuration (environment):
#   MR_COVARIATES  "name[:continuous|categorical[:per]]" separated by ";",
#                  e.g. "hr_pos:continuous:10;rob:categorical" (per = units per coefficient)
#   MR_PROTOCOL    protocol path (default ../01_protocol/pico.yaml)
#   MR_MIN_K       trials needed per coefficient (default 10, Cochrane Handbook 10.11.5.1)
#   MA_MEASURE     RR | OR | HR | MD | SMD (default RR)
#   MR_PERM        permutations for the permutation P value (default 1000; 0 = skip)
#   MA_HK_ADHOC    ci (default: no interval narrower than the conventional one) | se | none, as in 03_models.R
#   MA_SEED        RNG seed (default 20260101)
# Outputs: tables/meta_regression_<tag>.csv, figures/meta_regression_<tag>_<covariate>.png,
#          manuscript_snippets/meta_regression_<tag>_{methods,results}.md
# Guide: references/meta-regression.md
# =============================================================================
suppressPackageStartupMessages(library(metafor))
env <- function(k, d) { v <- Sys.getenv(k); if (nzchar(v)) v else d }
args    <- commandArgs(trailingOnly = TRUE)
infile  <- if (length(args) >= 1) args[1] else "../05_extraction/pairwise_input.csv"
tag     <- if (length(args) >= 2) args[2] else "main"
covfile <- if (length(args) >= 3) args[3] else "../05_extraction/study_covariates.csv"
if (length(args) >= 3 && !file.exists(covfile)) stop("Covariate file not found: ", covfile)
SM      <- toupper(env("MA_MEASURE", "RR"))
RATIO   <- SM %in% c("RR", "OR", "HR")
MIN_K   <- as.numeric(env("MR_MIN_K", "10"))
NPERM   <- as.integer(env("MR_PERM", "1000"))
SEED    <- as.integer(env("MA_SEED", "20260101"))
# The Hartung-Knapp tests of the coefficients [knapp2003] scale the conventional variance by
# the residual mean square, which falls far below 1 when the trials agree more closely than
# their standard errors predict: 30 trials in three groups gave "C vs A" 0.39 to 0.41 where the
# conventional interval is 0.19 to 0.61. The primary model guards against this (03_models.R:
# the wider of the two intervals [jackson2017; vanaert2019]); the meta-regression did not.
# Those two papers study the pooled mean; applying their rule to each coefficient and to the
# omnibus test (the larger of the two P values) is a pipeline setting. MA_HK_ADHOC=se is
# metafor's test = "adhoc", the truncation at 1 that [knapp2003] proposed for meta-regression.
HK_ADHOC <- tolower(env("MA_HK_ADHOC", "ci"))
if (!HK_ADHOC %in% c("ci", "se", "none")) stop("MA_HK_ADHOC must be ci, se or none (found '", HK_ADHOC, "').")
HK_TEST <- if (HK_ADHOC == "se") "adhoc" else "knha"
for (dd in c("tables", "figures", "manuscript_snippets")) dir.create(dd, showWarnings = FALSE)

# --- planned covariates (keep identical in nma_12_meta_regression.R) ----------
planned_covariates <- function() {
  s <- Sys.getenv("MR_COVARIATES")
  if (nzchar(s)) {
    items <- lapply(strsplit(trimws(strsplit(s, ";")[[1]]), ":"), function(p)
      list(name = trimws(p[1]), type = if (length(p) >= 2) trimws(p[2]), per = if (length(p) >= 3) as.numeric(p[3])))
  } else {
    f <- env("MR_PROTOCOL", "../01_protocol/pico.yaml")
    if (!file.exists(f)) stop("No covariates: set MR_COVARIATES or plan them in ", f)
    mr <- yaml::yaml.load(paste(readLines(f, warn = FALSE), collapse = "\n"))$analysis_plan$meta_regression
    if (identical(mr$applicable, FALSE)) {
      cat("Protocol: meta-regression not applicable (", mr$reason, ")\n", sep = ""); quit(status = 0)
    }
    items <- lapply(mr$covariates, function(x) if (is.list(x)) x else list(name = x))
  }
  items <- Filter(function(x) length(x$name) && nzchar(x$name), items)
  if (!length(items)) stop("No covariates planned: fill analysis_plan.meta_regression.covariates or set MR_COVARIATES")
  lapply(items, function(x) {
    type <- if (length(x$type) && nzchar(x$type)) x$type else ""
    if (!type %in% c("", "continuous", "categorical")) stop("Covariate ", x$name, ": type must be continuous or categorical")
    per <- if (length(x$per)) as.numeric(x$per) else 1
    if (is.na(per) || per <= 0) stop("Covariate ", x$name, ": per must be a positive number")
    list(name = x$name, type = type, per = per)
  })
}
add_covariates <- function(d, covs) {   # join study-level covariates missing from the outcome file
  need <- setdiff(vapply(covs, `[[`, "", "name"), names(d))
  if (!length(need) || !file.exists(covfile)) return(d)
  cv <- read.csv(covfile, check.names = FALSE)
  if (!"study" %in% names(cv) || anyDuplicated(cv$study)) stop(covfile, ": needs one row per study and a 'study' column")
  absent <- setdiff(d$study, cv$study)
  # No trial found in the covariate file: the study labels differ between the two files
  # ("Trial 1" / "trial 1"). Every covariate would be empty, and the table used to call that
  # "same value in every trial", a status the Stage 06 gate accepts as a finished analysis.
  if (!any(d$study %in% cv$study)) {
    stop(covfile, " has no row for any trial of ", infile, ": the 'study' labels do not match (for example '",
         d$study[1], "' against '", cv$study[1], "'). Nothing written.", call. = FALSE)
  }
  if (length(absent)) warning(covfile, " has no row for: ", paste(absent, collapse = ", "), call. = FALSE)
  for (v in intersect(need, names(cv))) d[[v]] <- cv[[v]][match(d$study, cv$study)]
  d
}
slug <- function(x) gsub("^_+|_+$", "", gsub("[^A-Za-z0-9]+", "_", x))

covs <- planned_covariates()
d <- read.csv(infile, check.names = FALSE)
if (!"study" %in% names(d) || anyDuplicated(d$study)) stop(infile, ": expected one row per study")
d <- add_covariates(d, covs)
if (all(c("eI", "nI", "eC", "nC") %in% names(d))) {
  if (!SM %in% c("RR", "OR")) stop("Arm counts support MA_MEASURE RR or OR; use yi, sei for ", SM)
  # drop00: a study with no events in either arm has no ratio. With 0.5 added to every
  # cell, 0/50 vs 0/400 would enter as RR 7.9 [sweeting2004; cheng2016].
  es <- escalc(measure = SM, ai = d$eI, n1i = d$nI, ci = d$eC, n2i = d$nC, drop00 = TRUE)
  d$yi <- as.numeric(es$yi); d$vi <- es$vi
} else {
  if (!all(c("yi", "sei") %in% names(d))) stop(infile, ": needs eI,nI,eC,nC or yi,sei")
  d$vi <- d$sei^2
}
usable <- is.finite(d$yi) & is.finite(d$vi) & d$vi > 0
# Trials without an estimable effect are named here and in the Results snippet, not dropped in silence.
no_effect <- as.character(d$study[!usable])
if (length(no_effect)) message("No estimable effect, left out of every meta-regression: ", paste(no_effect, collapse = ", "))
d <- d[usable, ]

row <- function(cv, type, status, reason = "", ...) {
  r <- data.frame(covariate = cv$name, type = type, status = status, reason = reason, term = "", per = cv$per,
                  k = NA, k_missing = NA, estimate = NA, lo = NA, hi = NA, p = NA, interval = "", p_model = NA, p_perm = NA,
                  tau2_unadjusted = NA, tau2_residual = NA, r2_pct = NA, i2_residual = NA)
  x <- list(...); for (n in names(x)) r[[n]] <- x[[n]]
  r
}
tr <- function(x) if (RATIO) exp(x) else x

fit_one <- function(cv) {
  if (!cv$name %in% names(d)) return(row(cv, cv$type, "missing_column", "covariate was not extracted"))
  v <- d[[cv$name]]
  if (is.character(v)) v[!nzchar(trimws(v))] <- NA
  type <- if (nzchar(cv$type)) cv$type else if (is.numeric(v)) "continuous" else "categorical"
  ok <- !is.na(v); k <- sum(ok); km <- sum(!ok)
  # An empty column is missing data, not "no variation": it must not pass the gate as analysed.
  if (k == 0) return(row(cv, type, "failed", sprintf("no value in any of the %d trials", km), k = k, k_missing = km))
  if (type == "continuous" && !is.numeric(v)) return(row(cv, type, "failed", "planned as continuous but holds non-numeric values"))
  if (length(unique(v[ok])) < 2) return(row(cv, type, "no_variation",
    sprintf("same value in every trial with data%s", if (km) sprintf(" (%d of %d trials have no value)", km, k + km) else ""),
    k = k, k_missing = km))
  x <- if (type == "categorical") factor(v[ok]) else v[ok]
  ncoef <- if (type == "categorical") nlevels(x) - 1 else 1
  if (k < MIN_K * ncoef) return(row(cv, type, "too_few_studies",
    sprintf("%d trials with data%s; %g needed (%g per coefficient)", k,
            if (km) sprintf(" (%d of %d trials have no value)", km, k + km) else "", MIN_K * ncoef, MIN_K), k = k, k_missing = km))
  z <- data.frame(yi = d$yi[ok], vi = d$vi[ok], study = d$study[ok])
  z$x <- if (type == "categorical") x else (x - mean(x)) / cv$per
  m <- tryCatch(list(m0 = rma(yi, vi, data = z, method = "REML", test = HK_TEST),   # same trials as the regression
                     m1 = rma(yi, vi, mods = ~ x, data = z, method = "REML", test = HK_TEST),
                     mz = rma(yi, vi, mods = ~ x, data = z, method = "REML", test = "z")), error = function(e) conditionMessage(e))
  if (is.character(m)) return(row(cv, type, "failed", m, k = k, k_missing = km))
  m0 <- m$m0; m1 <- m$m1; mz <- m$mz
  # Per coefficient: the conventional interval and P value when the Hartung-Knapp interval is the narrower one.
  conv <- HK_ADHOC == "ci" & (m1$ci.ub - m1$ci.lb) < (mz$ci.ub - mz$ci.lb)
  lo <- ifelse(conv, mz$ci.lb, m1$ci.lb); hi <- ifelse(conv, mz$ci.ub, m1$ci.ub); pv <- ifelse(conv, mz$pval, m1$pval)
  p_model <- if (HK_ADHOC == "ci") max(m1$QMp, mz$QMp) else m1$QMp
  set.seed(SEED)
  pp <- if (NPERM > 0) tryCatch({ pt <- permutest(m1, iter = NPERM, progbar = FALSE)
                                  (if (is.null(pt$QMp)) pt$pval else pt$QMp)[1] }, error = function(e) NA) else NA
  png(sprintf("figures/meta_regression_%s_%s.png", tag, slug(cv$name)), width = 7, height = 5.5, units = "in", res = 300)
  tryCatch({
    if (type == "continuous") {
      mp <- rma(yi, vi, mods = ~ xr, data = cbind(z, xr = x), method = "REML", test = "knha")
      regplot(mp, xlab = cv$name, ylab = if (RATIO) paste(SM, "(log scale)") else SM, bty = "l", las = 1,
              atransf = if (RATIO) exp, refline = 0, pi = FALSE)
    } else {
      w <- 1 / sqrt(z$vi); set.seed(SEED)
      plot(jitter(as.integer(x), 0.4), tr(z$yi), cex = 0.7 + 2.3 * w / max(w), pch = 21, bg = "grey80", xaxt = "n", bty = "l",
           las = 1, log = if (RATIO) "y" else "", xlim = c(0.5, nlevels(x) + 0.5), xlab = cv$name, ylab = if (RATIO) paste(SM, "(log scale)") else SM)
      axis(1, seq_len(nlevels(x)), levels(x)); abline(h = if (RATIO) 1 else 0, lty = 2)
      q <- predict(m1, newmods = rbind(0, diag(nlevels(x) - 1)))
      if (HK_ADHOC == "ci") { qz <- predict(mz, newmods = rbind(0, diag(nlevels(x) - 1)))   # same guard for the level means
                              q$ci.lb <- pmin(q$ci.lb, qz$ci.lb); q$ci.ub <- pmax(q$ci.ub, qz$ci.ub) }
      segments(seq_len(nlevels(x)), tr(q$ci.lb), y1 = tr(q$ci.ub), lwd = 2)
      points(seq_len(nlevels(x)), tr(q$pred), pch = 18, cex = 1.8)
    }
  }, finally = dev.off())
  terms <- if (type == "categorical") sprintf("%s vs %s", levels(x)[-1], levels(x)[1]) else sprintf("per %g increase", cv$per)
  do.call(rbind, lapply(seq_len(ncoef), function(j) row(cv, type, "fitted", term = terms[j], k = k, k_missing = km,
    estimate = tr(m1$b[j + 1]), lo = tr(lo[j + 1]), hi = tr(hi[j + 1]), p = pv[j + 1],
    interval = if (conv[j + 1]) "conventional (Hartung-Knapp was narrower)" else if (HK_ADHOC == "se") "Hartung-Knapp, truncated" else "Hartung-Knapp",
    p_model = p_model, p_perm = pp,
    tau2_unadjusted = m0$tau2, tau2_residual = m1$tau2, r2_pct = if (is.null(m1$R2)) NA else m1$R2, i2_residual = m1$I2)))
}
out <- do.call(rbind, lapply(covs, fit_one))
# Holm adjustment across the covariates that were tested (one omnibus test each). A planned
# covariate that could not be fitted has no test, so it is not in the count; the Methods
# sentence gives the count (it used to list every planned covariate and say "adjusted for
# the number of covariates").
one <- !duplicated(out$covariate) & out$status == "fitted"
adj <- setNames(p.adjust(out$p_model[one], "holm"), out$covariate[one])
out$p_holm <- unname(adj[out$covariate])
write.csv(out, sprintf("tables/meta_regression_%s.csv", tag), row.names = FALSE, na = "")

# --- manuscript snippets ------------------------------------------------------
f2 <- function(x) formatC(x, format = "f", digits = 2)
fp <- function(p) if (is.na(p)) "not available" else if (p < 0.001) "<0.001" else sub("^", "=", formatC(p, format = "f", digits = 3))
fit <- out[out$status == "fitted", ]; not <- out[out$status != "fitted", ]
writeLines(sprintf(paste0(
  "We explored study-level sources of heterogeneity with univariable random-effects meta-regression ",
  "(restricted maximum likelihood, Hartung-Knapp tests%s) for %s. A covariate was analysed only when at least %g trials ",
  "per coefficient reported it.%s %s ",
  "These are between-trial associations and are open to ecological bias. Analyses used metafor version %s."),
  c(ci = "; where a Hartung-Knapp interval was narrower than the conventional one, the conventional interval and P value are reported",
    se = ", with the variance scaling factor not allowed below 1", none = "")[[HK_ADHOC]],
  paste(unique(out$covariate), collapse = ", "), MIN_K,
  if (NPERM > 0) sprintf(" We also calculated permutation P values (%d permutations).", NPERM) else "",
  if (sum(one) > 1) sprintf("The P value of each covariate (one test of all its coefficients) was adjusted with the Holm method for the %d covariates analysed.", sum(one))
  else if (sum(one) == 1) "One covariate was analysed, so its P value needed no adjustment for multiple testing."
  else "No covariate could be analysed.", packageVersion("metafor")),
  sprintf("manuscript_snippets/meta_regression_%s_methods.md", tag))
# One sentence per covariate. The Holm-adjusted P value belongs to the test of the covariate as
# a whole. With three or more categories it was printed after each coefficient's interval:
# "B vs A ... -0.00 (95% confidence interval -0.01 to 0.01; Holm-adjusted P<0.001)".
what <- if (RATIO) paste("ratio of", c(RR = "risk ratios", OR = "odds ratios", HR = "hazard ratios")[[SM]]) else "difference in effect"
res <- c(vapply(unique(fit$covariate), function(cvn) { r <- fit[fit$covariate == cvn, ]
  est <- sprintf("%s (95%% confidence interval %s to %s%s)", f2(r$estimate), f2(r$lo), f2(r$hi),
                 ifelse(grepl("^conventional", r$interval), ", conventional interval", ""))
  tau <- sprintf("between-trial variance was %s without and %s with the covariate.",
                 formatC(r$tau2_unadjusted[1], format = "f", digits = 3), formatC(r$tau2_residual[1], format = "f", digits = 3))
  if (nrow(r) == 1) sprintf("For %s (%s; %d trials), the %s was %s, Holm-adjusted P%s; %s", cvn, r$term, r$k, what, est, fp(r$p_holm), tau)
  else sprintf("For %s (%d trials), the %s was %s; the test of the covariate as a whole gave Holm-adjusted P%s; %s",
               cvn, r$k[1], what, paste(sprintf("%s for %s", est, r$term), collapse = ", "), fp(r$p_holm[1]), tau) }, ""),
  if (nrow(not)) sprintf("Meta-regression on %s was planned but not possible (%s).", not$covariate, not$reason),
  if (length(no_effect)) sprintf("%d trial%s without an estimable effect (%s) could not enter any meta-regression.",
                                 length(no_effect), if (length(no_effect) > 1) "s" else "", paste(no_effect, collapse = ", ")))
writeLines(paste(res, collapse = " "), sprintf("manuscript_snippets/meta_regression_%s_results.md", tag))
print(out[c("covariate", "status", "term", "k", "estimate", "lo", "hi", "p_holm", "reason")], digits = 3)
bad <- out$covariate[out$status %in% c("missing_column", "failed")]
if (length(bad)) message("ACTION NEEDED, Stage 06 will not pass: ", paste(unique(bad), collapse = ", "))
