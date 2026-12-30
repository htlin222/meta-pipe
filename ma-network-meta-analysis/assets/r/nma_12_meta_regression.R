# =============================================================================
# nma_12_meta_regression.R — Bayesian network meta-regression
# =============================================================================
# Standalone (gemtc + JAGS). One random-effects network meta-regression per
# covariate planned in the protocol, with a SHARED interaction coefficient: each
# active treatment's effect versus the reference changes by the same amount per
# unit of the covariate (NICE DSU TSD 3; Dias 2013). Under this model
#   - only trials that contain the reference arm inform the coefficient;
#   - effects between two non-reference treatments do not depend on the covariate.
# A row is written for EVERY planned covariate: fitted, or why it was not.
# methods_gate.py (Stage 06) reads that table.
#
# Input CSV, one row per arm: study, treatment and either
#   event, n                  binary (OR)
#   mean, sd, n               continuous (MD)
#   diff, std.err             contrasts vs each trial's first arm (gemtc data.re: that
#                             arm has diff = NA, and std.err = NA or, in multi-arm
#                             trials, its own standard error); set NMA_MEASURE
# Covariates are study-level columns of that file, or of a CSV (study, <covariates>).
# Usage (from 06_analysis/):
#   Rscript nma_12_meta_regression.R [infile] [tag] [covariate_csv]
#   defaults: ../05_extraction/nma_input.csv main ../05_extraction/study_covariates.csv (if present)
# Covariates come from analysis_plan.meta_regression.covariates in
# ../01_protocol/pico.yaml, or from MR_COVARIATES. Configuration (environment):
#   MR_COVARIATES  "name[:continuous|categorical[:per]]" separated by ";",
#                  e.g. "hr_pos:continuous:10;china_only:categorical" (categorical = two levels)
#   MR_PROTOCOL    protocol path (default ../01_protocol/pico.yaml)
#   MR_MIN_K       trials needed in the network (default 10)
#   MR_MIN_INFORMATIVE  trials with the reference arm needed (default 3)
#   NMA_REF_TREAT  reference node (default: most connected node)
#   NMA_MEASURE    OR | RR | HR | MD | SMD, contrast input only
#   NMA_PRIOR      unif2 (default) | hn05: heterogeneity prior, ratio measures, as in nma_15
#   MR_ITER        iterations per chain (default 20000; rerun once at 5x if not converged:
#                  R-hat < 1.05 and effective sample size >= 400 for every parameter)
#   NMA_SEED       RNG seed (default 20260101)
# Outputs: tables/meta_regression_<tag>.csv, tables/meta_regression_<tag>_effects.csv,
#          figures/meta_regression_<tag>_<covariate>.png,
#          manuscript_snippets/meta_regression_<tag>_{methods,results}.md
# Guide: ma-meta-analysis/references/meta-regression.md
# =============================================================================
suppressPackageStartupMessages({ library(gemtc); library(coda); library(ggplot2) })
env <- function(k, d) { v <- Sys.getenv(k); if (nzchar(v)) v else d }
args    <- commandArgs(trailingOnly = TRUE)
infile  <- if (length(args) >= 1) args[1] else "../05_extraction/nma_input.csv"
tag     <- if (length(args) >= 2) args[2] else "main"
covfile <- if (length(args) >= 3) args[3] else "../05_extraction/study_covariates.csv"
if (length(args) >= 3 && !file.exists(covfile)) stop("Covariate file not found: ", covfile)
MIN_K   <- as.numeric(env("MR_MIN_K", "10"))
MIN_INF <- as.numeric(env("MR_MIN_INFORMATIVE", "3"))
ITER    <- as.integer(env("MR_ITER", "20000"))
PRIOR   <- env("NMA_PRIOR", "unif2")
if (!PRIOR %in% c("unif2", "hn05")) stop("NMA_PRIOR must be unif2 or hn05")
set.seed(as.integer(env("NMA_SEED", "20260101")))
for (dd in c("tables", "figures", "manuscript_snippets")) dir.create(dd, showWarnings = FALSE)
here <- dirname(normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)[1])))
helper <- file.path(here, "nma_parallel_chains.R")
if (!file.exists(helper)) stop("Copy nma_parallel_chains.R next to this script")   # also gives every chain a seed
source(helper)

