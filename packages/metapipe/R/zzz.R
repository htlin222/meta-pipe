.onLoad <- function(libname, pkgname) {
  # Rscript often starts in the "C" locale, which breaks UTF-8 (CJK) figure labels (as nmakit.R does when sourced)
  if (!isTRUE(l10n_info()[["UTF-8"]])) {
    for (loc in c("C.UTF-8", "en_US.UTF-8", "zh_TW.UTF-8", "UTF-8", "English_United States.utf8"))
      if (nzchar(suppressWarnings(Sys.setlocale("LC_CTYPE", loc)))) break
  }
}

#' Frequentist NMA in one call (netmeta): figures, league table, ranking, CINeMA-style checks, report
#' Same as nmakit's nma_run(); every nma_defaults() key can be passed.
mp_nma <- function(data, ...) nma_run(data, ...)

#' Path to a bundled example dataset: "binary", "contrast", "continuous" (nmakit) or "tdxd_pcr"
#' (arm-level pCR counts of the T-DXd neoadjuvant network, for mp_bayes_nma()).
mp_example <- function(name = c("binary", "contrast", "continuous", "tdxd_pcr")) {
  name <- match.arg(name)
  f <- c(binary = "example_binary_wide.csv", contrast = "example_contrast_md.csv",
         continuous = "example_continuous_long.csv", tdxd_pcr = "tdxd_pcr_armlevel.csv")[[name]]
  system.file("extdata", f, package = "metapipe", mustWork = TRUE)
}
