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

# --- One model pools one outcome ------------------------------------------------
# Pooling rows of different outcomes (for example response and death) in one model
# gives an estimate of nothing. Name the outcome with MA_OUTCOME_ID when the sheet
# holds more than one outcome of the same type.
outcome_sel <- Sys.getenv("MA_OUTCOME_ID", "")
if (nzchar(outcome_sel)) {
  if (!outcome_sel %in% raw$outcome_id) {
    stop("MA_OUTCOME_ID '", outcome_sel, "' is not in extraction.csv (found: ",
         paste(unique(raw$outcome_id), collapse = ", "), ").")
  }
  raw <- raw[raw$outcome_id == outcome_sel, ]
}
per_type <- tapply(raw$outcome_id, raw$outcome_type, function(x) length(unique(x)))
if (any(per_type > 1)) {
  stop("extraction.csv holds more than one ", names(per_type)[per_type > 1][1],
       " outcome (", paste(unique(raw$outcome_id), collapse = ", "),
       "). Set MA_OUTCOME_ID to the outcome this model pools.")
}

# --- Which arm is the comparator ------------------------------------------------
# The sign of every effect depends on it, so it is never read from row order.
# 1. an `arm_role` column (intervention / control), else
# 2. MA_CONTROL_ARM, the exact comparator label, else
# 3. a label that reads as a comparator (placebo, control, usual care ...).
# A study in which exactly one comparator arm cannot be found stops the script.
control_label <- trimws(Sys.getenv("MA_CONTROL_ARM", ""))
if ("arm_role" %in% names(raw)) {
  role <- tolower(trimws(raw$arm_role))
  if (any(!role %in% c("intervention", "control"))) {
    stop("arm_role must be 'intervention' or 'control' on every row.")
  }
  raw$is_control <- role == "control"
} else if (nzchar(control_label)) {
  raw$is_control <- tolower(trimws(raw$arm_label)) == tolower(control_label)
} else {
  raw$is_control <- grepl(
    "placebo|control|comparator|usual care|standard( of)? care|sham|no treatment|observation|watchful|best supportive",
    raw$arm_label, ignore.case = TRUE)
}
n_control <- tapply(raw$is_control, paste(raw$study_id, raw$outcome_id, sep = " / "), sum)
if (any(n_control != 1)) {
  stop("Cannot tell the comparator arm in: ", paste(names(n_control)[n_control != 1], collapse = "; "),
       ". Add an arm_role column (intervention / control) or set MA_CONTROL_ARM to the comparator label.")
}
# arm_order 1 = intervention, 2 = comparator: effects are intervention vs comparator.
raw$arm_order <- ifelse(raw$is_control, 2L, 1L)

continuous <- raw %>%
  filter(outcome_type == "continuous") %>%
  arrange(study_id, outcome_id, arm_order)

if (nrow(continuous) > 0) {

  # Arm-level data kept for the tests in 08_bias.R that need more than (yi, vi).
  cont_arms <- data.frame(
    study = continuous$study_id[continuous$arm_order == 1],
    m1i = continuous$mean[continuous$arm_order == 1],
    sd1i = continuous$sd[continuous$arm_order == 1],
    n1i = continuous$n[continuous$arm_order == 1],
    m2i = continuous$mean[continuous$arm_order == 2],
    sd2i = continuous$sd[continuous$arm_order == 2],
    n2i = continuous$n[continuous$arm_order == 2]
  )
  cont_es <- escalc(measure = "SMD", m1i = m1i, sd1i = sd1i, n1i = n1i,
                    m2i = m2i, sd2i = sd2i, n2i = n2i, data = cont_arms, slab = study)
  # escalc() turns an effect it cannot compute (SD 0 in both arms: the SMD divides by
  # zero) into NA with a warning, and metagen() then pools the remaining studies
  # without a word. A study never leaves the model unrecorded.
  bad <- !is.finite(cont_es$yi) | !is.finite(cont_es$vi) | cont_es$vi <= 0
  if (any(bad)) {
    stop("No standardised mean difference can be computed for: ", paste(cont_arms$study[bad], collapse = ", "),
         " (SD of 0 in both arms?). Correct the extraction or remove the study and report the exclusion.")
  }
}

binary <- raw %>%
  filter(outcome_type == "binary") %>%
  arrange(study_id, outcome_id, arm_order)

if (nrow(binary) > 0) {

  bin_arms <- data.frame(
    study = binary$study_id[binary$arm_order == 1],
    ai = binary$events[binary$arm_order == 1],
    n1i = binary$total[binary$arm_order == 1],
    ci = binary$events[binary$arm_order == 2],
    n2i = binary$total[binary$arm_order == 2]
  )
  # A study with no events in either arm says nothing about a risk ratio. With the
  # 0.5 added to every cell its log RR is log((n2 + 0.5) / (n1 + 0.5)): zero only
  # when the arms are the same size, and a spurious effect otherwise (0/50 vs 0/200
  # became RR 3.94). Such studies are left out of the ratio model and written to
  # tables/excluded_double_zero.csv so the report can name them; whether to include
  # them is a sensitivity analysis on another scale or model [sweeting2004; cheng2016].
  both_zero <- bin_arms$ai == 0 & bin_arms$ci == 0
  bin_double_zero <- bin_arms[both_zero, ]
  dir.create("tables", showWarnings = FALSE)
  write.csv(cbind(bin_double_zero, reason = rep("no events in either arm: risk ratio not estimable", sum(both_zero))),
            "tables/excluded_double_zero.csv", row.names = FALSE)
  if (any(both_zero)) {
    message("Left out of the risk-ratio model (no events in either arm): ",
            paste(bin_double_zero$study, collapse = ", "), ". See tables/excluded_double_zero.csv.")
    bin_arms <- bin_arms[!both_zero, ]
    if (!nrow(bin_arms)) stop("No study has an event in either arm: a risk ratio cannot be pooled.")
  }
  bin_es <- escalc(measure = "RR", ai = ai, n1i = n1i, ci = ci, n2i = n2i,
                   data = bin_arms, slab = study)
}
