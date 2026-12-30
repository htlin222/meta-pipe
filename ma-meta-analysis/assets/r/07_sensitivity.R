library(meta)

# Leave-one-out under the model the review reports: random effects with REML and
# Hartung-Knapp intervals, as fitted in 03_models.R [inthout2014]. metainf() pools
# with the common-effect model unless told otherwise, so its intervals and P values
# were not those of the primary analysis (omitting one of four trials: RR 0.46,
# 0.21 to 0.99 common effect, against 0.33, 0.001 to 85 under the primary model).
if (exists("cont_model")) {
  cont_inf <- metainf(cont_model, pooled = "random")
}

if (exists("bin_model")) {
  bin_inf <- metainf(bin_model, pooled = "random")
}
