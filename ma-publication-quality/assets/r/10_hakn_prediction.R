library(meta)

# This script assumes cont_model/bin_model exist (from 03_models.R)
# It writes summary outputs to tables/.
# update() is the exported generic; meta::update.meta is not exported, so calling it by
# that name stops with "could not find function".
#
# tables/prediction_intervals.csv is written once, from this run's models only. It used to
# be appended to whatever file was there when only a binary model existed, so a second run
# doubled the row and a rerun after a data change kept the old numbers next to the new.
# estimate, se and the limits are on the analysis scale, named in `scale`: the log scale
# for ratio measures. effect* are the same numbers on the scale a reader reports (the
# ratio itself), so a log risk ratio of -0.75 is not taken for a risk ratio.

if (!dir.exists("tables")) {
  dir.create("tables", recursive = TRUE)
}
if (!exists("cont_model") && !exists("bin_model")) {
  stop("Neither cont_model nor bin_model exists: source 02_effect_sizes.R and 03_models.R first.")
}

lines <- c("# Hartung-Knapp and Prediction Intervals")

# Prediction interval: estimate +/- t(k - 2) * sqrt(tau^2 + Var(estimate)), the formula of
# Higgins 2009 [higgins2009], with Var(estimate) the larger of the conventional and the
# Hartung-Knapp variance (the "HK2" interval of Partlett and Riley [partlett2017]).
# meta 8 computes its default interval (method.predict = "V") from the conventional
# variance with k - 1 degrees of freedom, whatever method.random.ci says. Next to a
# Hartung-Knapp confidence interval that interval can be the narrower of the two (four
# trials: CI -1.05 to -0.06, PI -1.00 to -0.10), which no interval for the effect in a new
# study can be: it adds tau^2 to the uncertainty of the mean. The interval below always
# contains the confidence interval. It is still approximate: with few studies, little
# heterogeneity or very unequal study sizes every frequentist prediction interval covers
# too rarely [partlett2017], which `pi_note` says for k < 5 (a pipeline setting, from the
# "at least five studies" of that paper's recommendations).
PI_METHOD <- "t(k-2), tau2 + max(conventional, Hartung-Knapp) variance of the estimate"
hk2_pi <- function(model) {
  k <- model$k
  if (k < 3) {
    return(list(low = NA_real_, high = NA_real_, note = "not estimable: fewer than 3 studies"))
  }
  se_conv <- model$seTE.classic
  se_hk <- model$seTE.hakn.ci
  if (!length(se_conv) || !length(se_hk) || !is.finite(se_conv) || !is.finite(se_hk) || !is.finite(model$tau2)) {
    stop("No prediction interval: the model does not hold seTE.classic, seTE.hakn.ci and tau2 ",
         "(fit it with method.random.ci = \"HK\", as 03_models.R does; meta ", as.character(packageVersion("meta")), ").")
  }
  half <- qt(1 - (1 - model$level.ma) / 2, k - 2) * sqrt(model$tau2 + max(se_conv, se_hk)^2)
  list(low = model$TE.random - half, high = model$TE.random + half,
       note = if (k < 5) "fewer than 5 studies: the interval is approximate and may be too narrow" else "")
}

pred_row <- function(pred, outcome) {
  if (!pred$sm %in% c("RR", "OR", "HR", "IRR", "ROM", "SMD", "MD", "RD")) {
    stop("Effect measure '", pred$sm, "': add it to pred_row() as a ratio (pooled on the log scale) or a difference.")
  }
  is_ratio <- pred$sm %in% c("RR", "OR", "HR", "IRR", "ROM")
  pi <- hk2_pi(pred)
  back <- if (is_ratio) exp else identity
  data.frame(
    outcome = outcome,
    measure = pred$sm,
    scale = if (is_ratio) paste("log", pred$sm) else pred$sm,
    k = pred$k,
    estimate = pred$TE.random,
    se = pred$seTE.random,
    ci_low = pred$lower.random,
    ci_high = pred$upper.random,
    pi_low = pi$low,
    pi_high = pi$high,
    effect = back(pred$TE.random),
    effect_ci_low = back(pred$lower.random),
    effect_ci_high = back(pred$upper.random),
    effect_pi_low = back(pi$low),
    effect_pi_high = back(pi$high),
    pi_method = PI_METHOD,
    pi_note = pi$note
  )
}
pi_line <- function(row) {
  sprintf("Prediction interval (%s): %s%s", PI_METHOD,
          if (is.na(row$pi_low)) "NA" else sprintf("%.4f to %.4f on the %s scale", row$pi_low, row$pi_high, row$scale),
          if (nzchar(row$pi_note)) paste0(" (", row$pi_note, ")") else "")
}
pred_df <- NULL

# update() with method.random.ci drops the model's adhoc.hakn.ci (meta 8.2.1), so the guard of
# 03_models.R (an interval never narrower than the conventional one [jackson2017; vanaert2019])
# is set again here, from the same MA_HK_ADHOC (ci, se or none; default ci). Without it this
# file reported -0.511 to -0.493 for five trials whose primary model, and conventional
# interval, is -0.726 to -0.278.
HK_ADHOC <- tolower(Sys.getenv("MA_HK_ADHOC", "ci"))
if (!HK_ADHOC %in% c("ci", "se", "none")) stop("MA_HK_ADHOC must be ci, se or none (found '", HK_ADHOC, "').")
HK_ADHOC_META <- if (HK_ADHOC == "none") "" else HK_ADHOC

if (exists("cont_model")) {
  # prediction = FALSE: the summary must not print meta's default interval next to ours.
  cont_model_hakn <- update(cont_model, method.random.ci = "HK", adhoc.hakn.ci = HK_ADHOC_META, prediction = FALSE)
  cont_row <- pred_row(cont_model_hakn, "continuous")
  lines <- c(lines, "\n## Continuous outcomes (HK)")
  lines <- c(lines, capture.output(summary(cont_model_hakn)), pi_line(cont_row))
  pred_df <- rbind(pred_df, cont_row)
}

if (exists("bin_model")) {
  # prediction = FALSE: the summary must not print meta's default interval next to ours.
  bin_model_hakn <- update(bin_model, method.random.ci = "HK", adhoc.hakn.ci = HK_ADHOC_META, prediction = FALSE)
  bin_row <- pred_row(bin_model_hakn, "binary")
  lines <- c(lines, "\n## Binary outcomes (HK)")
  lines <- c(lines, capture.output(summary(bin_model_hakn)), pi_line(bin_row))
  pred_df <- rbind(pred_df, bin_row)
}

write.csv(pred_df, file = "tables/prediction_intervals.csv", row.names = FALSE)
writeLines(lines, con = "tables/hakn_summary.txt")
