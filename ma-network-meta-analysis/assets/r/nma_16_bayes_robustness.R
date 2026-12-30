# =============================================================================
# nma_16_bayes_robustness.R — current-practice additions to the arm-level Bayesian NMA
# =============================================================================
# Run after nma_15_bayes_armlevel.R (main). Reads the saved main fit and adds what
# recent methods guidance expects (ma-network-meta-analysis/references/nma-sota-methods.md):
#   1. 95% prediction intervals (PrI) for every contrast vs the reference and for chosen pairs
#      (random-effects fit only: empty for a fixed-effect fit)
#   2. median rank with 95% CrI (not only SUCRA / P(best))
#   3. absolute effects per 1000 from a baseline risk (pooled reference arms, taken as fixed:
#      the interval covers the relative effect only, and the table says so)
#   4. GRADE minimally contextualised classification against the reference (null threshold)
#   5. unrelated mean effects (UME) model: DIC / residual deviance vs the consistency model,
#      and the list of contrasts whose inconsistency cannot be assessed (no independent loop)
#   6. empirical heterogeneity priors (Turner 2015 and 2012) as additional sensitivity models,
#      written in the same table format as the nma_15 runs (tags turner15, turner12)
#
# Usage (from 06_analysis/):  Rscript nma_16_bayes_robustness.R [infile] [tag=main]
# Reference and direction: taken from the saved fit (what nma_15 was run with). NMA_REF_TREAT or
#   NMA_SMALL_VALUES set to something else is a deliberate override: it is used, announced, and
#   recorded in tables/bayes_robustness_run_<tag>.csv next to the primary analysis' value.
#   The same file records whether the UME model and each empirical-prior model ran; if one failed,
#   the script ends with an error after writing the other outputs.
# Convergence: a saved fit that did not converge is refused. The UME and empirical-prior models
#   are fitted with the chain lengths of nma_15 (NMA_ADAPT, NMA_ITER, NMA_THIN; 5000, 50000, 10)
#   and held to the same criteria (R-hat < 1.05, effective sample size >= 400: pipeline settings);
#   one that misses them gets a diagnostics file and a NOT CONVERGED record, no result table,
#   and the script ends with an error.
# infile must be the file the saved fit was fitted to: the baseline risk and the number of data
#   points come from the fitted data, and a different file stops the script.
# Environment: NMA_LABELS (as nma_15), NMA_SEED,
#   NMA_PAIRS       extra contrasts for PrI, "A:B,C:D" (A vs B), default none
#   NMA_TURNER      "yes" (default) to fit the empirical-prior models; "no" to skip
#   NMA_TURNER15    "mu,sigma" of log(tau^2) for the Turner 2015 category (default -2.29,1.58:
#                   signs/symptoms reflecting continuation/end of condition, pharma vs pharma)
#   NMA_TURNER12    "outcome,comparison" for gemtc::mtc.hy.empirical.lor (default semi-objective,pharma-pharma)
# State in the protocol which prior is primary BEFORE fitting; if chosen afterwards, report it as post hoc.
# =============================================================================
suppressPackageStartupMessages({ library(gemtc); library(coda); library(dplyr); library(readr) })
args <- commandArgs(trailingOnly = TRUE)
infile <- if (length(args) >= 1) args[1] else "../05_extraction/nma_input.csv"
tag    <- if (length(args) >= 2) args[2] else "main"
# Reproducible MCMC. rjags seeds each chain from the clock unless the inits carry .RNG.seed,
# so set.seed() alone never made gemtc / pcnetmeta fits repeatable. Give every chain a seed
# drawn from R's RNG (inits that already set one are kept); NMA_SEED then fixes every fit,
# serial or parallel.
if (requireNamespace("rjags", quietly = TRUE)) invisible(suppressMessages(trace(
  "jags.model", where = asNamespace("rjags"), print = FALSE, tracer = quote({
    nc <- if (is.numeric(n.chains)) n.chains else 1L
    base_inits <- if (is.function(inits)) lapply(seq_len(nc), function(i) inits())
                  else if (is.list(inits) && length(inits) && is.list(inits[[1]])) inits
                  else if (is.list(inits) && length(inits)) rep(list(inits), nc) else rep(list(list()), nc)
    inits <- lapply(seq_len(nc), function(i) {
      x <- base_inits[[i]]
      if (is.null(x[[".RNG.seed"]])) {
        x[[".RNG.name"]] <- "base::Mersenne-Twister"
        x[[".RNG.seed"]] <- sample.int(.Machine$integer.max, 1)
      }
      x
    })
  }))))
