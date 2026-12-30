# =============================================================================
# nma_06_forest_plots.R — NMA Forest Plots
# =============================================================================
# Purpose: Generate forest plots by reference treatment at 300 DPI
# Input: net_re from nma_04_models.R
# Output: figures/nma_forest_*.png
# =============================================================================

source("nma_04_models.R")

# --- 1. Set reference treatment ---
# Change to your control/reference treatment
ref_treat <- net_re$reference.group
if (is.null(ref_treat)) {
  ref_treat <- sort(unique(c(nma_data$treat1, nma_data$treat2)))[1]
  cat("No reference group set. Using:", ref_treat, "\n")
}

# Which side of the null favours the treatment depends on the outcome. With lower
# values better (NMA_SMALL_VALUES = "desirable") an estimate left of the null favours
# the treatment; labelling the right side "Favours treatment" regardless reversed the
# reading of every harm or mortality outcome.
if (!NMA_SMALL_VALUES %in% c("desirable", "undesirable")) {
  stop("NMA_SMALL_VALUES must be 'desirable' or 'undesirable'.")
}
FAVOURS_LEFT  <- if (NMA_SMALL_VALUES == "desirable") "Favours treatment" else paste("Favours", ref_treat)
FAVOURS_RIGHT <- if (NMA_SMALL_VALUES == "desirable") paste("Favours", ref_treat) else "Favours treatment"

# --- 2. Forest plot: all treatments vs reference ---
cat("Generating forest plot vs", ref_treat, "...\n")

png(file.path(FIG_DIR, paste0("nma_forest_vs_", gsub(" ", "_", ref_treat), ".png")),
    width = 12, height = max(6, length(net_re$trts) * 0.8), units = "in", res = FIG_DPI)

forest(net_re,
       reference.group = ref_treat,
       sortvar = TE,
       smlab = paste("Treatments vs", ref_treat),
       drop.reference.group = TRUE,
       label.left  = FAVOURS_LEFT,
       label.right = FAVOURS_RIGHT)

dev.off()
cat("Forest plot saved.\n")

# --- 3. Forest plot: fixed vs random comparison ---
# Re-fit with both models for comparison
net_both <- netmeta(
  TE, seTE, treat1, treat2, studlab,
  data       = nma_data,
  sm         = NMA_SM,
  random     = TRUE,
  common     = TRUE,
  method.tau = "REML",
  reference.group = ref_treat
)

png(file.path(FIG_DIR, "nma_forest_fixed_vs_random.png"),
    width = 14, height = max(6, length(net_re$trts) * 0.8), units = "in", res = FIG_DPI)

forest(net_both,
       reference.group = ref_treat,
       sortvar = TE,
       drop.reference.group = TRUE)

dev.off()
cat("Fixed vs random forest plot saved.\n")

# --- 4. Direct-evidence forest plot for each comparison with head-to-head trials ---
# One file per comparison, holding the studies that compared that pair directly.
# (The earlier loop redrew the whole-network forest under each treatment's file name,
# so every "X vs reference" figure was the same picture.)
pair_key <- function(a, b) paste(pmin(a, b), pmax(a, b), sep = " vs ")
nma_data$.pair <- pair_key(nma_data$treat1, nma_data$treat2)
for (pk in unique(nma_data$.pair)) {
  sub <- nma_data[nma_data$.pair == pk, ]
  t1 <- sub$treat1[1]; t2 <- sub$treat2[1]
  flip <- sub$treat1 != t1                      # same pair entered the other way round
  sub$TE[flip] <- -sub$TE[flip]
  # Hartung-Knapp, never narrower than the conventional interval (adhoc.hakn.ci = "ci"), as in the
  # pairwise 03_models.R: with trials that agree closely the unmodified interval is far too
  # narrow [jackson2017; vanaert2019]. Choosing this correction is a pipeline setting.
  pw <- metagen(TE = sub$TE, seTE = sub$seTE, studlab = sub$studlab, sm = NMA_SM,
                method.tau = "REML", method.random.ci = if (nrow(sub) >= 3) "HK" else "classic",
                adhoc.hakn.ci = if (nrow(sub) >= 3) "ci" else "",
                common = FALSE, random = nrow(sub) > 1)
  fname <- file.path(FIG_DIR, paste0("nma_forest_direct_", gsub("[^A-Za-z0-9]+", "_", t1),
                                      "_vs_", gsub("[^A-Za-z0-9]+", "_", t2), ".png"))
  png(fname, width = 10, height = max(4, 2.5 + 0.35 * nrow(sub)), units = "in", res = FIG_DPI)
  forest(pw, smlab = paste(t1, "vs", t2, "(direct evidence)"),
         label.left  = if (NMA_SMALL_VALUES == "desirable") paste("Favours", t1) else paste("Favours", t2),
         label.right = if (NMA_SMALL_VALUES == "desirable") paste("Favours", t2) else paste("Favours", t1))
  dev.off()
}
nma_data$.pair <- NULL

cat("All NMA forest plots generated in", FIG_DIR, "\n")
