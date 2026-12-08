#!/usr/bin/env Rscript
# Install only the missing CRAN packages nmakit needs, then print versions.
pkgs <- c("netmeta", "meta", "ggplot2", "ggrepel", "ragg", "svglite", "systemfonts",
          "openxlsx", "png", "jsonlite", "optparse", "scales", "gtable")
miss <- pkgs[!vapply(pkgs, requireNamespace, logical(1), quietly = TRUE)]
if (length(miss)) {
  message("Installing: ", paste(miss, collapse = ", "))
  install.packages(miss, repos = getOption("repos", "https://cloud.r-project.org"))
}
still <- pkgs[!vapply(pkgs, requireNamespace, logical(1), quietly = TRUE)]
if (length(still)) stop("Could not install: ", paste(still, collapse = ", "),
                        ". On Linux, system libraries may be needed (libfreetype6-dev, libpng-dev, libtiff-dev, libharfbuzz-dev, libfribidi-dev).")
v <- vapply(pkgs, function(p) as.character(utils::packageVersion(p)), "")
cat(paste(sprintf("%-12s %s", names(v), v), collapse = "\n"), "\n")
if (utils::packageVersion("netmeta") < "2.8") warning("netmeta >= 2.8 recommended (common/random argument names).")
