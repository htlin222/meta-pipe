library(meta)

# This script assumes cont_model/bin_model exist (from 03_models.R).
# Leave-one-out uses the random-effects model of the primary analysis (REML with
# Hartung-Knapp intervals) [inthout2014]: metainf() defaults to the common-effect model.
# A step that fails is written to tables/influence_summary.txt as FAILED and stops the
# script at the end; a figure that could not be drawn is not left behind as an empty file.

if (!dir.exists("figures")) {
  dir.create("figures", recursive = TRUE)
}
if (!dir.exists("tables")) {
  dir.create("tables", recursive = TRUE)
}

lines <- c("# Influence Diagnostics")
failed <- character()
step <- function(what, expr) {
  tryCatch(expr, error = function(e) {
    failed <<- c(failed, sprintf("%s: %s", what, conditionMessage(e)))
    NULL
  })
}
figure <- function(what, file, draw) {
  png(file, width = 2400, height = 1800, res = 300)
  ok <- step(what, { draw(); TRUE })
  dev.off()
  if (is.null(ok)) unlink(file)
}

diagnose <- function(model, name) {
  label <- paste(name, "outcomes")
  lines <<- c(lines, paste0("\n## ", toupper(substring(label, 1, 1)), substring(label, 2)))
  inf <- step(paste("leave-one-out,", label), metainf(model, pooled = "random"))
  if (!is.null(inf)) {
    lines <<- c(lines, capture.output(summary(inf)))
    # forest() draws a metainf object; plot() has no method for it and only raised an error.
    figure(paste("leave-one-out plot,", label), sprintf("figures/influence_%s.png", name), function() forest(inf))
  }
  figure(paste("Baujat plot,", label), sprintf("figures/baujat_%s.png", name), function() baujat(model))
}

if (exists("cont_model")) diagnose(cont_model, "continuous")
if (exists("bin_model")) diagnose(bin_model, "binary")
if (!exists("cont_model") && !exists("bin_model")) {
  stop("Neither cont_model nor bin_model exists: source 02_effect_sizes.R and 03_models.R first.")
}

if (length(failed)) lines <- c(lines, "\n## FAILED", paste("-", failed))
writeLines(lines, con = "tables/influence_summary.txt")
if (length(failed)) stop("Influence diagnostics incomplete: ", paste(failed, collapse = "; "))
