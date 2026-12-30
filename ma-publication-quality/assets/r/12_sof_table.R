library(readr)
library(dplyr)

# GRADE certainty table from the GRADE assessment (08_reviews/grade_summary.csv): one row per
# outcome with the five domain judgements and the certainty rating.
# It is NOT a summary of findings table, which it used to be called. A summary of findings
# table also gives, per outcome, the number of studies and participants, the relative effect
# and the absolute effects for a stated baseline risk; grade_summary.csv has none of these
# columns and this script computes none. Add them by hand from 06_analysis/tables/ when the
# journal asks for a summary of findings table (ma-peer-review/references/grade-assessment-guide.md
# shows the layout).
# Without the GRADE file there is no table to build: the script stops. It used to finish
# with no output and no message, which read as "table done".

if (!dir.exists("tables")) {
  dir.create("tables", recursive = TRUE)
}

sof_path <- "../08_reviews/grade_summary.csv"
if (!file.exists(sof_path)) {
  stop("No GRADE certainty table written: ", sof_path, " does not exist. Complete the GRADE assessment (Stage 08) first.")
}

sof <- read_csv(sof_path, show_col_types = FALSE)
if (!nrow(sof)) stop(sof_path, " has no rows: no GRADE certainty table written.")
write_csv(sof, "tables/grade_summary.csv")

if (requireNamespace("gt", quietly = TRUE)) {
  library(gt)
  gt_tbl <- gt(sof)
  gtsave(gt_tbl, "tables/grade_summary.html")
} else {
  # Fallback: plain text, every row and column in full. print() of a tibble shortens
  # cells and leaves out the columns that do not fit the console (with ten columns the
  # earlier fallback dropped `certainty`) and the rows after the twentieth.
  text <- capture.output(print(as.data.frame(sof), row.names = FALSE, right = FALSE, max = .Machine$integer.max, width = 10000))
  writeLines(text, con = "tables/grade_summary.txt")
}
if (!any(grepl("effect", names(sof), ignore.case = TRUE))) {
  message("Wrote the GRADE certainty table (tables/grade_summary.*). It has no effect columns: ",
          "it is not a complete summary of findings table.")
}
