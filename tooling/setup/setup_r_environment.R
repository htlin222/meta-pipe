#!/usr/bin/env Rscript
# Kept for existing instructions. R packages are installed by the pipeline's dependency tool,
# tooling/setup/r_deps.R (one manifest, binaries, one parallel install). renv is optional: with a
# renv.lock in the working directory it is restored first; otherwise packages go to the active library.
if (file.exists("renv.lock")) {
  if (!requireNamespace("renv", quietly = TRUE)) install.packages("renv", repos = "https://cloud.r-project.org")
  options(Ncpus = parallel::detectCores())
  renv::restore(prompt = FALSE)
}
here <- dirname(normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)[1])))
status <- system2(file.path(R.home("bin"), "Rscript"), file.path(here, "r_deps.R"))
quit(status = status)
