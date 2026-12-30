# =============================================================================
# nma_15_bayes_armlevel.R — One-file Bayesian arm-level NMA for a binary outcome
# =============================================================================
# Standalone alternative to nma_01-nma_10 when the data are arm-level counts.
# Binomial likelihood, logit link (gemtc + JAGS). Writes ORs vs a reference,
# SUCRA / P(best), league table, convergence summary, the saved fit and (main
# run only) node-splitting; then calls nma_15_bayes_figures.R, which draws the
# forest, rankogram, node-split and trace figures from those saved files.
#
# Input CSV columns: study, treatment, event, n   (extra columns are ignored)
# Usage (from 06_analysis/):
#   Rscript nma_15_bayes_armlevel.R [infile] [tag] [random|fixed] [unif2|hn05]
#   defaults: ../05_extraction/nma_input.csv main random unif2
# Configuration (environment variables):
#   NMA_REF_TREAT     reference node (default: most connected node)
#   NMA_SMALL_VALUES  "desirable" if a lower event rate is better (mortality,
#                     toxicity); default "undesirable" (higher rate is better)
#   NMA_OUTCOME       outcome label for axes, e.g. "pCR" (default "event")
#   NMA_LABELS        optional CSV with columns treatment,label for display names
#   NMA_SEED          RNG seed (default 20260101)
#   NMA_ADAPT, NMA_ITER, NMA_THIN, NMA_NODESPLIT_ITER   chain lengths (5000, 50000, 10, 30000)
# Notes:
#   - Keep labels ASCII: some ggplot devices render arrows/en dashes as "...".
#   - Heterogeneity priors: unif2 = sd ~ U(0, 2); hn05 = sd ~ half-normal(0, 0.5).
#     Any other model or prior name stops the run. The summary, tables/bayes_run_<tag>.csv and
#     the saved fit record the distribution the model was fitted with, the reference, the
#     direction and what happened to node-splitting.
#   - Run nma_15_run_sensitivity.sh for the standard sensitivity set.
#   - Convergence: every monitored parameter needs R-hat < 1.05 and an effective sample size of
#     at least 400 (pipeline settings, the ones validate_nma_outputs.py checks). A run that misses
#     them writes the diagnostics, the summary (headed NOT CONVERGED), the saved fit, the run
#     record and a trace plot, writes NO result table or figure, and ends with an error.
# =============================================================================
suppressPackageStartupMessages({
  library(gemtc); library(coda); library(dplyr); library(ggplot2); library(readr)
})
env <- function(k, d) { v <- Sys.getenv(k); if (nzchar(v)) v else d }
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
set.seed(as.integer(env("NMA_SEED", "20260101")))
args   <- commandArgs(trailingOnly = TRUE)
infile <- if (length(args) >= 1) args[1] else "../05_extraction/nma_input.csv"
tag    <- if (length(args) >= 2) args[2] else "main"
lm     <- if (length(args) >= 3) args[3] else "random"
prior  <- if (length(args) >= 4) args[4] else "unif2"
OUT    <- env("NMA_OUTCOME", "event")
# A name that is not one of the choices stops here. Before, "hn50" fitted U(0, 2) and the summary
# said "hn50"; "randm" fitted a random-effects model; "desireable" ranked in the opposite direction.
one_of <- function(value, choices, what) {
  if (!value %in% choices) stop(what, " must be one of ", paste(choices, collapse = ", "), "; got '", value, "'", call. = FALSE)
  value
}
lm    <- one_of(lm, c("random", "fixed"), "model (3rd argument)")
prior <- one_of(prior, c("unif2", "hn05"), "heterogeneity prior (4th argument)")
SMALL <- one_of(env("NMA_SMALL_VALUES", "undesirable"), c("undesirable", "desirable"), "NMA_SMALL_VALUES")
DIRN  <- if (SMALL == "desirable") -1 else 1
# Priors for the between-study SD of log odds ratios. A uniform prior on the SD is the vague
# choice of the NICE evidence-synthesis series [dias2013]; a half-normal prior is the weakly
# informative family examined for few-study meta-analyses in [rover2021]. The upper bound 2 and
# the scale 0.5 are this pipeline's settings: state them in the protocol. JAGS's dhnorm takes a
# precision: 1 / 0.5^2 = 4. Empirical priors [turner2015] are fitted by nma_16_bayes_robustness.R.
HY <- switch(prior, hn05 = mtc.hy.prior("std.dev", "dhnorm", 0, 4), unif2 = mtc.hy.prior("std.dev", "dunif", 0, 2))
# The distribution as the fitted model holds it, in JAGS notation
hy_text <- function(h) sprintf("%s ~ %s(%s)%s", h$type, h$distr, paste(format(unlist(h$args)), collapse = ", "),
                               if (h$distr %in% c("dhnorm", "dnorm", "dlnorm")) " [2nd argument is a precision]" else "")
