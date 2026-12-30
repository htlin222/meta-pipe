library(dplyr)
library(readr)
library(gtsummary)

# Study summary: one row per study and outcome, then a summary by outcome type.
# Outputs: tables/study_summary.csv (the rows), tables/study_summary.html (the summary).
#
# The earlier version did not run: gtsave() belongs to gt, which was not loaded, and a
# gtsummary table has to go through as_gt() first. The table it would have saved was
# also wrong. It counted distinct (study, n) rows, so a study with arms of 50 and 200
# counted twice and one with arms of 100 and 100 once, and it read arm size from `n`,
# which is empty on binary rows (those carry `total`).
raw <- read_csv(
  "../05_extraction/extraction.csv", show_col_types = FALSE,
  col_types = cols(study_id = col_character(), outcome_id = col_character(), outcome_type = col_character())
)
.mp <- Sys.getenv("MP_RECORD_INPUTS", "../../../tooling/r/mp_record_inputs.R")  # A06.1 staleness record
if (file.exists(.mp)) source(.mp) else mp_record_inputs <- function(...) warning(
  "mp_record_inputs.R not found (set MP_RECORD_INPUTS): inputs not recorded, stage assertion A06.1 will fail")
mp_record_inputs("../05_extraction/extraction.csv")
if (!all(c("study_id", "outcome_id", "outcome_type") %in% names(raw))) {
  stop("extraction.csv needs study_id, outcome_id and outcome_type.")
}
for (column in c("n", "total")) if (!column %in% names(raw)) raw[[column]] <- NA_real_
# Arm size: `total` on binary rows, `n` on continuous rows.
raw$arm_n <- ifelse(raw$outcome_type == "binary", raw$total, raw$n)
if (anyNA(raw$arm_n)) {
  bad <- unique(paste(raw$study_id, raw$outcome_id, sep = " / ")[is.na(raw$arm_n)])
  stop("No arm size (total for binary, n for continuous rows) in: ", paste(bad, collapse = "; "))
}

study_table <- raw %>%
  group_by(outcome_type, outcome_id, study_id) %>%
  summarise(arms = n(), participants = sum(arm_n), .groups = "drop")

dir.create("tables", showWarnings = FALSE)
write_csv(study_table, "tables/study_summary.csv")

# Each row is one study, so the column header "N" is the number of studies.
summary_tbl <- study_table %>%
  select(outcome_type, arms, participants) %>%
  tbl_summary(
    by = outcome_type,
    type = list(arms ~ "continuous", participants ~ "continuous"),
    statistic = list(arms ~ "{sum}", participants ~ "{sum}; median {median} ({min} to {max})"),
    label = list(arms ~ "Arms, total", participants ~ "Participants, total; per study median (range)")
  ) %>%
  modify_header(all_stat_cols() ~ "**{level}**  \nstudies = {n}") %>%
  bold_labels()

gt::gtsave(as_gt(summary_tbl), "tables/study_summary.html")
