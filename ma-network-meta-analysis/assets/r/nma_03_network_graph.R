# =============================================================================
# nma_03_network_graph.R — Network Geometry Visualization
# =============================================================================
# Purpose: Visualize network structure, check connectivity
# Input: nma_data from nma_02_data_prep.R
# Output: figures/network_graph.png, connectivity report
# =============================================================================

source("nma_02_data_prep.R")

# --- 1. Check network connectivity ---
nc <- netconnection(treat1, treat2, studlab, data = nma_data)
cat("Network connectivity:\n")
print(nc)

if (nc$n.subnets > 1) {
  cat("Sub-networks:\n")
  print(nc$subnet)
  cat("\nNMA requires a connected network. Consider:\n")
  cat("  1. Adding multi-arm studies that bridge sub-networks\n")
  cat("  2. Removing disconnected treatments\n")
  cat("  3. Using component NMA (analyze sub-networks separately)\n")
  # stop here, with the advice above, not two lines later inside netmeta()
  stop("DISCONNECTED NETWORK: ", nc$n.subnets, " sub-networks. No network graph or model is produced.", call. = FALSE)
} else {
  cat("Network is fully connected (single component).\n")
}

# --- 2. Network graph (basic) ---
png(file.path(FIG_DIR, "network_graph.png"),
    width = FIG_WIDTH, height = FIG_HEIGHT, units = "in", res = FIG_DPI)

# netgraph(multiarm = TRUE) fails on a network without a multi-arm study ("replacement has 1 row,
# data has 0"), so the shading is asked for only when there is one
has_multiarm <- any(table(nma_data$studlab) > 1)
netgraph(
  netmeta(TE, seTE, treat1, treat2, studlab, data = nma_data,
          sm = NMA_SM, random = TRUE, method.tau = "REML"),
  seq = "optimal",
  number.of.studies = TRUE,
  cex.points = 3,
  col.points = "steelblue",
  col = "grey60",
  plastic = FALSE,
  thickness = "number.of.studies",
  multiarm = has_multiarm,
  col.multiarm = "purple",
  points = TRUE
)

dev.off()
cat("Network graph saved to", file.path(FIG_DIR, "network_graph.png"), "\n")

# --- 3. Network graph (ggplot2 alternative for customization) ---
# Extract edge/node data for custom plotting if needed
treatments <- sort(unique(c(nma_data$treat1, nma_data$treat2)))
n_treatments <- length(treatments)

# Counts are of studies, not of contrast rows. A three-arm trial has three rows and two of
# them name the same arm, so counting rows gave that treatment one study too many; "B vs A"
# and "A vs B" are the same comparison, so the pair is put in one order before counting.
edge_counts <- nma_data %>%
  mutate(a = pmin(as.character(treat1), as.character(treat2)),
         b = pmax(as.character(treat1), as.character(treat2))) %>%
  group_by(treat1 = a, treat2 = b) %>%
  summarise(n_studies = n_distinct(studlab), .groups = "drop")

node_counts <- nma_data %>%
  mutate(treat1 = as.character(treat1), treat2 = as.character(treat2)) %>%
  tidyr::pivot_longer(cols = c(treat1, treat2), values_to = "treatment") %>%
  group_by(treatment) %>%
  summarise(n_studies = n_distinct(studlab), .groups = "drop")

cat("\n--- Edge Summary ---\n")
print(as.data.frame(edge_counts))
cat("\n--- Node Summary ---\n")
print(as.data.frame(node_counts))