dir.create("tables", showWarnings = FALSE); dir.create("figures", showWarnings = FALSE)

.gemtc_id_map <- function(trts) {
  trts <- unique(as.character(trts))
  if (!any(!grepl("^[A-Za-z0-9_]+$", trts))) {
    return(list(to_safe = setNames(trts, trts), to_orig = setNames(trts, trts), changed = FALSE))
  }
  used <- character(0); safe <- character(length(trts))
  for (i in seq_along(trts)) {
    s <- gsub("^_+|_+$", "", gsub("[^A-Za-z0-9_]+", "_", trts[i]))
    if (!nzchar(s)) s <- "T"
    cand <- s; k <- 2L
    while (cand %in% used) { cand <- paste0(s, "_", k); k <- k + 1L }
    used <- c(used, cand); safe[i] <- cand
  }
  list(to_safe = setNames(safe, trts), to_orig = setNames(trts, safe), changed = TRUE)
}

d <- read_csv(infile, show_col_types = FALSE,
              col_types = cols(study = col_character(), treatment = col_character(),
                               event = col_double(), n = col_double()))
stop_for_problems(d)
missing <- setdiff(c("study", "treatment", "event", "n"), names(d))
if (length(missing)) stop(infile, ": missing columns: ", paste(missing, collapse = ", "))
if (!nrow(d) || anyNA(d$study) || anyNA(d$treatment) ||
    any(!nzchar(trimws(d$study)) | !nzchar(trimws(d$treatment))) ||
    anyDuplicated(d[c("study", "treatment")])) {
  stop(infile, ": expected one row per nonempty study/treatment pair.")
}
if (any(!is.finite(d$n) | !is.finite(d$event) | d$n <= 0 | d$event < 0 |
        d$event > d$n | d$n != floor(d$n) | d$event != floor(d$event))) {
  stop(infile, ": expected integer counts with 0 <= event <= n and n > 0.")
}
id_map <- .gemtc_id_map(d$treatment)
dat <- data.frame(study = d$study, treatment = unname(id_map$to_safe[as.character(d$treatment)]),
                  responders = d$event, sampleSize = d$n)
net  <- mtc.network(data.ab = dat)
trts_safe <- as.character(net$treatments$id)
trts <- unname(id_map$to_orig[trts_safe])
REF  <- env("NMA_REF_TREAT", names(sort(table(as.character(d$treatment)), decreasing = TRUE))[1])
stopifnot(REF %in% trts)
REF_SAFE <- unname(id_map$to_safe[REF])
lab <- setNames(trts, trts)
lf  <- env("NMA_LABELS", "")
if (nzchar(lf) && file.exists(lf)) {
  L <- read_csv(lf, show_col_types = FALSE); hit <- L$treatment %in% trts
  lab[L$treatment[hit]] <- L$label[hit]
}

mod <- if (lm == "fixed") {
  mtc.model(net, likelihood = "binom", link = "logit", linearModel = "fixed", n.chain = 4)
} else {
  mtc.model(net, likelihood = "binom", link = "logit", linearModel = "random",
            n.chain = 4, hy.prior = HY)
}
# Chains run in parallel (nma_parallel_chains.R, next to this script): same draws as mtc.run()
# up to floating-point rounding, about chains-times faster; node-splitting's models too.
# NMA_PARALLEL=no (or Windows) runs everything serially; without the helper file, mtc.run() is used.
here <- dirname(normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)[1])))
if (file.exists(file.path(here, "nma_parallel_chains.R"))) {
  source(file.path(here, "nma_parallel_chains.R"))
} else {
  mtc_run_par <- function(model, ...) mtc.run(model, ...)
  with_parallel_chains <- function(expr) expr
}
SEED <- as.integer(env("NMA_SEED", "20260101"))
N_ADAPT <- as.integer(env("NMA_ADAPT", "5000"))
N_ITER  <- as.integer(env("NMA_ITER", "50000"))
N_THIN  <- as.integer(env("NMA_THIN", "10"))
want_ns <- tag == "main" && lm == "random"
res <- mtc_run_par(mod, n.adapt = N_ADAPT, n.iter = N_ITER, thin = N_THIN)

