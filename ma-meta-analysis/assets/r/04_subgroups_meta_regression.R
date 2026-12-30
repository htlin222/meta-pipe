library(meta)

# Subgroup analysis by a categorical study-level column of extraction.csv.
# Meta-regression is in 12_meta_regression.R (standalone; reads the covariates planned in the protocol).
# The subgroup models inherit REML and Hartung-Knapp from 03_models.R.
#
# Run after 02_effect_sizes.R and 03_models.R. The column is MA_SUBGROUP (default "design").
# cont_es / bin_es hold only the arm data, so the column is read from `raw` (the extraction
# sheet as 02 left it). Sourcing this script asks for a subgroup analysis: when the column is
# missing, empty or differs between the arms of a study, the script stops. It used to look for
# the column in cont_es / bin_es, where it never is, and finished without fitting anything.
#
# Between-study variance: when any subgroup has fewer than 5 studies, one tau² is pooled
# across subgroups (tau.common = TRUE). A subgroup of one study has no tau² of its own;
# meta then enters it with tau² = 0 and the "random effects" test for subgroup differences
# becomes a common-effect test (six studies in subgroups of 4, 1 and 1: P = 0.0002, against
# P = 0.40 from the mixed-effects model with one residual tau²). The choice of model for
# comparing subgroups is discussed in [borenstein2013]; the threshold of 5 is a pipeline setting.
# Output: tables/subgroup_<continuous|binary>.csv
subgroup_column <- Sys.getenv("MA_SUBGROUP", "design")
SUBGROUP_MIN_K_OWN_TAU <- 5

subgroup_of <- function(studies) {
  if (!exists("raw") || !subgroup_column %in% names(raw)) {
    stop("Subgroup column '", subgroup_column, "' is not in extraction.csv. Add it (one value per study) ",
         "or set MA_SUBGROUP to the column that defines the subgroups.")
  }
  value <- trimws(as.character(raw[[subgroup_column]]))
  value[!nzchar(value)] <- NA
  rows <- raw$study_id %in% studies
  per_study <- tapply(value[rows], raw$study_id[rows], function(x) length(unique(x)))
  if (anyNA(value[rows]) || any(per_study != 1)) {
    bad <- union(raw$study_id[rows][is.na(value[rows])], names(per_study)[per_study != 1])
    stop("Subgroup column '", subgroup_column, "' is empty or differs between arms in: ", paste(bad, collapse = ", "))
  }
  value[match(studies, raw$study_id)]
}

fit_subgroup <- function(model, studies, name) {
  g <- subgroup_of(studies)
  if (length(unique(g)) < 2) stop("Every study has the same '", subgroup_column, "': there are no subgroups to compare.")
  pooled_tau <- min(table(g)) < SUBGROUP_MIN_K_OWN_TAU
  fit <- update(model, subgroup = g, subgroup.name = subgroup_column, tau.common = pooled_tau)
  out <- data.frame(
    subgroup_column = subgroup_column, subgroup = fit$subgroup.levels, k = as.integer(fit$k.w),
    estimate = fit$TE.random.w, ci_low = fit$lower.random.w, ci_high = fit$upper.random.w,
    scale = if (fit$sm %in% c("RR", "OR", "HR")) paste("log", fit$sm) else fit$sm,
    tau2 = fit$tau2.w, tau2_model = if (pooled_tau) "pooled across subgroups" else "separate per subgroup",
    q_between = fit$Q.b.random, df_between = fit$df.Q.b.random, p_between = fit$pval.Q.b.random,
    row.names = NULL
  )
  dir.create("tables", showWarnings = FALSE)
  write.csv(out, sprintf("tables/subgroup_%s.csv", name), row.names = FALSE)
  fit
}

if (!exists("cont_es") && !exists("bin_es")) stop("Run 02_effect_sizes.R and 03_models.R first.")
if (exists("cont_es")) cont_subgroup <- fit_subgroup(cont_model, as.character(cont_es$study), "continuous")
if (exists("bin_es")) bin_subgroup <- fit_subgroup(bin_model, as.character(bin_es$study), "binary")
