library(dplyr)

# Basic consistency checks for extracted data
raw <- read.csv("../05_extraction/extraction.csv")
.mp <- Sys.getenv("MP_RECORD_INPUTS", "../../../tooling/r/mp_record_inputs.R")  # A06.1 staleness record
if (file.exists(.mp)) source(.mp) else mp_record_inputs <- function(...) warning(
  "mp_record_inputs.R not found (set MP_RECORD_INPUTS): inputs not recorded, stage assertion A06.1 will fail")
mp_record_inputs("../05_extraction/extraction.csv")

stopifnot(!any(is.na(raw$study_id)))

# Example range checks
if ("sd" %in% names(raw)) {
  stopifnot(all(raw$sd[!is.na(raw$sd)] >= 0))
}

if ("n" %in% names(raw)) {
  stopifnot(all(raw$n[!is.na(raw$n)] > 0))
}