# Convergence. The potential scale reduction factor compares the variance between chains with the
# variance within them and approaches 1 as the chains reach the same distribution [brooks1998];
# the effective sample size says how many independent draws the autocorrelated chains are worth,
# which bounds the Monte Carlo error of the reported quantiles [vehtari2021]. The cut-offs
# (R-hat < 1.05 and effective sample size >= 400 for every monitored parameter) are this
# pipeline's settings, the same ones validate_nma_outputs.py applies to the diagnostics file.
# Before, R-hat > 1.05 was a console warning: a run with R-hat 1.31 and an effective sample size
# of 24 wrote the same tables and figures as a converged one, printed "done" and exited 0.
gd <- gelman.diag(res$samples, autoburnin = FALSE)
RHAT_BELOW <- 1.05; ESS_MIN <- 400
rhat <- gd$psrf[, 1]
ess  <- unname(effectiveSize(res$samples)[rownames(gd$psrf)])
CONV_OK <- all(is.finite(rhat) & rhat < RHAT_BELOW) && all(is.finite(ess) & ess >= ESS_MIN)
CONV_TEXT <- sprintf("max R-hat %.3f, min effective sample size %.0f; needed: R-hat < %g and effective sample size >= %g for every parameter",
                     max(rhat, na.rm = TRUE), min(ess, na.rm = TRUE), RHAT_BELOW, ESS_MIN)
CONV <- if (CONV_OK) "converged" else "NOT CONVERGED"

# What was fitted, read back from the fitted model (not from the argument that asked for it)
if (res$model$linearModel != lm) stop("fitted model is ", res$model$linearModel, ", asked for ", lm)
HY_TEXT <- if (lm == "fixed") "none (fixed effect)" else hy_text(res$model$hy.prior)
diagnostics <- data.frame(parameter = rownames(gd$psrf), rhat = rhat, ess = ess)
write_csv(diagnostics, sprintf("tables/bayes_diagnostics_%s.csv", tag))
writeLines(c(capture.output(sessionInfo()), paste("JAGS", rjags::jags.version())),
           sprintf("session_info_%s.txt", tag))

sink(sprintf("bayes_summary_%s.txt", tag))
if (!CONV_OK) cat("NOT CONVERGED (", CONV_TEXT, ").\nThe posterior summary below is kept for diagnosis only. ",
                  "No results are reported from this run: rerun with a larger NMA_ITER / NMA_ADAPT.\n\n", sep = "")
cat("Model:", lm, " Heterogeneity prior:", if (lm == "fixed") "none" else prior, "\n")
cat("Prior distribution:", HY_TEXT, "\n")
cat("Data:", infile, "\nStudies:", length(unique(dat$study)), " Arms:", nrow(dat),
    " Patients:", sum(dat$sampleSize), "\nReference:", REF, "\nSmall values:", SMALL,
    "\nConvergence:", CONV, paste0("(", CONV_TEXT, ")"), "\n\n")
print(summary(res))
cat("\nGelman-Rubin PSRF (multivariate):", gd$mpsrf, "\n")
print(gd)
cat("\nEffective sample sizes:\n"); print(effectiveSize(res$samples))
cat("\nResidual deviance (compare Dbar with the number of arms):\n")
print(res$deviance[c("Dbar", "pD", "DIC")])
sink()