set.seed(as.integer(Sys.getenv("NMA_SEED", "20260101")))
dir.create("tables", showWarnings = FALSE)

fit <- readRDS(sprintf("bayes_fit_%s.rds", tag)); res <- fit$res; net <- fit$net
map_orig <- function(x) {
  x <- as.character(x)
  if (!is.null(fit$id_map) && isTRUE(fit$id_map$changed)) unname(fit$id_map$to_orig[x]) else x
}
map_safe <- function(x) {
  x <- as.character(x)
  if (!is.null(fit$id_map) && isTRUE(fit$id_map$changed)) unname(fit$id_map$to_safe[x]) else x
}
# Convergence of a set of chains, by the criteria of nma_15 [brooks1998; vehtari2021]: R-hat < 1.05
# and effective sample size >= 400 for every monitored parameter (pipeline settings).
convergence <- function(samples) {
  gd <- gelman.diag(samples, autoburnin = FALSE, multivariate = FALSE)$psrf
  tab <- data.frame(parameter = rownames(gd), rhat = gd[, 1], ess = unname(effectiveSize(samples)[rownames(gd)]))
  list(ok = all(is.finite(tab$rhat) & tab$rhat < 1.05) && all(is.finite(tab$ess) & tab$ess >= 400), table = tab,
       text = sprintf("max R-hat %.3f, min effective sample size %.0f; needed: R-hat < 1.05 and effective sample size >= 400",
                      max(tab$rhat, na.rm = TRUE), min(tab$ess, na.rm = TRUE)))
}
# Every table below is a summary of the saved draws. Before, a fit that nma_15 had flagged
# (R-hat 1.31) was summarised into prediction intervals, ranks, absolute effects and GRADE
# categories all the same, and the script printed "robustness outputs written".
main_conv <- convergence(res$samples)
if (!main_conv$ok) {
  stop("bayes_fit_", tag, ".rds did not converge (", main_conv$text, "). Nothing is written from it: ",
       "re-run nma_15_bayes_armlevel.R with a larger NMA_ITER / NMA_ADAPT first.", call. = FALSE)
}
d0 <- read_csv(infile, show_col_types = FALSE)
# The baseline risk (absolute effects) and the number of data points (UME table) describe the data
# the model was fitted to. They were read from infile, whose default is the main input: called with
# a sensitivity tag and the main file, the script gave 25 data points for a model fitted to 16 arms
# and a baseline risk from trials that were not in the model.
fitted_arms <- data.frame(study = as.character(net$data.ab$study), treatment = map_orig(net$data.ab$treatment),
                          event = as.numeric(net$data.ab$responders), n = as.numeric(net$data.ab$sampleSize))
