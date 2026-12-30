# Check the analysis packages and record their versions in renv.lock (run from 06_analysis/).
#
# This script used to call renv::init(bare = TRUE) and renv::snapshot() each time it was
# sourced. init(bare = TRUE) switches to an empty project library, so the nine packages and
# their dependencies were downloaded again although they were installed (35 packages on a
# machine that had them all), and snapshot() without `packages` records only what renv finds
# in library() calls of the folder: with this file alone, the lockfile held renv and nothing
# else. Now: no project library is created; the lockfile is written once, from the packages
# named here with their dependencies; and a later run with other versions stops instead of
# overwriting the record of what the earlier results were computed with.
packages <- c(
  "dplyr",
  "readr",
  "tidyr",
  "ggplot2",
  "meta",
  "metafor",
  "gtsummary",
  "gt",
  "stringr"
)

missing <- packages[!vapply(packages, requireNamespace, logical(1), quietly = TRUE)]
if (length(missing)) {
  stop("R packages not installed: ", paste(missing, collapse = ", "),
       ". Install them with `make r-deps` (Rscript tooling/setup/r_deps.R) from the repository root.", call. = FALSE)
}
if (!requireNamespace("renv", quietly = TRUE)) {
  stop("R package renv is needed to record package versions in renv.lock: install.packages(\"renv\").", call. = FALSE)
}

if (!file.exists("renv.lock")) {
  renv::snapshot(packages = packages, lockfile = "renv.lock", prompt = FALSE)
} else {
  locked <- renv::lockfile_read("renv.lock")$Packages
  recorded <- vapply(packages, function(p) if (is.null(locked[[p]]$Version)) NA_character_ else locked[[p]]$Version, "")
  installed <- vapply(packages, function(p) as.character(utils::packageVersion(p)), "")
  # compared as versions: "8.2-1" and "8.2.1" are the same release
  differs <- is.na(recorded) | mapply(function(a, b) is.na(a) || package_version(a) != package_version(b), recorded, installed)
  if (any(differs)) {
    stop("renv.lock does not match the installed packages: ",
         paste(sprintf("%s (lockfile %s, installed %s)", packages[differs], recorded[differs], installed[differs]), collapse = "; "),
         ". Restore the recorded versions with renv::restore(), or, to re-run the whole analysis with the installed ones, ",
         "delete renv.lock and source this script again.", call. = FALSE)
  }
}
