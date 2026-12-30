# Consistency checks for the extraction sheet. Lists every problem, then stops.
#
# The same rules as 02_effect_sizes.R, so a sheet that passes here is one the models
# accept. The earlier version checked three things (study_id not NA, sd >= 0, n > 0)
# and passed a sheet with an empty study_id (read as "", not NA), 150 events among 100
# participants, negative events, a total of 0 and studies with one arm.
raw <- read.csv("../05_extraction/extraction.csv", stringsAsFactors = FALSE, na.strings = c("", "NA"))
.mp <- Sys.getenv("MP_RECORD_INPUTS", "../../../tooling/r/mp_record_inputs.R")  # A06.1 staleness record
if (file.exists(.mp)) source(.mp) else mp_record_inputs <- function(...) warning(
  "mp_record_inputs.R not found (set MP_RECORD_INPUTS): inputs not recorded, stage assertion A06.1 will fail")
mp_record_inputs("../05_extraction/extraction.csv")

problems <- character()
flag <- function(bad, what) {
  if (any(bad, na.rm = TRUE)) {
    problems <<- c(problems, sprintf("%s (rows %s)", what, paste(which(bad) + 1, collapse = ", ")))   # +1: header line
  }
}

required <- c("study_id", "outcome_id", "arm_label", "outcome_type")
missing_columns <- setdiff(required, names(raw))
if (length(missing_columns)) stop("Missing extraction columns: ", paste(missing_columns, collapse = ", "))
if (!nrow(raw)) stop("extraction.csv has no rows.")

for (column in required) flag(is.na(raw[[column]]) | !nzchar(trimws(raw[[column]])), paste(column, "is empty"))
flag(!raw$outcome_type %in% c("continuous", "binary"), "outcome_type is not continuous or binary")

number <- function(column) {
  if (!column %in% names(raw)) return(rep(NA_real_, nrow(raw)))
  suppressWarnings(as.numeric(raw[[column]]))
}
is_binary <- raw$outcome_type %in% "binary"
is_continuous <- raw$outcome_type %in% "continuous"
whole <- function(x) !is.na(x) & x == floor(x)

events <- number("events"); total <- number("total")
flag(is_binary & (is.na(events) | is.na(total)), "binary row without numeric events and total")
flag(is_binary & !is.na(events) & !is.na(total) &
       (total <= 0 | events < 0 | events > total | !whole(events) | !whole(total)),
     "binary row needs integer counts with 0 <= events <= total and total > 0")

n <- number("n"); mean_value <- number("mean"); sd_value <- number("sd")
flag(is_continuous & (is.na(n) | is.na(mean_value) | is.na(sd_value)), "continuous row without numeric n, mean and sd")
flag(is_continuous & !is.na(n) & (n < 2 | !whole(n)), "continuous row needs integer n >= 2")
flag(is_continuous & !is.na(sd_value) & sd_value < 0, "sd is negative")

# Exactly two distinct arms of one outcome type per study and outcome.
key <- paste(raw$study_id, raw$outcome_id, sep = " / ")
arms <- tapply(raw$arm_label, key, function(x) c(length(x), length(unique(x))))
types <- tapply(raw$outcome_type, key, function(x) length(unique(x)))
bad_pairs <- names(arms)[vapply(arms, function(a) a[1] != 2 || a[2] != 2, logical(1)) | types != 1]
if (length(bad_pairs)) {
  problems <- c(problems, paste0("not exactly two distinct arms of one outcome type: ", paste(bad_pairs, collapse = "; ")))
}

if (length(problems)) {
  stop("extraction.csv failed validation:\n  - ", paste(problems, collapse = "\n  - "), call. = FALSE)
}
cat(sprintf("extraction.csv passed validation: %d rows, %d studies, %d outcomes.\n",
            nrow(raw), length(unique(raw$study_id)), length(unique(raw$outcome_id))))