# --- planned covariates (keep identical in ma-meta-analysis/assets/r/12_meta_regression.R) ----------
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
if (!all(c("study", "treatment") %in% names(d)) || anyDuplicated(d[c("study", "treatment")])) {
  stop(infile, ": expected one row per study/treatment arm")
}
d <- add_covariates(d, covs)
fmt_in <- if (all(c("event", "n") %in% names(d))) "binary" else if (all(c("mean", "sd", "n") %in% names(d))) "continuous" else
  if (all(c("diff", "std.err") %in% names(d))) "contrast" else stop(infile, ": needs event,n or mean,sd,n or diff,std.err")
SM <- switch(fmt_in, binary = "OR", continuous = "MD", toupper(env("NMA_MEASURE", "")))
if (!SM %in% c("OR", "RR", "HR", "MD", "SMD")) stop("Contrast input: set NMA_MEASURE to OR, RR, HR, MD or SMD")
RATIO <- SM %in% c("OR", "RR", "HR")
tr <- function(x) if (RATIO) exp(x) else x
used <- switch(fmt_in, binary = d[c("event", "n")], continuous = d[c("mean", "sd", "n")], contrast = NULL)
if (!is.null(used) && (!all(vapply(used, is.numeric, TRUE)) || anyNA(used))) stop(infile, ": missing or non-numeric arm data")
trts <- unique(as.character(d$treatment))
ref <- env("NMA_REF_TREAT", "")
if (!nzchar(ref)) {                                # most connected node; ties: more trials, then name
  partners <- vapply(trts, function(t) length(setdiff(unique(d$treatment[d$study %in% d$study[d$treatment == t]]), t)), 1)
  trials   <- vapply(trts, function(t) sum(d$treatment == t), 1)
  ref <- trts[order(-partners, -trials, trts)][1]
}
if (!ref %in% trts) stop("Reference treatment not in the data: ", ref)
id <- setNames(paste0("T", seq_along(trts)), trts)   # gemtc accepts only [A-Za-z0-9_] identifiers

# --- data and models ----------------------------------------------------------
network_for <- function(z, x) {
  s <- unique(as.character(z$study)); sid <- setNames(paste0("S", seq_along(s)), s)
  a <- data.frame(study = unname(sid[as.character(z$study)]), treatment = unname(id[as.character(z$treatment)]))
  a <- switch(fmt_in, binary = cbind(a, responders = z$event, sampleSize = z$n),
              continuous = cbind(a, mean = z$mean, std.dev = z$sd, sampleSize = z$n),
              contrast = cbind(a, diff = z$diff, std.err = z$std.err))
  st <- data.frame(study = unname(sid), x = unname(x[s]))
  if (fmt_in == "contrast") mtc.network(data.re = a, studies = st) else mtc.network(data.ab = a, studies = st)
}
connected <- function(z) {
  seen <- z$treatment[1]
  repeat { nxt <- unique(z$treatment[z$study %in% z$study[z$treatment %in% seen]]); if (length(nxt) == length(seen)) break; seen <- nxt }
  length(seen) == length(unique(z$treatment))
}
# Convergence, as in nma_15: R-hat < 1.05 [brooks1998] and an effective sample size of at least 400
# [vehtari2021] for every parameter (pipeline settings). Only R-hat used to be checked, and a slope
# from chains worth 193 independent draws was reported as "fitted".
max_rhat <- function(f) max(gelman.diag(f$samples, autoburnin = FALSE, multivariate = FALSE)$psrf[, 1], na.rm = TRUE)
min_ess  <- function(f) min(effectiveSize(f$samples))
converged <- function(f) isTRUE(max_rhat(f) < 1.05 && min_ess(f) >= 400)
fit <- function(net, regressor = NULL) {
  a <- list(net, linearModel = "random", n.chain = 4)
  if (fmt_in == "binary") a <- c(a, list(likelihood = "binom", link = "logit"))
  if (fmt_in != "binary") a <- c(a, list(likelihood = "normal", link = "identity"))
  if (RATIO) a$hy.prior <- if (PRIOR == "hn05") mtc.hy.prior("std.dev", "dhnorm", 0, 4) else mtc.hy.prior("std.dev", "dunif", 0, 2)
  if (!is.null(regressor)) a <- c(a, list(type = "regression", regressor = regressor))
  f <- NULL
  for (it in ITER * c(1, 5)) {                     # one longer run if the chains have not mixed
    f <- mtc_run_par(do.call(mtc.model, a), n.adapt = 5000, n.iter = it, thin = max(1, it %/% 5000))
    if (converged(f)) break
  }
  f
}
q3 <- function(x) unname(quantile(x, c(.5, .025, .975)))
row <- function(cv, type, status, reason = "", ...) {
  r <- data.frame(covariate = cv$name, type = type, status = status, reason = reason, term = "", per = cv$per, reference = ref,
                  k = NA, k_missing = NA, k_informative = NA, estimate = NA, lo = NA, hi = NA, p_positive = NA,
                  sd_unadjusted = NA, sd_residual = NA, dic_unadjusted = NA, dic_adjusted = NA, rhat_max = NA, ess_min = NA)
  x <- list(...); for (n in names(x)) r[[n]] <- x[[n]]
  r
}
effects <- list(); base <- list()

