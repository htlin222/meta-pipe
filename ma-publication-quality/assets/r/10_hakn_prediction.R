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

pred_row <- function(pred, outcome) {
  if (!pred$sm %in% c("RR", "OR", "HR", "IRR", "ROM", "SMD", "MD", "RD")) {
    stop("Effect measure '", pred$sm, "': add it to pred_row() as a ratio (pooled on the log scale) or a difference.")
  }
  is_ratio <- pred$sm %in% c("RR", "OR", "HR", "IRR", "ROM")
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
    pi_low = pred$lower.predict,
    pi_high = pred$upper.predict,
    effect = back(pred$TE.random),
    effect_ci_low = back(pred$lower.random),
    effect_ci_high = back(pred$upper.random),
    effect_pi_low = back(pred$lower.predict),
    effect_pi_high = back(pred$upper.predict)
  )
}
pred_df <- NULL

if (exists("cont_model")) {
  cont_model_hakn <- update(cont_model, method.random.ci = "HK", prediction = TRUE)
  lines <- c(lines, "\n## Continuous outcomes (HK)")
  lines <- c(lines, capture.output(summary(cont_model_hakn)))
  pred_df <- rbind(pred_df, pred_row(cont_model_hakn, "continuous"))
}

if (exists("bin_model")) {
  bin_model_hakn <- update(bin_model, method.random.ci = "HK", prediction = TRUE)
  lines <- c(lines, "\n## Binary outcomes (HK)")
  lines <- c(lines, capture.output(summary(bin_model_hakn)))
  pred_df <- rbind(pred_df, pred_row(bin_model_hakn, "binary"))
}

write.csv(pred_df, file = "tables/prediction_intervals.csv", row.names = FALSE)
writeLines(lines, con = "tables/hakn_summary.txt")
