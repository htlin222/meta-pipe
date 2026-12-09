# Bayesian random-effects NMA of pCR (arm-level binomial, logit link) — PRIMARY analysis
# Input : 05_extraction/nma_input.csv (study, treatment, event, n, rob, ...)
# Output: tables/ and figures/ (300 dpi), bayes_summary.txt
suppressPackageStartupMessages({library(gemtc); library(coda); library(dplyr); library(ggplot2); library(readr); library(tidyr)})
# Use the pipeline's explicit JAGS chain seeds for the fit and node splitting.
script <- sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)[1])
repo <- file.path(dirname(normalizePath(script)), "..", "..", "..")
source(file.path(repo, "ma-network-meta-analysis", "assets", "r", "nma_parallel_chains.R"))
set.seed(20261208)
args <- commandArgs(trailingOnly = TRUE)
infile <- if (length(args) >= 1) args[1] else "../05_extraction/nma_input.csv"
tag    <- if (length(args) >= 2) args[2] else "main"
lm     <- if (length(args) >= 3) args[3] else "random"          # random | fixed
prior  <- if (length(args) >= 4) args[4] else "unif2"           # unif2 = sd ~ U(0,2); hn05 = sd ~ half-normal(0, 0.5)
# unif2 = sd ~ U(0,2) (primary); hn05 = sd ~ half-normal(0, 0.5);
# turner15 = log(tau^2) ~ N(-2.29, 1.58^2) (Turner 2015, semi-objective outcome, pharmacological vs pharmacological; dlnorm takes a precision);
# turner12 = gemtc empirical log-OR prior (Turner 2012, semi-objective, pharma-pharma)
HY <- switch(prior,
  hn05     = mtc.hy.prior("std.dev", "dhnorm", 0, 4),
  turner15 = mtc.hy.prior("var", "dlnorm", -2.29, 1 / 1.58^2),
  turner12 = mtc.hy.empirical.lor("semi-objective", "pharma-pharma"),
  mtc.hy.prior("std.dev", "dunif", 0, 2))
REF <- "A_HP"   # anthracycline-based chemo + HP (ddAC-THP class): DESTINY-Breast11 comparator
lab <- c(TDXd_THP="T-DXd-THP", TDXd="T-DXd", A_HP="Anthracycline-THP", TCbHP="TCbHP", THP="THP",
         TDM1P="T-DM1+P", TDM1="T-DM1", HP="HP (chemotherapy-free start)", TH="TH", TP="TP", SHRA1811="SHR-A1811",
         A_TCbHP="Anthracycline-TCbHP (TRAIN-2)")
dir.create("tables", showWarnings = FALSE)
dir.create("figures", showWarnings = FALSE)
d <- read_csv(infile, show_col_types = FALSE)
if (!nrow(d) || anyNA(d[c("study", "treatment", "event", "n")]) ||
    any(!nzchar(trimws(d$study))) || any(!nzchar(trimws(d$treatment))) ||
    anyDuplicated(d[c("study", "treatment")])) {
  stop("Each study/treatment arm must be present and unique. Resolve duplicate nodes before fitting.")
}
if (!is.numeric(d$event) || !is.numeric(d$n) || any(!is.finite(c(d$event, d$n))) ||
    any(d$event < 0 | d$n <= 0 | d$event > d$n | d$event %% 1 != 0 | d$n %% 1 != 0)) {
  stop("Arm counts must be finite integers with 0 <= event <= n and n > 0.")
}
dat <- data.frame(study = d$study, treatment = d$treatment, responders = d$event, sampleSize = d$n)
net <- mtc.network(data.ab = dat)
mod <- if (lm == "fixed") mtc.model(net, likelihood = "binom", link = "logit", linearModel = "fixed", n.chain = 4) else
  mtc.model(net, likelihood = "binom", link = "logit", linearModel = "random", n.chain = 4, hy.prior = HY)
res <- mtc_run_par(mod, n.adapt = 5000, n.iter = 50000, thin = 10)
gd <- gelman.diag(res$samples, autoburnin = FALSE)
diagnostics <- data.frame(parameter = rownames(gd$psrf), rhat = gd$psrf[, 1],
                          ess = unname(effectiveSize(res$samples)[rownames(gd$psrf)]))
write_csv(diagnostics, sprintf("tables/bayes_diagnostics_%s.csv", tag))
writeLines(c(capture.output(sessionInfo()), paste("JAGS", rjags::jags.version())),
           sprintf("session_info_%s.txt", tag))

