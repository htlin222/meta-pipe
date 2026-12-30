# =============================================================================
# nma_02_data_prep.R — Data Preparation for Network Meta-Analysis
# =============================================================================
# Purpose: Read extraction CSV, reshape to NMA format, validate network data
# Input: 05_extraction/extraction.csv
# Output: nma_data (contrast-based data frame ready for netmeta)
# =============================================================================

source("nma_01_setup.R")

# --- 1. Read extraction data ---
extraction <- read_csv("../05_extraction/extraction.csv", show_col_types = FALSE)
.mp <- Sys.getenv("MP_RECORD_INPUTS", "../../../tooling/r/mp_record_inputs.R")  # A06.1 staleness record
if (file.exists(.mp)) source(.mp) else mp_record_inputs <- function(...) warning(
  "mp_record_inputs.R not found (set MP_RECORD_INPUTS): inputs not recorded, stage assertion A06.1 will fail")
mp_record_inputs("../05_extraction/extraction.csv")

cat("Studies loaded:", nrow(extraction), "\n")
cat("Columns:", paste(names(extraction), collapse = ", "), "\n")

# --- 2. Prepare contrast-based data ---
# Option A: Data already in contrast format (TE, seTE, treat1, treat2)
# Uncomment and adapt column names. Do NOT filter out rows with a missing TE or seTE here: step 4
# finds them, and a study that cannot be analysed has to be excluded on the record
# (NMA_DROP_INCOMPLETE, below).
#
# nma_data <- extraction %>%
#   select(
#     studlab  = study_id,
#     treat1   = treatment_1,
#     treat2   = treatment_2,
#     TE       = effect_estimate,    # log-scale for RR/OR/HR
#     seTE     = standard_error
#   )

# Option B: Data in arm-based format (events + totals per arm)
# Use pairwise() to convert:
#
# nma_data <- pairwise(
#   treat = treatment,
#   event = events,
#   n     = total_n,
#   studlab = study_id,
#   data  = extraction,
#   sm    = "RR"         # "RR", "OR", "RD", "MD", "SMD"
# )

# --- 3. Validate data ---
cat("\n--- Data Summary ---\n")
cat("Number of contrasts:", nrow(nma_data), "\n")
cat("Unique studies:", length(unique(nma_data$studlab)), "\n")
cat("Unique treatments:", length(unique(c(nma_data$treat1, nma_data$treat2))), "\n")
cat("Treatments:", paste(sort(unique(c(nma_data$treat1, nma_data$treat2))), collapse = ", "), "\n")

# --- 4. Check for missing data ---
# A contrast without a usable effect and standard error cannot enter the analysis. This step used
# to warn and write the file all the same (netmeta then leaves such rows out with a warning of its
# own, and a treatment whose only trial is among them is gone from the network), and the Option A
# template filtered the rows out before this check, so it could never fire. Now the run stops and
# names the rows. To leave them out on purpose, set NMA_DROP_INCOMPLETE <- TRUE (in
# nma_01_setup.R): they are then listed in nma_excluded_contrasts.csv, with any treatment that
# leaves the network with them, and have to be reported with the excluded studies.
num <- function(x) suppressWarnings(as.numeric(as.character(x)))
te_num <- num(nma_data$TE); se_num <- num(nma_data$seTE)
reason <- ifelse(!is.finite(te_num), "TE missing or not a number",
          ifelse(!is.finite(se_num), "seTE missing or not a number",
          ifelse(se_num <= 0, "seTE not positive", NA_character_)))
missing_te   <- sum(!is.finite(te_num))
missing_se   <- sum(!is.finite(se_num))
cat("\nMissing or non-numeric TE:", missing_te, "\n")
cat("Missing or non-numeric seTE:", missing_se, "\n")
cat("seTE not positive:", sum(is.finite(se_num) & se_num <= 0), "\n")

bad <- which(!is.na(reason))
excluded_contrasts <- data.frame(studlab = as.character(nma_data$studlab[bad]), treat1 = as.character(nma_data$treat1[bad]),
                                 treat2 = as.character(nma_data$treat2[bad]), TE = as.character(nma_data$TE[bad]),
                                 seTE = as.character(nma_data$seTE[bad]), reason = reason[bad], stringsAsFactors = FALSE)
if (length(bad)) {
  trts_all  <- unique(c(as.character(nma_data$treat1), as.character(nma_data$treat2)))
  trts_kept <- unique(c(as.character(nma_data$treat1[-bad]), as.character(nma_data$treat2[-bad])))
  trts_lost <- setdiff(trts_all, trts_kept)
  listing <- paste(sprintf("%s (%s vs %s): %s", excluded_contrasts$studlab, excluded_contrasts$treat1,
                           excluded_contrasts$treat2, excluded_contrasts$reason), collapse = "; ")
  if (!isTRUE(get0("NMA_DROP_INCOMPLETE", ifnotfound = FALSE))) {
    stop(length(bad), " contrast(s) cannot be analysed: ", listing, ". ",
         if (length(trts_lost)) paste0("Without them ", paste(trts_lost, collapse = ", "), " would not be in the network. ") else "",
         "Complete the extraction, or set NMA_DROP_INCOMPLETE <- TRUE to exclude them on the record. ",
         "nma_prepared_data.csv was not written.", call. = FALSE)
  }
  nma_data <- nma_data[-bad, , drop = FALSE]
  message("EXCLUDED ", length(bad), " contrast(s) (NMA_DROP_INCOMPLETE): ", listing,
          ". Listed in nma_excluded_contrasts.csv; report them with the excluded studies.")
  if (length(trts_lost)) message("Treatment(s) no longer in the network: ", paste(trts_lost, collapse = ", "))
}
nma_data$TE <- num(nma_data$TE); nma_data$seTE <- num(nma_data$seTE)
# written on every run (no rows when nothing was excluded), so a list from an earlier run cannot stay behind
write_csv(excluded_contrasts, "nma_excluded_contrasts.csv")

# --- 5. Save prepared data ---
write_csv(nma_data, "nma_prepared_data.csv")
cat("\nPrepared data saved to nma_prepared_data.csv\n")
