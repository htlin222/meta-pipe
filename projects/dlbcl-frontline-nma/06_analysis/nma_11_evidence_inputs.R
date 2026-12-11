# Inputs for the evidence profile (ma-network-meta-analysis/scripts/evidence_profile.py):
# frequentist random effects NMA of the contrast-level PFS data, effects vs R-CHOP and node-splitting.
# Writes tables/effects_vs_reference.csv and tables/netsplit.csv (netsplit is empty in a star network).
suppressPackageStartupMessages(library(netmeta))
d <- read.csv("nma_prepared_data.csv")
nm <- netmeta(TE, seTE, treat1, treat2, studlab, data = d, sm = "HR", common = FALSE, random = TRUE,
              reference.group = "RCHOP")
ref <- "RCHOP"; trts <- setdiff(nm$trts, ref)
kdir <- vapply(trts, function(t) length(unique(d$studlab[(d$treat1 == t & d$treat2 == ref) | (d$treat1 == ref & d$treat2 == t)])), integer(1))
vr <- data.frame(treatment = c(trts, ref), TE = c(nm$TE.random[trts, ref], 0), seTE = c(nm$seTE.random[trts, ref], NA),
                 lower = c(nm$lower.random[trts, ref], NA), upper = c(nm$upper.random[trts, ref], NA),
                 k_direct = c(kdir, NA), is_ref = c(rep(FALSE, length(trts)), TRUE))
write.csv(vr, "tables/effects_vs_reference.csv", row.names = FALSE)
ns <- tryCatch(netsplit(nm), error = function(e) NULL)
tab <- if (is.null(ns)) data.frame(comparison = character(), k = integer(), prop_direct = numeric(), p = numeric()) else
  { x <- data.frame(comparison = ns$random$comparison, k = ns$k, prop_direct = ns$prop.random, p = ns$compare.random$p); x[!is.na(x$p), ] }
write.csv(tab, "tables/netsplit.csv", row.names = FALSE)
print(transform(vr, HR = round(exp(TE), 2), lo = round(exp(lower), 2), hi = round(exp(upper), 2))[, c("treatment", "HR", "lo", "hi", "k_direct")])
