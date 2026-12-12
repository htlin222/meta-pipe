library(dplyr)
library(readr)
library(gtsummary)

raw <- read_csv("../05_extraction/extraction.csv", show_col_types = FALSE)
.mp <- Sys.getenv("MP_RECORD_INPUTS", "../../../tooling/r/mp_record_inputs.R")  # A06.1 staleness record
if (file.exists(.mp)) source(.mp) else mp_record_inputs <- function(...) warning(
  "mp_record_inputs.R not found (set MP_RECORD_INPUTS): inputs not recorded, stage assertion A06.1 will fail")
mp_record_inputs("../05_extraction/extraction.csv")

study_table <- raw %>%
  distinct(study_id, outcome_id, outcome_type, n, .keep_all = FALSE) %>%
  select(study_id, outcome_id, outcome_type, n)

summary_tbl <- study_table %>%
  tbl_summary(by = outcome_type) %>%
  bold_labels()

gtsave(summary_tbl, "tables/study_summary.html")
