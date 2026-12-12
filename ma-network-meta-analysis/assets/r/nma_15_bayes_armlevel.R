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
# Notes:
#   - Keep labels ASCII: some ggplot devices render arrows/en dashes as "...".
#   - Heterogeneity priors: unif2 = sd ~ U(0, 2); hn05 = sd ~ half-normal(0, 0.5).
#   - Run nma_15_run_sensitivity.sh for the standard sensitivity set.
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
DIRN   <- if (env("NMA_SMALL_VALUES", "undesirable") == "desirable") -1 else 1
HY <- if (prior == "hn05") mtc.hy.prior("std.dev", "dhnorm", 0, 4) else
  mtc.hy.prior("std.dev", "dunif", 0, 2)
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
.mp <- Sys.getenv("MP_RECORD_INPUTS", "../../../tooling/r/mp_record_inputs.R")  # A06.1 staleness record
if (file.exists(.mp)) source(.mp) else mp_record_inputs <- function(...) warning(
  "mp_record_inputs.R not found (set MP_RECORD_INPUTS): inputs not recorded, stage assertion A06.1 will fail")
mp_record_inputs(infile, run = tag)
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

gd <- gelman.diag(res$samples, autoburnin = FALSE)
max_rhat <- max(gd$psrf[, 1], na.rm = TRUE)
if (is.finite(max_rhat) && max_rhat > 1.05) {
  warning(sprintf("MCMC convergence warning (%s): max Gelman-Rubin R-hat = %.3f > 1.05; consider increasing NMA_ITER / NMA_ADAPT.", tag, max_rhat), call. = FALSE)
}

diagnostics <- data.frame(parameter = rownames(gd$psrf), rhat = gd$psrf[, 1],
                          ess = unname(effectiveSize(res$samples)[rownames(gd$psrf)]))
write_csv(diagnostics, sprintf("tables/bayes_diagnostics_%s.csv", tag))
writeLines(c(capture.output(sessionInfo()), paste("JAGS", rjags::jags.version())),
           sprintf("session_info_%s.txt", tag))

sink(sprintf("bayes_summary_%s.txt", tag))
cat("Model:", lm, " Heterogeneity prior:", if (lm == "fixed") "none" else prior, "\n")
cat("Data:", infile, "\nStudies:", length(unique(dat$study)), " Arms:", nrow(dat),
    " Patients:", sum(dat$sampleSize), "\nReference:", REF, "\n\n")
print(summary(res))
cat("\nGelman-Rubin PSRF (multivariate):", gd$mpsrf, "\n")
print(gd)
cat("\nEffective sample sizes:\n"); print(effectiveSize(res$samples))
cat("\nResidual deviance (compare Dbar with the number of arms):\n")
print(res$deviance[c("Dbar", "pD", "DIC")])
sink()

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

# Node-splitting (main run only; silently skipped when the network has no closed loops)
if (want_ns) {
  set.seed(SEED + 1L)   # its own seed: node-splitting results do not depend on what ran before
  nss <- tryCatch(summary(with_parallel_chains(
    mtc.nodesplit(net, likelihood = "binom", link = "logit", linearModel = "random",
                  n.adapt = N_ADAPT, n.iter = 30000, thin = N_THIN, hy.prior = HY))),
    error = function(e) NULL)
  if (!is.null(nss)) {
    sink(sprintf("tables/bayes_nodesplit_%s.txt", tag)); print(nss); sink()
    saveRDS(nss, sprintf("bayes_nodesplit_%s_summary.rds", tag))   # read by nma_15_bayes_figures.R
  }
}
saveRDS(list(res = res, net = net, id_map = id_map), sprintf("bayes_fit_%s.rds", tag))  # gitignore *.rds

# Figures are drawn by nma_15_bayes_figures.R from the files saved above (never by refitting),
# so the figures and tables always show the same draws. Re-run it alone to restyle figures.
figs <- file.path(dirname(normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)[1]))),
                  "nma_15_bayes_figures.R")
if (file.exists(figs)) {
  st <- system2("Rscript", c(shQuote(figs), tag))
  if (st != 0) warning("nma_15_bayes_figures.R failed for ", tag)
} else message("nma_15_bayes_figures.R not found next to this script: run it to draw the figures")
cat("done", tag, "\n")