# A run that has not converged leaves no result table or figure behind: only the files needed to
# see why (diagnostics, summary, saved fit, run record, trace plot). Tables and figures of an
# earlier run with this tag are removed, as a finished run would have overwritten them: they
# would otherwise sit next to a saved fit they do not belong to.
if (!CONV_OK) {
  stale <- c(sprintf("tables/bayes_%s_%s.csv", c("sucra", "or_vs_ref", "league"), tag),
             sprintf("tables/bayes_nodesplit_%s.txt", tag), sprintf("bayes_nodesplit_%s_summary.rds", tag),
             as.vector(outer(sprintf("figures/bayes_%s_%s", c("forest", "rankogram", "nodesplit", "trace"), tag), c(".png", ".pdf"), paste0)))
  stale <- stale[file.exists(stale)]
  if (length(stale)) { file.remove(stale); message("Removed results of an earlier run: ", paste(stale, collapse = ", ")) }
  run_meta <- list(model = lm, prior = if (lm == "fixed") "none" else prior, prior_distribution = HY_TEXT,
                   reference = REF, small_values = SMALL, nodesplit = "not_run",
                   nodesplit_detail = "the model did not converge", convergence = CONV, convergence_detail = CONV_TEXT)
  write_csv(data.frame(field = names(run_meta), value = unlist(run_meta, use.names = FALSE)),
            sprintf("tables/bayes_run_%s.csv", tag))
  saveRDS(list(res = res, net = net, id_map = id_map, meta = run_meta), sprintf("bayes_fit_%s.rds", tag))
  pdf(sprintf("figures/bayes_trace_%s_NOT_CONVERGED.pdf", tag), width = 8, height = 10); plot(res$samples); invisible(dev.off())
  stop("MCMC did not converge (", CONV_TEXT, "). No result table or figure was written. For diagnosis: tables/bayes_diagnostics_",
       tag, ".csv, bayes_summary_", tag, ".txt, figures/bayes_trace_", tag, "_NOT_CONVERGED.pdf and the saved fit. ",
       "Rerun with a larger NMA_ITER / NMA_ADAPT.", call. = FALSE)
}
unlink(sprintf("figures/bayes_trace_%s_NOT_CONVERGED.pdf", tag))

# Relative effects vs reference
s  <- summary(relative.effect(res, t1 = REF_SAFE, preserve.extra = FALSE))$summaries$quantiles
pref <- paste0("d.", REF_SAFE, ".")
fx <- data.frame(param = rownames(s), lo = s[, "2.5%"], md = s[, "50%"], hi = s[, "97.5%"]) |>
  filter(startsWith(param, pref)) |>
  mutate(treatment = unname(id_map$to_orig[substring(param, nchar(pref) + 1L)]),
         OR = exp(md), OR_lo = exp(lo), OR_hi = exp(hi))

# Ranking
rp    <- rank.probability(res, preferredDirection = DIRN)
sucra <- apply(rp, 1, function(p) { k <- length(p); sum(cumsum(p)[-k]) / (k - 1) })
rk <- data.frame(treatment = unname(id_map$to_orig[rownames(rp)]), SUCRA = round(sucra, 3), P_best = round(rp[, 1], 3)) |>
  arrange(desc(SUCRA))
write_csv(rk, sprintf("tables/bayes_sucra_%s.csv", tag))
fx <- left_join(fx, rk, by = "treatment") |> arrange(desc(OR))
write_csv(fx |> select(treatment, OR, OR_lo, OR_hi, SUCRA, P_best),
          sprintf("tables/bayes_or_vs_ref_%s.csv", tag))

# League table: cell [row, col] = OR of row vs col
M <- matrix("", length(trts), length(trts), dimnames = list(lab[trts], lab[trts]))
for (i in trts) for (j in trts) {
  M[lab[i], lab[j]] <- if (i == j) lab[i] else {
    q <- quantile(exp(as.matrix(relative.effect(res, t1 = unname(id_map$to_safe[j]), t2 = unname(id_map$to_safe[i]))$samples)[, 1]), c(.5, .025, .975))
    sprintf("%.2f (%.2f to %.2f)", q[1], q[2], q[3])
  }
}
write.csv(M, sprintf("tables/bayes_league_%s.csv", tag))

