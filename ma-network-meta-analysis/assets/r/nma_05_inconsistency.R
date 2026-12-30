# =============================================================================
# nma_05_inconsistency.R — Transitivity & Consistency Assessment
# =============================================================================
# Purpose: Assess NMA assumptions via design decomposition, heat plot,
#          and node-splitting
# Input: net_re from nma_04_models.R
# Output: figures/netheat.png, inconsistency test results
# =============================================================================

source("nma_04_models.R")

# --- 1. Global inconsistency test (Q decomposition) ---
cat("=== Design Decomposition (Consistency Assessment) ===\n")
dd <- decomp.design(net_re)
print(dd)

# Rows are read by name. netmeta orders them Total / Within designs / Between designs;
# reading the second row as "between designs" tested heterogeneity, not inconsistency
# [krahn2013; higgins2012].
qd <- dd$Q.decomp
stopifnot(all(c("Total", "Within designs", "Between designs") %in% rownames(qd)))
q_row <- function(r) sprintf("%.2f (df = %d, p = %s)", qd[r, "Q"], qd[r, "df"], format.pval(qd[r, "pval"], digits = 3))
cat("\nQ_total:", q_row("Total"), "\n")
cat("Q_within-designs (heterogeneity):", q_row("Within designs"), "\n")
cat("Q_between-designs (inconsistency):", q_row("Between designs"), "\n")
p_between <- qd["Between designs", "pval"]

if (is.na(p_between)) {
  cat("No closed loop: between-designs inconsistency cannot be tested in this network.\n")
} else if (p_between < 0.05) {
  warning("Significant between-designs inconsistency detected (p < 0.05).")
  cat("Consider investigating sources of inconsistency.\n")
} else {
  cat("No significant between-designs inconsistency detected.\n")
}

# NOTE (Brignardello-Petersen et al. 2018): Global inconsistency tests
# (design decomposition, Lu-Ades model) are frequently underpowered.
# A non-significant p-value does NOT confirm coherence across all comparisons.
# Always interpret the node-splitting (local) results below as the primary
# evidence for incoherence assessment per comparison.
# See: ma-network-meta-analysis/references/nma-grade-certainty-workflow.md

# --- 2. Net heat plot ---
cat("\nGenerating net heat plot...\n")
png(file.path(FIG_DIR, "netheat.png"),
    width = FIG_WIDTH, height = FIG_HEIGHT, units = "in", res = FIG_DPI)

netheat(net_re, random = TRUE)

dev.off()
cat("Net heat plot saved to", file.path(FIG_DIR, "netheat.png"), "\n")

# --- 3. Node-splitting (direct vs indirect evidence) ---
cat("\n=== Node-Splitting (Local Inconsistency) ===\n")
ns <- netsplit(net_re)
print(ns)

# Identify comparisons with significant inconsistency
cat("\n--- Comparisons with significant inconsistency (p < 0.10) ---\n")
# A netsplit object has no as.data.frame method; the direct, indirect and difference
# estimates sit in separate data frames (back-calculation method [konig2013; dias2010]).
netsplit_table <- function(ns) {
  data.frame(
    comparison = ns$comparison,
    k_direct   = ns$k,
    TE.nma      = ns$random$TE,
    TE.direct   = ns$direct.random$TE,
    TE.indirect = ns$indirect.random$TE,
    diff        = ns$compare.random$TE,
    p.value     = ns$compare.random$p,
    stringsAsFactors = FALSE)
}
ns_df <- netsplit_table(ns)
testable <- ns_df[!is.na(ns_df$p.value), ]
cat("Comparisons with both direct and indirect evidence:", nrow(testable), "of", nrow(ns_df), "\n")
sig_inconsistency <- testable[testable$p.value < 0.10, ]
if (nrow(testable) == 0) {
  cat("No comparison has both direct and indirect evidence: local inconsistency cannot be assessed.\n")
} else if (nrow(sig_inconsistency) > 0) {
  print(sig_inconsistency)
} else {
  cat("No comparison with direct-indirect disagreement at p < 0.10 (low power: not evidence of consistency).\n")
}
write_csv(ns_df, file.path(TBL_DIR, "nma_node_splitting.csv"))

# --- 4. Forest plot of node-splitting results ---
png(file.path(FIG_DIR, "netsplit_forest.png"),
    width = 12, height = max(8, nrow(ns_df) * 0.5), units = "in", res = FIG_DPI)

forest(ns)

dev.off()
cat("Node-splitting forest plot saved to", file.path(FIG_DIR, "netsplit_forest.png"), "\n")

# --- 5. Save inconsistency report ---
sink("nma_inconsistency_report.txt")
cat("=== NMA Inconsistency Assessment ===\n\n")
cat("--- Design Decomposition ---\n")
print(dd)
cat("\n--- Node-Splitting ---\n")
print(ns)
sink()
cat("\nInconsistency report saved to nma_inconsistency_report.txt\n")
