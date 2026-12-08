# Kept for existing instructions: installs the methods (robustness, dose-response, exchangeability, DTA) R packages through the
# pipeline's dependency tool, tooling/setup/r_deps.R (one manifest, binaries, one parallel install,
# rjags matched to the system JAGS, netmeta fallback). Equivalent to:
#   Rscript tooling/setup/r_deps.R --groups core,nma,methods
here <- dirname(normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)[1])))
status <- system2(file.path(R.home("bin"), "Rscript"), c(file.path(here, "r_deps.R"), "--groups", "core,nma,methods"))
quit(status = status)
