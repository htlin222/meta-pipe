library(dplyr)
library(readr)
library(metafor)

# Expected columns in extraction.csv
# study_id, outcome_id, arm_label, n, mean, sd, events, total, outcome_type

raw <- read_csv(
  "../05_extraction/extraction.csv", show_col_types = FALSE,
  col_types = cols(study_id = col_character(), outcome_id = col_character(),
                   arm_label = col_character(), outcome_type = col_character())
)
stop_for_problems(raw)
.mp <- Sys.getenv("MP_RECORD_INPUTS", "../../../tooling/r/mp_record_inputs.R")  # A06.1 staleness record
if (file.exists(.mp)) source(.mp) else mp_record_inputs <- function(...) warning(
  "mp_record_inputs.R not found (set MP_RECORD_INPUTS): inputs not recorded, stage assertion A06.1 will fail")
mp_record_inputs("../05_extraction/extraction.csv")
required <- c("study_id", "outcome_id", "arm_label", "outcome_type")
missing <- setdiff(required, names(raw))
if (length(missing)) stop("Missing extraction columns: ", paste(missing, collapse = ", "))
if (!nrow(raw) || any(vapply(raw[required], function(x) anyNA(x) || any(!nzchar(trimws(x))), logical(1)))) {
  stop("Extraction must contain rows with nonempty study, outcome, arm and outcome type.")
}
if (any(!raw$outcome_type %in% c("continuous", "binary"))) {
  stop("outcome_type must be continuous or binary.")
}

for (outcome_type in unique(raw$outcome_type)) {
  rows <- raw[raw$outcome_type == outcome_type, ]
  fields <- if (outcome_type == "binary") c("events", "total") else c("n", "mean", "sd")
  missing <- setdiff(fields, names(rows))
  if (length(missing)) stop("Missing ", outcome_type, " columns: ", paste(missing, collapse = ", "))
  if (any(!vapply(rows[fields], function(x) is.numeric(x) && all(is.finite(x)), logical(1)))) {
    stop("Expected finite numeric values in ", paste(fields, collapse = ", "), ".")
  }
  if (outcome_type == "binary" &&
      any(rows$total <= 0 | rows$events < 0 | rows$events > rows$total |
          rows$total != floor(rows$total) | rows$events != floor(rows$events))) {
    stop("Binary rows require integer counts with 0 <= events <= total and total > 0.")
  }
  if (outcome_type == "continuous" && any(rows$n < 2 | rows$n != floor(rows$n) | rows$sd < 0)) {
    stop("Continuous rows require integer n >= 2 and sd >= 0.")
  }
}

pairs <- raw %>% group_by(study_id, outcome_id) %>%
  summarise(arms = n(), labels = n_distinct(arm_label), types = n_distinct(outcome_type), .groups = "drop")
if (any(pairs$arms != 2 | pairs$labels != 2 | pairs$types != 1)) {
  stop("Each study/outcome must have exactly two distinct arms of the same outcome type.")
}

continuous <- raw %>%
  filter(outcome_type == "continuous") %>%
  group_by(study_id, outcome_id) %>%
  mutate(arm_order = row_number()) %>%
  ungroup() %>%
  arrange(study_id, outcome_id, arm_order)

if (nrow(continuous) > 0) {

  cont_es <- escalc(
    measure = "SMD",
    m1i = continuous$mean[continuous$arm_order == 1],
    sd1i = continuous$sd[continuous$arm_order == 1],
    n1i = continuous$n[continuous$arm_order == 1],
    m2i = continuous$mean[continuous$arm_order == 2],
    sd2i = continuous$sd[continuous$arm_order == 2],
    n2i = continuous$n[continuous$arm_order == 2],
    slab = continuous$study_id[continuous$arm_order == 1]
  )
}

binary <- raw %>%
  filter(outcome_type == "binary") %>%
  group_by(study_id, outcome_id) %>%
  mutate(arm_order = row_number()) %>%
  ungroup() %>%
  arrange(study_id, outcome_id, arm_order)

if (nrow(binary) > 0) {

  bin_es <- escalc(
    measure = "RR",
    ai = binary$events[binary$arm_order == 1],
    n1i = binary$total[binary$arm_order == 1],
    ci = binary$events[binary$arm_order == 2],
    n2i = binary$total[binary$arm_order == 2],
    slab = binary$study_id[binary$arm_order == 1]
  )
}
