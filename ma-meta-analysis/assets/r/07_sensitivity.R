library(meta)

# Leave-one-out under the model the review reports: random effects with REML and
# Hartung-Knapp intervals, as fitted in 03_models.R [inthout2014]. metainf() pools
# with the common-effect model unless told otherwise, so its intervals and P values
# were not those of the primary analysis (omitting one of four trials: RR 0.46,
# 0.21 to 0.99 common effect, against 0.33, 0.001 to 85 under the primary model).
#
# Output: tables/leave_one_out_<continuous|binary>.csv, one row per omitted study, and a
# last row "none" with the primary estimate. The result used to stay in the R session
# (cont_inf / bin_inf) and no file was written, so a manuscript could not cite it.
if (!exists("cont_model") && !exists("bin_model")) {
  stop("Neither cont_model nor bin_model exists: source 02_effect_sizes.R and 03_models.R first.")
}
dir.create("tables", showWarnings = FALSE)
write_loo <- function(inf, model, name) {
  bt <- function(x) if (model$sm %in% c("RR", "OR", "HR", "IRR", "ROM")) exp(x) else x   # ratios are pooled on the log scale
  out <- data.frame(omitted = c(sub("^Omitting ", "", inf$studlab), "none"),
                    k = c(inf$k, model$k), measure = model$sm,
                    estimate = bt(c(inf$TE, model$TE.random)),
                    lo = bt(c(inf$lower, model$lower.random)), hi = bt(c(inf$upper, model$upper.random)),
                    p = c(inf$pval, model$pval.random),
                    tau2 = c(inf$tau2, model$tau2), i2_pct = 100 * c(inf$I2, model$I2))
  write.csv(out, sprintf("tables/leave_one_out_%s.csv", name), row.names = FALSE)
  message(sprintf("Wrote tables/leave_one_out_%s.csv (%d studies)", name, length(inf$TE)))
}

if (exists("cont_model")) {
  cont_inf <- metainf(cont_model, pooled = "random")
  write_loo(cont_inf, cont_model, "continuous")
}

if (exists("bin_model")) {
  bin_inf <- metainf(bin_model, pooled = "random")
  write_loo(bin_inf, bin_model, "binary")
}