sink(sprintf("bayes_summary_%s.txt", tag))
cat("Model:", lm, " Heterogeneity prior:", if (lm == "fixed") "none" else prior, "\n")
cat("Data:", infile, "\nStudies:", length(unique(dat$study)), " Arms:", nrow(dat), " Patients:", sum(dat$sampleSize), "\n\n")
print(summary(res)); cat("\nGelman-Rubin PSRF (multivariate):", gd$mpsrf, "\n")
print(gd); cat("\nEffective sample sizes:\n"); print(effectiveSize(res$samples))
cat("\nDIC:\n"); print(res$deviance[c("Dbar","pD","DIC")])
sink()
if (tag == "main") { png(sprintf("figures/bayes_trace_%s.png", tag), width = 10, height = 12, units = "in", res = 300); plot(res$samples); dev.off() }

# relative effects vs reference
trts <- levels(net$treatments$id)
re <- relative.effect(res, t1 = REF, preserve.extra = FALSE)
s  <- summary(re)$summaries$quantiles
fx <- data.frame(param = rownames(s), lo = s[, "2.5%"], md = s[, "50%"], hi = s[, "97.5%"]) %>%
  filter(grepl("^d\\.", param)) %>%
  mutate(treatment = sub(paste0("^d\\.", REF, "\\."), "", param),
         OR = exp(md), OR_lo = exp(lo), OR_hi = exp(hi))
# ranking (higher pCR better)
rp <- rank.probability(res, preferredDirection = 1)
sucra <- apply(rp, 1, function(p) { k <- length(p); sum(cumsum(p)[-k]) / (k - 1) })
rk <- data.frame(treatment = rownames(rp), SUCRA = round(sucra, 3), P_best = round(rp[, 1], 3)) %>% arrange(desc(SUCRA))
write_csv(rk, sprintf("tables/bayes_sucra_%s.csv", tag))
fx <- left_join(fx, rk, by = "treatment") %>% arrange(desc(OR))
write_csv(fx %>% select(treatment, OR, OR_lo, OR_hi, SUCRA, P_best), sprintf("tables/bayes_or_vs_ref_%s.csv", tag))

g <- ggplot(fx, aes(y = reorder(lab[treatment], OR), x = OR, xmin = OR_lo, xmax = OR_hi)) +
  geom_vline(xintercept = 1, linetype = 2, colour = "grey50") + geom_pointrange(colour = "#1f4e79") +
  scale_x_log10() + labs(x = sprintf("Odds ratio for pCR vs %s (95%% CrI, log scale)", lab[REF]), y = NULL,
  title = "Bayesian random-effects NMA: pathological complete response") + theme_minimal(base_size = 12) +
  geom_text(aes(x = max(OR_hi) * 1.6, label = sprintf("%.2f (%.2f to %.2f)  SUCRA %.0f%%", OR, OR_lo, OR_hi, 100 * SUCRA)), hjust = 0, size = 3.4) +
  coord_cartesian(clip = "off") + theme(plot.margin = margin(5, 150, 5, 5))
ggsave(sprintf("figures/bayes_forest_%s.png", tag), g, width = 9, height = 0.45 * nrow(fx) + 1.8, dpi = 300)

# league table (row vs column, OR)
lt <- relative.effect.table(res)
M <- matrix("", length(trts), length(trts), dimnames = list(lab[trts], lab[trts]))
for (i in trts) for (j in trts) if (i != j) { q <- quantile(exp(as.matrix(relative.effect(res, t1 = j, t2 = i)$samples)[, 1]), c(.5, .025, .975)); M[lab[i], lab[j]] <- sprintf("%.2f (%.2f to %.2f)", q[1], q[2], q[3]) } else M[lab[i], lab[j]] <- lab[i]
write.csv(M, sprintf("tables/bayes_league_%s.csv", tag))

# rankogram
rpl <- as.data.frame(as.table(rp)); names(rpl) <- c("treatment", "rank", "p")
g2 <- ggplot(rpl, aes(as.integer(rank), p)) + geom_col(fill = "#1f4e79") + facet_wrap(~ lab[as.character(treatment)]) +
  labs(x = "Rank (1 = highest pCR)", y = "Probability") + theme_minimal(base_size = 11)
ggsave(sprintf("figures/bayes_rankogram_%s.png", tag), g2, width = 10, height = 7, dpi = 300)

# node-splitting (only if loops exist)
ns <- if (tag != "main") NULL else tryCatch(with_parallel_chains(mtc.nodesplit(net, likelihood = "binom", link = "logit", linearModel = "random",
               n.adapt = 5000, n.iter = 30000, thin = 10, hy.prior = HY)), error = function(e) NULL)
if (!is.null(ns)) { nss <- summary(ns); sink(sprintf("tables/bayes_nodesplit_%s.txt", tag)); print(nss); sink()
  png(sprintf("figures/bayes_nodesplit_%s.png", tag), width = 9, height = 7, units = "in", res = 300); plot(nss); dev.off() }
saveRDS(list(res = res, net = net), sprintf("bayes_fit_%s.rds", tag))
cat("done", tag, "\n")