arm_key <- function(z) sort(paste(z$study, z$treatment, z$event, z$n, sep = "\r"))
if (!all(c("study", "treatment", "event", "n") %in% names(d0)) ||
    !identical(arm_key(fitted_arms), arm_key(data.frame(study = as.character(d0$study), treatment = as.character(d0$treatment),
                                                         event = as.numeric(d0$event), n = as.numeric(d0$n))))) {
  stop(infile, " is not the data bayes_fit_", tag, ".rds was fitted to (", nrow(fitted_arms), " arms in the fit, ", nrow(d0),
       " rows in the file, or different counts). Pass the input file of that run: Rscript nma_16_bayes_robustness.R <infile> ", tag, call. = FALSE)
}
trts <- map_orig(net$treatments$id)
lab <- setNames(trts, trts)
lf <- Sys.getenv("NMA_LABELS", "")
if (nzchar(lf) && file.exists(lf)) { L <- read_csv(lf, show_col_types = FALSE); hit <- L$treatment %in% trts; lab[L$treatment[hit]] <- L$label[hit] }
# Reference treatment and direction of benefit. These define the estimand of every table below,
# so they come from the primary analysis: the run record nma_15 saves in the fit, or, for a fit
# saved before that record existed, the "Reference:" line of its summary. Before, the default was
# the first treatment in alphabetical order and "undesirable", whatever nma_15 had used.
saved <- if (is.null(fit$meta)) list() else fit$meta
sum_file <- sprintf("bayes_summary_%s.txt", tag)
if (file.exists(sum_file)) {
  sum_lines <- readLines(sum_file, warn = FALSE)
  from_summary <- function(key) {
    hit <- grep(paste0("^", key, ": "), sum_lines, value = TRUE)
    if (length(hit)) trimws(sub(paste0("^", key, ": "), "", hit[1])) else NULL
  }
  if (is.null(saved$reference))    saved$reference    <- from_summary("Reference")
  if (is.null(saved$small_values)) saved$small_values <- from_summary("Small values")
}
RUN <- list()
setting <- function(what, env_name, primary, choices) {
  asked <- Sys.getenv(env_name, "")
  if (!nzchar(asked) && is.null(primary))
    stop("The saved fit does not record its ", what, " (it was saved by an older nma_15). Set ", env_name,
         " to the value the primary analysis used, or re-run nma_15_bayes_armlevel.R.", call. = FALSE)
  value <- if (nzchar(asked)) asked else primary
  if (!value %in% choices) stop(what, " '", value, "' is not one of: ", paste(choices, collapse = ", "), call. = FALSE)
  source <- if (!nzchar(asked)) "saved fit" else if (is.null(primary)) paste(env_name, "(not recorded in the saved fit)")
            else if (asked == primary) "saved fit (same as the environment variable)" else paste("OVERRIDE by", env_name)
  if (startsWith(source, "OVERRIDE"))
    message("NOTE: ", what, " '", value, "' overrides the primary analysis' '", primary,
            "'. These tables do not describe the primary estimand; recorded in tables/bayes_robustness_run_", tag, ".csv")
  RUN[[what]] <<- value; RUN[[paste(what, "source")]] <<- source
  RUN[[paste("primary", what)]] <<- if (is.null(primary)) "not recorded" else primary
  value
}
REF <- setting("reference", "NMA_REF_TREAT", saved$reference, trts)
REF_SAFE <- map_safe(REF)
SMALL <- setting("small_values", "NMA_SMALL_VALUES", saved$small_values, c("undesirable", "desirable"))
DIRN <- if (SMALL == "desirable") -1 else 1
q3 <- function(x) quantile(x, c(.5, .025, .975), names = FALSE)

# --- posterior draws of every contrast vs REF (log OR), and of tau ------------------
rel <- relative.effect(res, t1 = REF_SAFE, preserve.extra = FALSE)
S <- as.matrix(rel$samples)
pref <- paste0("d.", REF_SAFE, ".")
S <- S[, startsWith(colnames(S), pref), drop = FALSE]
colnames(S) <- map_orig(substring(colnames(S), nchar(pref) + 1L))
tau <- if (res$model$linearModel == "random") as.matrix(res$samples)[, "sd.d"] else rep(0, nrow(S))
pred <- function(x) x + rnorm(length(x), 0, tau)   # predictive draw for a new trial

# 1. prediction intervals vs REF and for chosen pairs (plus optional MID probabilities) -
MID_STR <- Sys.getenv("NMA_MID", "")
MID_OR  <- if (nzchar(MID_STR)) suppressWarnings(as.numeric(MID_STR)) else NA_real_
row_of <- function(name, x, comp) {
  # A prediction interval needs a between-trial SD. A fixed-effect fit has none: the columns
  # used to repeat the credible interval under the name "PrI". They are now empty.
  a <- q3(exp(x)); p <- if (res$model$linearModel == "random") q3(exp(pred(x))) else rep(NA_real_, 3)
  out <- data.frame(contrast = name, comparator = comp, OR = a[1], CrI_lo = a[2], CrI_hi = a[3], PrI_lo = p[2], PrI_hi = p[3])
  if (!is.na(MID_OR) && MID_OR > 0) {
    out$P_benefit <- mean(DIRN * x > 0)
    out$P_mid     <- mean(DIRN * x > DIRN * log(MID_OR))
    out$MID       <- MID_OR
  }
  out
}
pi_tab <- bind_rows(lapply(colnames(S), function(t) row_of(lab[t], S[, t], lab[REF])))
pairs <- strsplit(strsplit(Sys.getenv("NMA_PAIRS", ""), ",")[[1]], ":")
getd <- function(t) if (t == REF) rep(0, nrow(S)) else S[, t]
for (pr in pairs) if (length(pr) == 2 && all(pr %in% trts))
  pi_tab <- bind_rows(pi_tab, row_of(lab[pr[1]], getd(pr[1]) - getd(pr[2]), lab[pr[2]]))
