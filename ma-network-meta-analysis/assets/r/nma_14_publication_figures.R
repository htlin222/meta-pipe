# =============================================================================
# nma_14_publication_figures.R — Journal-style NMA figures + automated QC (nmakit)
# =============================================================================
# Purpose : One call that fits the frequentist NMA (netmeta, REML) and renders
#           publication-ready figures in a journal house style (Lancet / BMJ),
#           with a pixel-level figure QC loop, quality flags, CINeMA-style
#           pre-assessment and draft methods/results text.
# Paradigm: Frequentist. In this pipeline Bayesian gemtc stays PRIMARY
#           (nma_04); these figures serve the frequentist sensitivity analysis
#           (supplement), or the main text when the protocol is frequentist.
# Engine  : ma-network-meta-analysis/assets/nmakit/nmakit.R
# Output  : 06_analysis/nmakit/  (never overwrites nma_03..nma_10 outputs)
#   figures/fig1_network.*  fig2_league.*  fig3_forest.*  fig4_beading.*
#   figures/figS1_netsplit.* figS2_rankogram.* figS3_funnel.*  contact_sheet.png
#   tables/league_table.{csv,xlsx} ranking.csv effects_vs_reference.csv
#          netsplit.csv cinema_preassessment.csv
#   report.md  summary.json  nma_fit.rds
# Run from: projects/<project-name>/06_analysis/
# =============================================================================

# --- 1. Locate nmakit (repo layout: projects/<name>/06_analysis -> repo root) ---
nmakit_dir <- Sys.getenv("NMAKIT_DIR", "")
if (!nzchar(nmakit_dir)) {
  cand <- c(file.path("..", "..", "..", "ma-network-meta-analysis", "assets", "nmakit"),
            file.path("ma-network-meta-analysis", "assets", "nmakit"))
  nmakit_dir <- cand[file.exists(file.path(cand, "nmakit.R"))][1]
}
if (is.na(nmakit_dir)) stop("nmakit not found: set NMAKIT_DIR to ma-network-meta-analysis/assets/nmakit")
source(file.path(nmakit_dir, "nmakit.R"))

# --- 2. Settings: reuse the single source of truth from nma_01_setup.R ---------
# (NMA_SM / NMA_REF_TREAT / NMA_SMALL_VALUES). Define them here only if this script
# is run on its own.
if (!exists("NMA_SM"))           NMA_SM           <- "HR"
if (!exists("NMA_REF_TREAT"))    NMA_REF_TREAT    <- NULL
if (!exists("NMA_SMALL_VALUES")) NMA_SMALL_VALUES <- "desirable"
if (!exists("NMA_FIG_STYLE"))    NMA_FIG_STYLE    <- "lancet"     # "lancet" | "bmj" | "heat"
if (!exists("NMA_OUTCOME"))      NMA_OUTCOME      <- "Primary outcome"
if (!exists("NMA_MID"))          NMA_MID          <- NULL         # e.g. 0.8 (HR) or 0.5 (MD) for imprecision
if (!exists("NMA_JOURNAL_COL"))  NMA_JOURNAL_COL  <- "double"     # "single" | "onehalf" | "double"

# --- 3. Input: prepared contrast data first, else the extraction sheet ---------
# nmakit auto-detects arm-level (long/wide) or contrast-level data, and effect + 95% CI
# columns (est/lci/uci). For other column names pass `columns = list(...)`,
# e.g. list(study = "trial", treat1 = "intervention", treat2 = "comparator",
#           est = "pfs_hr", lci = "pfs_hr_lci", uci = "pfs_hr_uci").
input <- c("nma_prepared_data.csv",
           file.path("..", "05_extraction", "round-01", "extraction.csv"),
           file.path("..", "05_extraction", "extraction.csv"))
input <- input[file.exists(input)][1]
if (is.na(input)) stop("No NMA input found (nma_prepared_data.csv or 05_extraction/extraction.csv)")
cat("nmakit input:", input, "\n")

# --- 4. Run -------------------------------------------------------------------
res <- nma_run(
  input,
  sm           = NMA_SM,
  reference    = NMA_REF_TREAT,
  small_values = NMA_SMALL_VALUES,
  outcome      = NMA_OUTCOME,
  mid          = NMA_MID,
  style        = NMA_FIG_STYLE,
  journal      = NMA_JOURNAL_COL,
  formats      = c("pdf", "png", "tiff"),   # vector + 600-dpi raster (QA threshold: >= 300 dpi)
  dpi          = 600,
  outdir       = "nmakit"
)

# --- 5. Report ------------------------------------------------------------------
s <- res$summary
cat("\nStatus:", s$status, "| model:", s$model, s$sm, "| reference:", s$reference, "\n")
cat("Quality flags:\n"); print(unlist(s$flags))
if (length(s$issues)) { cat("Data issues:\n"); cat(paste0(" - ", s$issues), sep = "\n") }
cat("Figure QC:\n"); print(s$figure_qc[, c("figure", "pass", "clipped_edges", "width_in", "height_in")])
cat("\nReview nmakit/figures/contact_sheet.png, then nmakit/report.md (draft methods/results, legends).\n")
if (s$status != "ok") cat("Some figures need attention: re-run with figure options only (cached fit), e.g. scale = list(network = 1.2).\n")