fit_one <- function(cv) {
  if (!cv$name %in% names(d)) return(row(cv, cv$type, "missing_column", "covariate was not extracted"))
  v <- d[[cv$name]]
  if (is.character(v)) v[!nzchar(trimws(v))] <- NA
  type <- if (nzchar(cv$type)) cv$type else if (is.numeric(v)) "continuous" else "categorical"
  if (type == "continuous" && !is.numeric(v)) return(row(cv, type, "failed", "planned as continuous but holds non-numeric values"))
  s <- as.character(d$study)
  if (any(tapply(as.character(v), s, function(z) length(unique(z))) > 1)) return(row(cv, type, "failed", "value differs between arms of a trial; the covariate must be study level"))
  v <- v[!duplicated(s)]; names(v) <- unique(s)
  km <- sum(is.na(v)); v <- v[!is.na(v)]; k <- length(v)
  z <- d[s %in% names(v), ]
  if (length(unique(v)) < 2) return(row(cv, type, "no_variation", "same value in every trial", k = k, k_missing = km))
  if (type == "categorical") {
    lv <- sort(unique(as.character(v)))
    if (length(lv) > 2) return(row(cv, type, "failed", "more than two levels; recode as two-level covariates", k = k, k_missing = km))
    x <- setNames(as.numeric(as.character(v) == lv[2]), names(v)); per <- 1; term <- sprintf("%s vs %s", lv[2], lv[1])
  } else { x <- v; per <- cv$per; term <- sprintf("per %g increase", per) }
  if (k < MIN_K) return(row(cv, type, "too_few_studies", sprintf("%d trials with data; %g needed", k, MIN_K), k = k, k_missing = km))
  if (!connected(z)) return(row(cv, type, "disconnected", "trials reporting the covariate do not form a connected network", k = k, k_missing = km))
  inf <- x[unique(as.character(z$study[z$treatment == ref]))]; ki <- length(inf)
  if (ki < MIN_INF) return(row(cv, type, "too_few_studies",
    sprintf("%d trials with the reference arm (%s) report it; %g needed", ki, ref, MIN_INF), k = k, k_missing = km, k_informative = ki))
  if (length(unique(inf)) < 2) return(row(cv, type, "no_variation",
    sprintf("same value in every trial with the reference arm (%s)", ref), k = k, k_missing = km, k_informative = ki))
  m <- tryCatch({
    net <- network_for(z, x)
    key <- paste(sort(names(v)), collapse = "|")
    if (is.null(base[[key]])) base[[key]] <<- fit(net)      # unadjusted model on the same trials
    list(m0 = base[[key]], m1 = fit(net, list(coefficient = "shared", variable = "x", control = unname(id[ref]))))
  }, error = function(e) conditionMessage(e))
  if (is.character(m)) return(row(cv, type, "failed", m, k = k, k_missing = km, k_informative = ki))
  S <- as.matrix(m$m1$samples)
  B <- S[, "B"] / m$m1$model$regressor$scale * per          # gemtc fits the covariate centred and scaled
  rhat <- max(max_rhat(m$m0), max_rhat(m$m1)); ess <- min(min_ess(m$m0), min_ess(m$m1))
  if (!converged(m$m0) || !converged(m$m1)) return(row(cv, type, "failed",
    sprintf("did not converge (R-hat %.2f, effective sample size %.0f; needed: below 1.05 and at least 400); raise MR_ITER", rhat, ess),
    k = k, k_missing = km, k_informative = ki, rhat_max = rhat, ess_min = ess))
  # effects vs the reference across the covariate range seen in trials with the reference arm
  at <- if (type == "categorical") 0:1 else seq(min(inf), max(inf), length.out = 9)
  others <- setdiff(unique(as.character(z$treatment)), ref)
  ef <- do.call(rbind, lapply(at, function(a) do.call(rbind, lapply(others, function(t) {
    q <- tr(q3(as.matrix(relative.effect(m$m1, t1 = id[[ref]], t2 = id[[t]], covariate = a, preserve.extra = FALSE)$samples)[, 1]))
    data.frame(covariate = cv$name, value = if (type == "categorical") lv[a + 1] else a, treatment = t, reference = ref,
               estimate = q[1], lo = q[2], hi = q[3])
  }))))
  effects[[cv$name]] <<- ef
  g <- ggplot(ef, if (type == "categorical") aes(value, estimate, ymin = lo, ymax = hi) else aes(as.numeric(value), estimate, ymin = lo, ymax = hi)) +
    geom_hline(yintercept = if (RATIO) 1 else 0, linetype = 2, colour = "grey50") +
    facet_wrap(~ treatment, ncol = 3) + labs(x = cv$name, y = sprintf("%s vs %s (95%% CrI)", SM, ref)) + theme_bw(base_size = 11)
  g <- g + if (type == "categorical") geom_pointrange() else list(geom_ribbon(alpha = 0.2), geom_line())
  if (RATIO) g <- g + scale_y_log10()
  nr <- ceiling(length(others) / 3)
  ggsave(sprintf("figures/meta_regression_%s_%s.png", tag, slug(cv$name)), g, width = 8, height = 1.2 + 2 * nr, dpi = 300)
  e <- tr(q3(B)); sdq <- function(f) median(as.matrix(f$samples)[, "sd.d"])
  row(cv, type, "fitted", term = term, per = per, k = k, k_missing = km, k_informative = ki, estimate = e[1], lo = e[2], hi = e[3],
      p_positive = mean(B > 0), sd_unadjusted = sdq(m$m0), sd_residual = sdq(m$m1),
      dic_unadjusted = m$m0$deviance$DIC, dic_adjusted = m$m1$deviance$DIC, rhat_max = rhat, ess_min = ess)
}
out <- do.call(rbind, lapply(covs, fit_one))
write.csv(out, sprintf("tables/meta_regression_%s.csv", tag), row.names = FALSE, na = "")
if (length(effects)) write.csv(do.call(rbind, effects), sprintf("tables/meta_regression_%s_effects.csv", tag), row.names = FALSE)