write_csv(pi_tab, sprintf("tables/bayes_prediction_%s.csv", tag))
if (res$model$linearModel != "random") message("Fixed-effect fit: no prediction interval exists; PrI_lo and PrI_hi are empty in tables/bayes_prediction_", tag, ".csv")

# 2. median rank with 95% CrI ---------------------------------------------------------
D <- cbind(0, S); colnames(D)[1] <- REF
rk <- t(apply(DIRN * D, 1, function(v) rank(-v, ties.method = "random")))
rank_tab <- data.frame(treatment = colnames(D), label = lab[colnames(D)],
                       median_rank = apply(rk, 2, median),
                       rank_lo = apply(rk, 2, quantile, .025), rank_hi = apply(rk, 2, quantile, .975)) |>
  arrange(median_rank)
write_csv(rank_tab, sprintf("tables/bayes_rank_ci_%s.csv", tag))

# 3. absolute effects per 1000 (baseline = pooled reference arms, logit scale) -------------
# The relative effect is applied to one baseline risk, as in a summary-of-findings table
# [guyatt2013sof]: the events over the participants of the fitted trials' reference arms, taken as
# a fixed number. The interval is therefore the uncertainty of the relative effect only. It is not
# the baseline model of [dias2013baseline] (a separate synthesis of the reference arms whose
# predictive distribution carries the variation in baseline risk between trials). The table says
# so in baseline_note; it used to give the interval with no word on what it left out.
ra <- d0 |> filter(treatment == REF)
base_logit <- if (nrow(ra)) qlogis(sum(ra$event) / sum(ra$n)) else NA
abs_tab <- if (is.na(base_logit)) NULL else bind_rows(lapply(colnames(D), function(t) {
  p <- plogis(base_logit + D[, t]); r <- q3(1000 * (p - plogis(base_logit)))
  data.frame(treatment = t, label = lab[t], risk_per_1000 = round(1000 * median(p)),
             diff_per_1000 = round(r[1]), diff_lo = round(r[2]), diff_hi = round(r[3]))
}))
if (!is.null(abs_tab)) {
  abs_tab$baseline_per_1000 <- round(1000 * plogis(base_logit))
  abs_tab$baseline_note <- sprintf(paste0("baseline risk: %g events in %g participants, pooled over the %d reference arm(s) (%s) of the fitted trials, ",
    "taken as fixed; diff_lo and diff_hi show the uncertainty of the relative effect only"), sum(ra$event), sum(ra$n), nrow(ra), REF)
  write_csv(abs_tab, sprintf("tables/bayes_absolute_%s.csv", tag))
}

# 4. GRADE minimally contextualised classification vs REF (null as threshold) ----------
#    Category 1 = more effective than REF (CrI excludes null in the favourable direction),
#    category 2 = not convincingly different from REF, category 3 = less effective than REF.
#    Certainty must be attached from GRADE/CINeMA before the categories are reported.
cls <- pi_tab[pi_tab$comparator == lab[REF], ] |>
  mutate(category = ifelse(DIRN * log(CrI_lo) > 0 & DIRN * log(CrI_hi) > 0, "More effective than reference",
                    ifelse(DIRN * log(CrI_lo) < 0 & DIRN * log(CrI_hi) < 0, "Less effective than reference",
                           "Not convincingly different from reference")))
write_csv(cls |> select(contrast, OR, CrI_lo, CrI_hi, category), sprintf("tables/bayes_grade_categories_%s.csv", tag))

