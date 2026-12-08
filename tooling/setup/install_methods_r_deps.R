# =============================================================================
# install_methods_r_deps.R — R packages for the robustness, dose-response,
# exchangeability and diagnostic-accuracy scripts
# =============================================================================
# Usage:  Rscript tooling/setup/install_methods_r_deps.R
# Run install_nma_r_deps.R first (it sets up rjags/JAGS, meta, metafor, netmeta).
#
#   10_robustness.R          bayesmeta, metasens, tsaskill (GitHub), RTSA (optional cross-check)
#   11_dose_response.R       dosresmeta
#   nma_17_exchangeability.R netmeta, pcnetmeta
#   dta_01_bivariate.R       lme4, mada, ellipse
#   dta_02_nma_bayes.R       rjags, coda
#   methods-best-practices   nmathresh, clubSandwich, EValue, MBNMAdose (optional)
# =============================================================================
is_linux <- Sys.info()[["sysname"]] == "Linux"
codename <- if (is_linux && file.exists("/etc/os-release")) {
  x <- readLines("/etc/os-release")
  sub("^VERSION_CODENAME=", "", grep("^VERSION_CODENAME=", x, value = TRUE))
} else character(0)
repo <- if (is_linux && length(codename) == 1 && nzchar(codename)) {
  sprintf("https://packagemanager.posit.co/cran/__linux__/%s/latest", codename)
} else "https://cloud.r-project.org"
options(repos = c(CRAN = repo),
        HTTPUserAgent = sprintf("R/%s R (%s)", getRversion(),
                                paste(getRversion(), R.version$platform, R.version$arch, R.version$os)),
        Ncpus = max(1L, parallel::detectCores() - 1L))

ok <- function(p) suppressWarnings(requireNamespace(p, quietly = TRUE))
need <- function(pk) pk[!vapply(pk, ok, logical(1))]

required <- c("ggplot2", "metafor", "meta", "netmeta", "bayesmeta", "metasens", "dosresmeta",
              "pcnetmeta", "lme4", "mada", "ellipse", "rjags", "coda", "remotes")
optional <- c("RTSA", "weightr", "nmathresh", "clubSandwich", "EValue", "MBNMAdose", "CaMeA")

miss <- need(required)
if (length(miss)) { cat("Installing:", miss, "\n"); install.packages(miss) }
if (!ok("tsaskill")) {
  cat("Installing tsaskill from GitHub (htlin222/trial-sequential-analysis-skill)\n")
  tryCatch(remotes::install_github("htlin222/trial-sequential-analysis-skill", upgrade = "never"),
           error = function(e) cat("tsaskill install failed:", conditionMessage(e),
                                   "\n  10_robustness.R skips TSA when tsaskill is missing.\n"))
}
for (p in need(optional)) tryCatch(install.packages(p), error = function(e) NULL,
                                   warning = function(w) cat("optional", p, "not installed:", conditionMessage(w), "\n"))

still <- need(required)
cat("\nRequired missing:", if (length(still)) still else "none", "\n")
cat("Optional missing:", if (length(need(c(optional, "tsaskill")))) need(c(optional, "tsaskill")) else "none", "\n")
if (length(still)) quit(status = 1)
