library(readr)
library(dplyr)

# Summary of findings table from the GRADE assessment (08_reviews/grade_summary.csv).
# Without that file there is no table to build: the script stops. It used to finish
# with no output and no message, which read as "table done".

if (!dir.exists("tables")) {
  dir.create("tables", recursive = TRUE)
}

sof_path <- "../08_reviews/grade_summary.csv"
if (!file.exists(sof_path)) {
  stop("No summary of findings table written: ", sof_path, " does not exist. Complete the GRADE assessment (Stage 08) first.")
}

sof <- read_csv(sof_path, show_col_types = FALSE)
if (!nrow(sof)) stop(sof_path, " has no rows: no summary of findings table written.")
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
