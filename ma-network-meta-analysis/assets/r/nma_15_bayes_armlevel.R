# =============================================================================
# nma_15_bayes_armlevel.R — One-file Bayesian arm-level NMA for a binary outcome
# =============================================================================
# Standalone alternative to nma_01-nma_10 when the data are arm-level counts.
# Binomial likelihood, logit link (gemtc + JAGS). Writes ORs vs a reference,
# SUCRA / P(best), league table, forest plot, rankogram, convergence summary,
# and (main run only) trace plots and node-splitting.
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

d <- read_csv(infile, show_col_types = FALSE)
stopifnot(all(c("study", "treatment", "event", "n") %in% names(d)))
dat <- data.frame(study = d$study, treatment = d$treatment,
                  responders = d$event, sampleSize = d$n)
net  <- mtc.network(data.ab = dat)
trts <- as.character(net$treatments$id)
REF  <- env("NMA_REF_TREAT", names(sort(table(dat$treatment), decreasing = TRUE))[1])
stopifnot(REF %in% trts)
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
res <- mtc.run(mod, n.adapt = 5000, n.iter = 50000, thin = 10)

sink(sprintf("bayes_summary_%s.txt", tag))
cat("Model:", lm, " Heterogeneity prior:", if (lm == "fixed") "none" else prior, "\n")
cat("Data:", infile, "\nStudies:", length(unique(dat$study)), " Arms:", nrow(dat),
    " Patients:", sum(dat$sampleSize), "\nReference:", REF, "\n\n")
print(summary(res))
cat("\nGelman-Rubin PSRF (multivariate):", gelman.diag(res$samples)$mpsrf, "\n")
print(gelman.diag(res$samples))
cat("\nEffective sample sizes:\n"); print(effectiveSize(res$samples))
cat("\nResidual deviance (compare Dbar with the number of arms):\n")
print(res$deviance[c("Dbar", "pD", "DIC")])
sink()
if (tag == "main") {
  png(sprintf("figures/bayes_trace_%s.png", tag), width = 10, height = 12, units = "in", res = 300)
  plot(res$samples); dev.off()
}

# Relative effects vs reference
s  <- summary(relative.effect(res, t1 = REF, preserve.extra = FALSE))$summaries$quantiles
fx <- data.frame(param = rownames(s), lo = s[, "2.5%"], md = s[, "50%"], hi = s[, "97.5%"]) |>
  filter(grepl("^d\\.", param)) |>
  mutate(treatment = sub(paste0("^d\\.", REF, "\\."), "", param),
         OR = exp(md), OR_lo = exp(lo), OR_hi = exp(hi))

# Ranking
rp    <- rank.probability(res, preferredDirection = DIRN)
sucra <- apply(rp, 1, function(p) { k <- length(p); sum(cumsum(p)[-k]) / (k - 1) })
rk <- data.frame(treatment = rownames(rp), SUCRA = round(sucra, 3), P_best = round(rp[, 1], 3)) |>
  arrange(desc(SUCRA))
write_csv(rk, sprintf("tables/bayes_sucra_%s.csv", tag))
fx <- left_join(fx, rk, by = "treatment") |> arrange(desc(OR))
write_csv(fx |> select(treatment, OR, OR_lo, OR_hi, SUCRA, P_best),
          sprintf("tables/bayes_or_vs_ref_%s.csv", tag))

g <- ggplot(fx, aes(y = reorder(lab[treatment], OR), x = OR, xmin = OR_lo, xmax = OR_hi)) +
  geom_vline(xintercept = 1, linetype = 2, colour = "grey50") +
  geom_pointrange(colour = "#1f4e79") + scale_x_log10() +
  labs(x = sprintf("Odds ratio for %s vs %s (95%% CrI, log scale)", OUT, lab[REF]), y = NULL,
       title = sprintf("Bayesian %s-effects NMA: %s", lm, OUT)) +
  theme_minimal(base_size = 12) +
  geom_text(aes(x = max(OR_hi) * 1.6,
                label = sprintf("%.2f (%.2f to %.2f)  SUCRA %.0f%%", OR, OR_lo, OR_hi, 100 * SUCRA)),
            hjust = 0, size = 3.4) +
  coord_cartesian(clip = "off") + theme(plot.margin = margin(5, 150, 5, 5))
ggsave(sprintf("figures/bayes_forest_%s.png", tag), g,
       width = 9, height = 0.45 * nrow(fx) + 1.8, dpi = 300)

# League table: cell [row, col] = OR of row vs col
M <- matrix("", length(trts), length(trts), dimnames = list(lab[trts], lab[trts]))
for (i in trts) for (j in trts) {
  M[lab[i], lab[j]] <- if (i == j) lab[i] else {
    q <- quantile(exp(as.matrix(relative.effect(res, t1 = j, t2 = i)$samples)[, 1]), c(.5, .025, .975))
    sprintf("%.2f (%.2f to %.2f)", q[1], q[2], q[3])
  }
}
write.csv(M, sprintf("tables/bayes_league_%s.csv", tag))

# Rankogram
rpl <- as.data.frame(as.table(rp)); names(rpl) <- c("treatment", "rank", "p")
g2 <- ggplot(rpl, aes(as.integer(rank), p)) + geom_col(fill = "#1f4e79") +
  facet_wrap(~ lab[as.character(treatment)]) +
  labs(x = "Rank (1 = best)", y = "Probability") + theme_minimal(base_size = 11)
ggsave(sprintf("figures/bayes_rankogram_%s.png", tag), g2, width = 10, height = 7, dpi = 300)

# Node-splitting (main run only; silently skipped when the network has no closed loops)
if (tag == "main" && lm == "random") {
  ns <- tryCatch(mtc.nodesplit(net, likelihood = "binom", link = "logit", linearModel = "random",
                               n.adapt = 5000, n.iter = 30000, thin = 10, hy.prior = HY),
                 error = function(e) NULL)
  if (!is.null(ns)) {
    nss <- summary(ns)
    sink(sprintf("tables/bayes_nodesplit_%s.txt", tag)); print(nss); sink()
    png(sprintf("figures/bayes_nodesplit_%s.png", tag), width = 9, height = 7, units = "in", res = 300)
    plot(nss); dev.off()
  }
}
saveRDS(list(res = res, net = net), sprintf("bayes_fit_%s.rds", tag))  # gitignore *.rds
cat("done", tag, "\n")