# Node-splitting (main random-effects run only). Three outcomes that used to look the same
# (no output file) are told apart and recorded:
#   not_applicable  no comparison has both direct and independent indirect evidence, so there is
#                   nothing to split [vanvalkenhoef2016]: a star network, or loops made only by multi-arm trials
#   failed          comparisons could be split and the models did not run: recorded, and the script
#                   ends with an error after the other outputs are written
#   done            results in tables/bayes_nodesplit_<tag>.txt
NS <- list(status = "not_requested", detail = "node-splitting runs for the main random-effects model only")
if (want_ns) {
  ns_comp <- mtc.nodesplit.comparisons(net)
  if (!nrow(ns_comp)) {
    NS <- list(status = "not_applicable", detail = "no comparison has both direct and independent indirect evidence")
  } else {
    set.seed(SEED + 1L)   # its own seed: node-splitting results do not depend on what ran before
    nsr <- tryCatch(with_parallel_chains(
      mtc.nodesplit(net, likelihood = "binom", link = "logit", linearModel = "random",
                    n.adapt = N_ADAPT, n.iter = as.integer(env("NMA_NODESPLIT_ITER", "30000")), thin = N_THIN, hy.prior = HY)),
      error = function(e) e)
    # Each node-split model is its own MCMC run and is held to the criteria of the main model
    # [brooks1998; vehtari2021]. Before, they were never checked: with chains far too short the
    # P values for inconsistency were written as "done".
    ns_conv <- if (inherits(nsr, "error")) NULL else vapply(nsr, function(r) tryCatch({
      g <- gelman.diag(r$samples, autoburnin = FALSE, multivariate = FALSE)$psrf[, 1]
      c(rhat = max(g), ess = min(effectiveSize(r$samples)[names(g)]))
    }, error = function(e) c(rhat = NA_real_, ess = NA_real_)), numeric(2))
    ns_bad <- if (is.null(ns_conv)) character(0) else
      colnames(ns_conv)[!(is.finite(ns_conv["rhat", ]) & ns_conv["rhat", ] < RHAT_BELOW & is.finite(ns_conv["ess", ]) & ns_conv["ess", ] >= ESS_MIN)]
    if (inherits(nsr, "error")) {
      NS <- list(status = "failed", detail = gsub("\\s+", " ", conditionMessage(nsr)))
    } else if (length(ns_bad)) {
      NS <- list(status = "failed", detail = sprintf(
        "%d of %d node-splitting model(s) did not converge (%s; max R-hat %.3f, min effective sample size %.0f; needed: R-hat < %g and effective sample size >= %g): rerun with a larger NMA_NODESPLIT_ITER",
        length(ns_bad), ncol(ns_conv), paste(ns_bad, collapse = ", "), max(ns_conv["rhat", ]), min(ns_conv["ess", ]), RHAT_BELOW, ESS_MIN))
    } else {
      nss <- summary(nsr)
      NS <- list(status = "done", detail = sprintf("%d comparison(s) split", nrow(ns_comp)))
      sink(sprintf("tables/bayes_nodesplit_%s.txt", tag)); print(nss); sink()
      saveRDS(nss, sprintf("bayes_nodesplit_%s_summary.rds", tag))   # read by nma_15_bayes_figures.R
    }
  }
}
# Node-splitting results of an earlier run with this tag do not belong to this fit
if (NS$status != "done") unlink(c(sprintf("tables/bayes_nodesplit_%s.txt", tag), sprintf("bayes_nodesplit_%s_summary.rds", tag),
                                  sprintf("figures/bayes_nodesplit_%s.%s", tag, c("png", "pdf"))))
# Run record: read by nma_16_bayes_robustness.R (reference, direction) and validate_nma_outputs.py
run_meta <- list(model = lm, prior = if (lm == "fixed") "none" else prior, prior_distribution = HY_TEXT,
                 reference = REF, small_values = SMALL, nodesplit = NS$status, nodesplit_detail = NS$detail,
                 convergence = CONV, convergence_detail = CONV_TEXT)
write_csv(data.frame(field = names(run_meta), value = unlist(run_meta, use.names = FALSE)),
          sprintf("tables/bayes_run_%s.csv", tag))
saveRDS(list(res = res, net = net, id_map = id_map, meta = run_meta), sprintf("bayes_fit_%s.rds", tag))  # gitignore *.rds

# Figures are drawn by nma_15_bayes_figures.R from the files saved above (never by refitting),
# so the figures and tables always show the same draws. Re-run it alone to restyle figures.
figs <- file.path(dirname(normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)[1]))),
                  "nma_15_bayes_figures.R")
# The figures of an earlier run must not stand next to the new tables: when the figure script
# is not there they are removed and the run says so; when it fails the run ends with an error
# (it used to be a warning, and the run ended "done").
FIG_FAILED <- FALSE
if (file.exists(figs)) {
  FIG_FAILED <- system2("Rscript", c(shQuote(figs), tag)) != 0
} else {
  old <- Sys.glob(sprintf("figures/bayes_*_%s.png", tag))
  file.remove(old)
  message("nma_15_bayes_figures.R not found next to this script: no figure was drawn",
          if (length(old)) sprintf(" and %d figure(s) of an earlier run were removed", length(old)) else "",
          ". Run it to draw the figures.")
}
if (NS$status == "failed") {
  stop("node-splitting failed (", NS$detail, "). The other outputs are written; the failure is recorded in tables/bayes_run_",
       tag, ".csv. Inconsistency has not been assessed.", call. = FALSE)
}
if (FIG_FAILED) {
  stop("nma_15_bayes_figures.R failed: the tables for ", tag, " are written, the figures are not. Any figures/bayes_*_",
       tag, ".png on disk are from an earlier run.", call. = FALSE)
}
cat("done", tag, "\n")
