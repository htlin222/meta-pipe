# mp_record_inputs.R — record which data files an analysis run read, with their MD5 hashes.
#
# stage_assertions.py (A06.1) re-hashes every recorded input; when extraction data change
# after the analysis ran, Stage 06 fails until the analysis is rerun. File timestamps cannot
# do this (a git checkout or CI copy resets them), so the record is by content.
#
# Usage, inside a script run from 06_analysis/:
#   source(Sys.getenv("MP_RECORD_INPUTS", "../../../tooling/r/mp_record_inputs.R"))
#   mp_record_inputs("../05_extraction/extraction.csv")              # one run per script
#   mp_record_inputs(c(infile, modfile), run = tag)                  # one run per tag
#
# Writes 06_analysis/analysis_inputs.csv (run, input, md5, recorded_at). Rows for the same
# run are replaced, so the file always describes the latest run of each script/tag. Paths are
# stored relative to the project root. Base R only.

mp_script_name <- function() {
  f <- sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE))
  if (length(f)) return(basename(f[1]))
  for (i in rev(seq_len(sys.nframe()))) {          # source()d: the outermost sourced file
    of <- sys.frame(i)$ofile
    if (!is.null(of)) return(basename(of))
  }
  "interactive"
}

mp_record_inputs <- function(inputs, run = NULL, manifest = "analysis_inputs.csv",
                             project_root = "..") {
  inputs <- unique(as.character(inputs[nzchar(inputs)]))
  missing <- inputs[!file.exists(inputs)]
  if (length(missing)) stop("mp_record_inputs: input not found: ", paste(missing, collapse = ", "))
  key <- mp_script_name()
  if (!is.null(run) && nzchar(run)) key <- paste0(key, ":", run)
  root <- normalizePath(project_root, winslash = "/", mustWork = TRUE)
  abs <- normalizePath(inputs, winslash = "/", mustWork = TRUE)
  inside <- startsWith(abs, paste0(root, "/"))
  if (!all(inside)) stop("mp_record_inputs: inputs must be inside the project: ",
                         paste(inputs[!inside], collapse = ", "))
  new <- data.frame(run = key, input = substring(abs, nchar(root) + 2L),
                    md5 = unname(tools::md5sum(abs)),
                    recorded_at = format(Sys.time(), "%Y-%m-%dT%H:%M:%S%z"),
                    stringsAsFactors = FALSE)
  old <- if (file.exists(manifest)) {
    utils::read.csv(manifest, colClasses = "character", check.names = FALSE)
  } else new[0, ]
  out <- rbind(old[old$run != key, names(new), drop = FALSE], new)
  utils::write.csv(out[order(out$run, out$input), ], manifest, row.names = FALSE)
  invisible(new)
}