# 5. UME model and contrasts without an independent loop ----------------------------------
# The UME model and the two empirical-prior models are independent fits: on Unix they run
# in parallel (one forked process each, each with its own fixed seed, so reproducible).
# NMA_PARALLEL=no, or Windows, fits them one after another as before.
SEED <- as.integer(Sys.getenv("NMA_SEED", "20260101"))
hy <- res$model$hy.prior
int_env <- function(k, d) { v <- suppressWarnings(as.integer(Sys.getenv(k, d))); if (is.na(v) || v < 1) stop(k, " must be a positive integer", call. = FALSE); v }
N_ADAPT <- int_env("NMA_ADAPT", "5000"); N_ITER <- int_env("NMA_ITER", "50000"); N_THIN <- int_env("NMA_THIN", "10")
jobs <- list(ume = function() mtc.run(mtc.model(net, likelihood = "binom", link = "logit", type = "ume",
                                                linearModel = res$model$linearModel, n.chain = 4, hy.prior = hy),
                                      n.adapt = N_ADAPT, n.iter = N_ITER, thin = N_THIN))
if (tolower(Sys.getenv("NMA_TURNER", "yes")) == "yes" && res$model$linearModel == "random") {
  t15 <- as.numeric(strsplit(Sys.getenv("NMA_TURNER15", "-2.29,1.58"), ",")[[1]])
  t12 <- strsplit(Sys.getenv("NMA_TURNER12", "semi-objective,pharma-pharma"), ",")[[1]]
  pri <- list(turner15 = mtc.hy.prior("var", "dlnorm", t15[1], 1 / t15[2]^2),   # dlnorm takes a precision
              turner12 = mtc.hy.empirical.lor(t12[1], t12[2]))
  for (nm in names(pri)) local({
    p <- pri[[nm]]
    jobs[[nm]] <<- function() mtc.run(mtc.model(net, likelihood = "binom", link = "logit", linearModel = "random",
                                                n.chain = 4, hy.prior = p), n.adapt = N_ADAPT, n.iter = N_ITER, thin = N_THIN)
  })
}
# A fit that fails is kept as its error, so the reason can be recorded (it used to become NULL:
# the UME row was written as NA and nothing said why).
run_job <- function(k) { set.seed(SEED + k); tryCatch(jobs[[k]](), error = function(e) e) }
par_ok <- .Platform$OS.type == "unix" && tolower(Sys.getenv("NMA_PARALLEL", "yes")) != "no"
fits <- if (par_ok) {
  parallel::mclapply(seq_along(jobs), run_job, mc.cores = length(jobs), mc.set.seed = FALSE)
} else {
  lapply(seq_along(jobs), run_job)
}
names(fits) <- names(jobs)
# mclapply returns a try-error (or NULL) for a child process that died
why_failed <- function(f) {
  if (inherits(f, "mtc.result")) return(NA_character_)
  gsub("\\s+", " ", if (inherits(f, "condition")) conditionMessage(f) else if (is.null(f)) "no result returned" else paste(as.character(f), collapse = " "))
}
fit_error <- vapply(fits, why_failed, "")
fits[!is.na(fit_error)] <- list(NULL)
# A model that ran is not yet a result: its chains are held to the criteria of the primary fit.
# Before, the UME deviance and the empirical-prior tables (same format as the primary tables) were
# written whatever the chains looked like; the only trace was a PSRF inside bayes_tau_<tag>.txt.
not_conv <- setNames(rep(NA_character_, length(fits)), names(fits))
for (nm in names(fits)) if (!is.null(fits[[nm]])) {
  cv <- convergence(fits[[nm]]$samples)
  write_csv(cv$table, sprintf("tables/bayes_diagnostics_%s.csv", if (nm == "ume") paste0("ume_", tag) else nm))
  if (!cv$ok) { not_conv[[nm]] <- cv$text; fits[nm] <- list(NULL) }
}
for (nm in names(fits)) {
  RUN[[paste(nm, "model")]] <- if (!is.na(fit_error[[nm]])) paste("FAILED:", fit_error[[nm]])
                               else if (!is.na(not_conv[[nm]])) paste("NOT CONVERGED:", not_conv[[nm]]) else "ok"
}
ume <- fits$ume
dev <- function(r) c(Dbar = unname(r$deviance$Dbar), pD = unname(r$deviance$pD), DIC = unname(r$deviance$DIC))
inc <- data.frame(model = c("consistency", "UME"),
                  rbind(dev(res), if (!is.null(ume)) dev(ume) else c(NA, NA, NA)),
                  data_points = nrow(fitted_arms),
                  status = c("ok", RUN[["ume model"]]))
