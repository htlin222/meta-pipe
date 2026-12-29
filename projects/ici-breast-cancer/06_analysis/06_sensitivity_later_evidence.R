#!/usr/bin/env Rscript
# Sensitivity analyses of EFS, OS and pCR to evidence outside the main analysis. Run from 06_analysis/.
#   earlier    : GeparNuevo at 43.7 months instead of 86.4 months
#   neotrip    : NeoTRIPaPDL1 EFS, reported only at a conference (CI derived from the P value)
#   gepardouze : NSABP B-59/GeparDouze, published after the search (September 2026); not screened or
#                assessed for risk of bias, so it is not part of the main analysis
suppressPackageStartupMessages({ library(meta); library(readr) })
d <- read_csv("../05_extraction/round-02_survival_sensitivity.csv", show_col_types = FALSE)
pool <- function(x) metagen(log(x$hr), (log(x$hi) - log(x$lo)) / (2 * 1.96), studlab = x$trial, sm = "HR",
                            common = FALSE, random = TRUE, method.tau = "REML", method.random.ci = "HK")
row <- function(outcome, analysis, m) data.frame(outcome, analysis, k = m$k, measure = m$sm,
  estimate = round(exp(m$TE.random), 2), lo = round(exp(m$lower.random), 2), hi = round(exp(m$upper.random), 2),
  p = round(m$pval.random, 4), I2 = round(100 * m$I2, 1))
sets <- list("Main analysis" = "main", "GeparNuevo at 43.7 months" = c("main", "earlier"),
             "Plus NeoTRIPaPDL1" = c("main", "neotrip"), "Plus GeparDouze" = c("main", "gepardouze"),
             "Plus NeoTRIPaPDL1 and GeparDouze" = c("main", "neotrip", "gepardouze"))
out <- list()
for (o in c("EFS", "OS")) for (s in names(sets)) {
  x <- d[d$outcome == o & d$role %in% sets[[s]], ]
  if ("earlier" %in% sets[[s]]) x <- x[!(x$trial == "GeparNuevo" & x$role == "main"), ]
  if (!all(sets[[s]] %in% x$role)) next
  out[[length(out) + 1]] <- row(o, s, pool(x))
}
p <- read_csv("../05_extraction/pairwise_input.csv", show_col_types = FALSE)
names(p) <- tolower(names(p))
bin <- function(q) metabin(q$e1, q$n1, q$e2, q$n2, sm = "RR", method = "MH", common = FALSE, random = TRUE,
                           method.tau = "REML", method.random.ci = "HK")
q <- data.frame(e1 = p[[2]], n1 = p[[3]], e2 = p[[4]], n2 = p[[5]])
out[[length(out) + 1]] <- row("pCR", "Main analysis", bin(q))
# GeparDouze pCR 63.3% of 773 and 57.0% of 777
out[[length(out) + 1]] <- row("pCR", "Plus GeparDouze", bin(rbind(q, data.frame(e1 = 489, n1 = 773, e2 = 443, n2 = 777))))
res <- do.call(rbind, out)
print(res)
write_csv(res, "tables/sensitivity_later_evidence.csv")
