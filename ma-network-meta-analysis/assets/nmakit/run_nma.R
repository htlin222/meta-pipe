#!/usr/bin/env Rscript
# Command-line front end for nmakit.R
#   Rscript run_nma.R --input data.csv --small-values undesirable --outdir out
#   Rscript run_nma.R --config nma.json            (any nma_defaults() key)
#   Rscript run_nma.R --example binary|contrast|continuous --outdir demo
# Last stdout line is always one JSON object: {"status":..., "summary": path}
# Exit codes: 0 ok, 1 analysis error, 2 bad arguments.

args <- commandArgs(trailingOnly = FALSE)
here <- dirname(normalizePath(sub("^--file=", "", args[grep("^--file=", args)][1])))
source(file.path(here, "nmakit.R"))

opt_list <- list(
  optparse::make_option("--input"), optparse::make_option("--config"),
  optparse::make_option("--example", help = "binary | contrast | continuous"),
  optparse::make_option("--sm"), optparse::make_option("--model"),
  optparse::make_option("--reference"), optparse::make_option("--small-values", dest = "small_values"),
  optparse::make_option("--outcome"), optparse::make_option("--mid", type = "double"),
  optparse::make_option("--figures"), optparse::make_option("--extras"), optparse::make_option("--formats"),
  optparse::make_option("--journal"), optparse::make_option("--style", help = "lancet | bmj | heat"),
  optparse::make_option("--number-style", dest = "number_style", help = "bmj: 1.60 (0.72 to 3.52) in any style"),
  optparse::make_option("--no-league-note", dest = "league_note", action = "store_false", help = "omit the in-figure league table footnote"),
  optparse::make_option("--colour-by", dest = "colour_by", help = "significance | certainty | none"), optparse::make_option("--dpi", type = "integer"),
  optparse::make_option("--font"), optparse::make_option("--base-size", dest = "base_size", type = "double"),
  optparse::make_option("--labels", help = "JSON object, e.g. '{\"A\":\"Placebo\"}'"),
  optparse::make_option("--nsim", type = "integer"), optparse::make_option("--outdir"),
  optparse::make_option("--no-loo", dest = "loo", action = "store_false", default = NULL),
  optparse::make_option("--no-cache", dest = "cache", action = "store_false", default = NULL),
  optparse::make_option("--allow-subnet", dest = "allow_subnet", action = "store_true", default = NULL),
  optparse::make_option("--quiet", dest = "verbose", action = "store_false", default = NULL))
o <- optparse::parse_args(optparse::OptionParser(option_list = opt_list))
o$help <- NULL
for (k in c("figures", "extras", "formats")) if (!is.null(o[[k]])) o[[k]] <- strsplit(o[[k]], ",")[[1]]
if (!is.null(o$extras) && identical(o$extras, "none")) o$extras <- character(0)
if (!is.null(o$labels)) o$labels <- unlist(jsonlite::fromJSON(o$labels))

input <- o$input; o$input <- NULL
ex <- o$example; o$example <- NULL
cfg_file <- o$config; o$config <- NULL
cfg <- if (!is.null(cfg_file)) jsonlite::fromJSON(cfg_file) else list()
if (!is.null(cfg$input) && is.null(input)) input <- cfg$input
cfg$input <- NULL
cfg <- utils::modifyList(cfg, o[!vapply(o, is.null, logical(1))])

if (!is.null(ex)) {
  assets <- if (dir.exists(file.path(here, "examples"))) file.path(here, "examples") else file.path(dirname(here), "assets")
  input <- switch(ex, binary = file.path(assets, "example_binary_wide.csv"),
                  contrast = file.path(assets, "example_contrast_md.csv"),
                  continuous = file.path(assets, "example_continuous_long.csv"))
  cfg <- utils::modifyList(switch(ex,
    binary = list(small_values = "undesirable", outcome = "Smoking abstinence"),
    contrast = list(sm = "MD", small_values = "desirable", outcome = "HbA1c change", reference = "Placebo"),
    continuous = list(small_values = "desirable", outcome = "OFF time (h)", reference = "Placebo")), cfg)
}
if (is.null(input)) { cat('{"status":"error","message":"--input, --config with input, or --example required"}\n'); quit(status = 2) }

res <- tryCatch(do.call(nma_run, c(list(data = input), cfg)),
                error = function(e) { cat(jsonlite::toJSON(list(status = "error", message = conditionMessage(e)), auto_unbox = TRUE), "\n"); quit(status = 1) })
cat(jsonlite::toJSON(list(status = res$summary$status, seconds = res$summary$seconds,
                          summary = file.path(res$summary$outdir, "summary.json")), auto_unbox = TRUE), "\n")