# comparisons that node-splitting can test; every other comparison involving a node reached only
# through one trial (degree-1 in the trial graph) cannot be checked for inconsistency
splittable <- mtc.nodesplit.comparisons(net)
by_trial <- split(map_orig(net$data.ab$treatment), net$data.ab$study)
ntrials <- sapply(trts, function(t) sum(sapply(by_trial, function(s) t %in% s)))
spur <- names(ntrials)[ntrials == 1]
attr_txt <- sprintf("splittable: %s | nodes informed by a single trial (inconsistency not assessable): %s",
                    paste(sprintf("%s vs %s", lab[map_orig(splittable$t1)], lab[map_orig(splittable$t2)]), collapse = "; "),
                    paste(lab[spur], collapse = ", "))
write_csv(inc, sprintf("tables/bayes_ume_%s.csv", tag))
writeLines(attr_txt, sprintf("tables/bayes_inconsistency_scope_%s.txt", tag))

# 6. empirical heterogeneity priors as sensitivity models -------------------------------
write_run <- function(r, newtag) {
  s <- summary(relative.effect(r, t1 = REF_SAFE, preserve.extra = FALSE))$summaries$quantiles
  pref <- paste0("d.", REF_SAFE, ".")
  fx <- data.frame(param = rownames(s), lo = s[, "2.5%"], md = s[, "50%"], hi = s[, "97.5%"]) |>
    filter(startsWith(param, pref)) |>
    mutate(treatment = map_orig(substring(param, nchar(pref) + 1L)), OR = exp(md), OR_lo = exp(lo), OR_hi = exp(hi))
  rp <- rank.probability(r, preferredDirection = DIRN)
  sucra <- apply(rp, 1, function(p) { k <- length(p); sum(cumsum(p)[-k]) / (k - 1) })
  rkk <- data.frame(treatment = map_orig(rownames(rp)), SUCRA = round(sucra, 3), P_best = round(rp[, 1], 3))
  write_csv(left_join(fx, rkk, by = "treatment") |> select(treatment, OR, OR_lo, OR_hi, SUCRA, P_best),
            sprintf("tables/bayes_or_vs_ref_%s.csv", newtag))
  write_csv(rkk, sprintf("tables/bayes_sucra_%s.csv", newtag))
  tq <- q3(as.matrix(r$samples)[, "sd.d"])
  writeLines(sprintf("tau median %.3f (95%% CrI %.3f to %.3f); PSRF %.3f", tq[1], tq[2], tq[3], gelman.diag(r$samples)$mpsrf),
             sprintf("tables/bayes_tau_%s.txt", newtag))
  # Saved like the nma_15 fits, so a script that reads bayes_fit_<tag>.rds for every model
  # (contrasts between two non-reference treatments) finds the empirical-prior models too.
  saveRDS(list(res = r, net = net, id_map = fit$id_map, meta = utils::modifyList(as.list(fit$meta), list(prior = newtag))),
          sprintf("bayes_fit_%s.rds", newtag))
}
for (nm in setdiff(names(fits), "ume")) {
  if (!is.null(fits[[nm]])) write_run(fits[[nm]], nm) else {
    # no table of an earlier run may stand in for a model that failed or did not converge this time
    old <- c(sprintf("tables/bayes_%s_%s.csv", c("or_vs_ref", "sucra"), nm), sprintf("tables/bayes_tau_%s.txt", nm),
             sprintf("bayes_fit_%s.rds", nm))
    file.remove(old[file.exists(old)])
  }
}
write_csv(data.frame(field = names(RUN), value = unlist(RUN, use.names = FALSE)),
          sprintf("tables/bayes_robustness_run_%s.csv", tag))
if (any(!is.na(fit_error)) || any(!is.na(not_conv))) {
  stop(if (any(!is.na(fit_error))) paste0("model(s) did not run: ", paste(sprintf("%s (%s)", names(fit_error), fit_error)[!is.na(fit_error)], collapse = "; "), ". "),
       if (any(!is.na(not_conv))) paste0("model(s) did not converge, rerun with a larger NMA_ITER: ",
                                         paste(sprintf("%s (%s)", names(not_conv), not_conv)[!is.na(not_conv)], collapse = "; ")),
       ". The other outputs are written; the failure is recorded in tables/bayes_robustness_run_", tag,
       ".csv and tables/bayes_ume_", tag, ".csv.", call. = FALSE)
}
cat("robustness outputs written for", tag, "\n")