# --- manuscript snippets ------------------------------------------------------
f2 <- function(x) formatC(x, format = "f", digits = 2)
ok <- out[out$status == "fitted", ]; not <- out[out$status != "fitted", ]
writeLines(sprintf(paste0(
  "We explored study-level effect modifiers with univariable Bayesian random-effects network meta-regression for %s. ",
  "The model assumed one shared interaction coefficient for every treatment versus %s, so only trials with a %s arm informed it. ",
  "We compared the between-trial standard deviation and the deviance information criterion with those of the unadjusted model fitted to the same trials. ",
  "These are between-trial associations and are open to ecological bias. Analyses used gemtc version %s and JAGS version %s."),
  paste(out$covariate, collapse = ", "), ref, ref, packageVersion("gemtc"), rjags::jags.version()),
  sprintf("manuscript_snippets/meta_regression_%s_methods.md", tag))
res <- c(if (nrow(ok)) vapply(seq_len(nrow(ok)), function(i) { r <- ok[i, ]
  sprintf("For %s (%s; %d trials, %d with a %s arm), the %s was %s (95%% credible interval %s to %s); the between-trial standard deviation was %s without and %s with the covariate, and the deviance information criterion %s and %s.",
          r$covariate, r$term, r$k, r$k_informative, ref, if (RATIO) paste("ratio of", c(OR = "odds ratios", RR = "risk ratios", HR = "hazard ratios")[[SM]]) else "difference in effect",
          f2(r$estimate), f2(r$lo), f2(r$hi), f2(r$sd_unadjusted), f2(r$sd_residual),
          formatC(r$dic_unadjusted, format = "f", digits = 1), formatC(r$dic_adjusted, format = "f", digits = 1)) }, ""),
  if (nrow(not)) sprintf("Network meta-regression on %s was planned but not possible (%s).", not$covariate, not$reason))
writeLines(paste(res, collapse = " "), sprintf("manuscript_snippets/meta_regression_%s_results.md", tag))
print(out[c("covariate", "status", "term", "k", "k_informative", "estimate", "lo", "hi", "reason")], digits = 3)
bad <- out$covariate[out$status %in% c("missing_column", "failed")]
if (length(bad)) {    # after everything is written: a covariate that was not analysed is not a finished run
  message("ACTION NEEDED, Stage 06 will not pass: ", paste(unique(bad), collapse = ", "))
  quit(status = 1)
}
