# =============================================================================
# install_nma_r_deps.R — install the R stack for pairwise + network meta-analysis
# =============================================================================
# Usage:  Rscript tooling/setup/install_nma_r_deps.R
#
# Handles three install failures seen on fresh Linux machines (Ubuntu 24.04, R 4.3):
#   1. rjags >= 5 refuses to build against JAGS 4.x ("rjags requires JAGS 5.x.y").
#      -> installs rjags 4-16 when the system JAGS is 4.x.
#   2. Recent netmeta pulls BigDataStatMeth, which needs the Bioconductor package
#      Rhdf5lib that a CRAN-only repo cannot provide.
#      -> falls back to netmeta 2.9-0 (no such dependency) when the current one fails.
#   3. igraph (needed by gemtc) loads libglpk at runtime; without the system library
#      it installs but fails to load ("libglpk.so.40: cannot open shared object").
#      -> reported with the apt package to install (libglpk40).
# On Linux it uses Posit Package Manager binaries (minutes instead of an hour of compiling).
# =============================================================================

is_linux <- Sys.info()[["sysname"]] == "Linux"
codename <- if (is_linux && file.exists("/etc/os-release")) {
  x <- readLines("/etc/os-release")
  sub("^VERSION_CODENAME=", "", grep("^VERSION_CODENAME=", x, value = TRUE))
} else character(0)

repo <- if (is_linux && length(codename) == 1 && nzchar(codename)) {
  sprintf("https://packagemanager.posit.co/cran/__linux__/%s/latest", codename)
} else "https://cloud.r-project.org"
options(
  repos = c(CRAN = repo),
  HTTPUserAgent = sprintf("R/%s R (%s)", getRversion(),
                          paste(getRversion(), R.version$platform, R.version$arch, R.version$os)),
  Ncpus = max(1L, parallel::detectCores() - 1L)
)
cat("CRAN repo:", repo, "\n")

ok <- function(p) suppressWarnings(requireNamespace(p, quietly = TRUE))
need <- function(pk) pk[!vapply(pk, ok, logical(1))]

core <- c("coda", "dplyr", "readr", "tidyr", "stringr", "jsonlite", "meta", "metafor",
          "ggplot2", "ggrepel", "patchwork", "scales", "gt", "flextable", "openxlsx",
          "writexl", "knitr", "rmarkdown", "remotes", "optparse")
miss <- need(core)
if (length(miss)) install.packages(miss)

# --- rjags: match the system JAGS major version -----------------------------
jags_major <- tryCatch({
  v <- system2("pkg-config", c("--modversion", "jags"), stdout = TRUE, stderr = FALSE)
  as.integer(strsplit(v, ".", fixed = TRUE)[[1]][1])
}, error = function(e) NA_integer_, warning = function(w) NA_integer_)
if (is.na(jags_major)) {
  cat("JAGS not found: install it (apt install jags / brew install jags) for Bayesian NMA.\n")
} else if (!ok("rjags")) {
  if (jags_major < 5) {
    cat("JAGS", jags_major, ".x detected -> installing rjags 4-16\n")
    remotes::install_version("rjags", version = "4-16", upgrade = "never")
  } else install.packages("rjags")
}

# --- netmeta: current version, else a version without Bioconductor deps ------
if (!ok("netmeta")) {
  try(install.packages("netmeta"))
  if (!ok("netmeta")) {
    cat("Current netmeta failed (likely BigDataStatMeth/Rhdf5lib) -> installing netmeta 2.9-0\n")
    remotes::install_version("netmeta", version = "2.9-0", upgrade = "never")
  }
}

# --- gemtc (+ igraph) --------------------------------------------------------
if (!ok("gemtc")) install.packages("gemtc")
if (!ok("igraph")) {
  msg <- tryCatch({ loadNamespace("igraph"); "" }, error = function(e) conditionMessage(e))
  if (grepl("glpk", msg)) cat("igraph cannot load libglpk: run `sudo apt install libglpk40`, then rerun.\n")
}

final <- c(core, "rjags", "netmeta", "gemtc", "igraph")
cat("\n", sprintf("%-10s %s\n", final, ifelse(vapply(final, ok, logical(1)), "OK", "MISSING")), sep = "")
if (length(need(final))) quit(status = 1)
