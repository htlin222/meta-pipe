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

# --- 2. Settings: the single source of truth is nma_01_setup.R ------------------
# (NMA_SM / NMA_REF_TREAT / NMA_SMALL_VALUES). This script does not source nma_01 (that would
# run renv and the package installs), so it takes each setting from, in this order:
#   1. a value already defined in the session (source("nma_01_setup.R") was run before),
#   2. the environment variable of the same name,
#   3. the assignment in nma_01_setup.R next to this script, read without running the file.
# The effect measure and the direction of benefit have no default: run on its own, this script
# used to analyse every outcome as "HR" with lower values desirable, whatever nma_01 said, and
# ranked the worst treatment first for an outcome where higher is better.
nma14_setting <- function(name, setup = "nma_01_setup.R") {
  if (exists(name, envir = globalenv(), inherits = FALSE)) return(list(value = get(name, envir = globalenv()), from = "session"))
  v <- Sys.getenv(name, "")
  if (nzchar(v)) return(list(value = v, from = "environment variable"))
  if (file.exists(setup)) for (e in as.list(parse(setup, keep.source = FALSE))) {
    if (is.call(e) && length(e) == 3 && (identical(e[[1]], as.name("<-")) || identical(e[[1]], as.name("="))) &&
        identical(e[[2]], as.name(name)))
      return(list(value = eval(e[[3]], envir = globalenv()), from = setup))
  }
  NULL
}
for (nm in c("NMA_SM", "NMA_REF_TREAT", "NMA_SMALL_VALUES")) {
  got <- nma14_setting(nm)
  if (is.null(got)) {
    if (nm == "NMA_REF_TREAT") { NMA_REF_TREAT <- NULL; next }     # nmakit chooses and reports the reference
    stop(nm, " is not set. Define it in nma_01_setup.R in this folder, or set the environment variable ", nm,
         if (nm == "NMA_SMALL_VALUES") " ('desirable' when lower values are better, 'undesirable' when higher values are better)" else " (e.g. OR, RR, HR, MD, SMD)",
         ". It is never assumed.", call. = FALSE)
  }
  assign(nm, got$value)
  cat(sprintf("%s = %s (from %s)\n", nm, if (is.null(got$value)) "NULL" else as.character(got$value), got$from))
}
if (!NMA_SMALL_VALUES %in% c("desirable", "undesirable")) {
  stop("NMA_SMALL_VALUES must be 'desirable' or 'undesirable', not '", NMA_SMALL_VALUES, "'.", call. = FALSE)
}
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
