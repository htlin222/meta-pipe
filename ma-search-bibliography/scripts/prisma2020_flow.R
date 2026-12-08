#!/usr/bin/env Rscript
# =============================================================================
# prisma2020_flow.R — PRISMA 2020 flow diagram from a YAML spec (grid only)
# =============================================================================
# Layout is computed, not hand-placed: every box is sized to its wrapped text,
# rows are aligned, and arrows start and end on box edges. Counts are checked
# for arithmetic consistency before drawing, and a layout QC report is written.
#
# Usage:
#   Rscript prisma2020_flow.R spec.yaml out/prisma_flow   # writes .png .pdf _qc.md
#
# Spec (YAML; keys marked ? are optional):
#   font_size?: 8.5          width_in?: 7.1          dpi?: 300
#   col_weights?: [1, 1.3, 0.8]   # main, side, other widths (default: searched to avoid wrapping)
#   identification:
#     databases: {PubMed: 229, Scopus: 461}   # records per source
#     registers?: {ClinicalTrials.gov: 12}
#     note?: "two search rounds"
#     removed: {Duplicate records: 198}         # removed before screening
#   screening:
#     screened: 492
#     excluded: 415
#     sought?: 77            not_retrieved?: 0  # reports sought / not retrieved
#     assessed: 77
#     assessed_note?: "45 trials"
#     excluded_reports: {"Reason A": 8, "Reason B": 5}
#     excluded_unit?: "reports"                 # e.g. "trials" if counted by trial
#   other?:                                     # "identification via other methods"
#     sources: {"Registry records": 1}           # named counts (PRISMA 2020 wants n per source)
#     note?: "outcome data only"
#     lines?: [...]                              # free text instead of sources/note
#   (if excluded_unit is not "reports": excluded_reports_n = reports excluded, assessed_studies,
#    included_studies are checked so report and study counts both reconcile)
#   included:                                   # one entry per paragraph
#     - "14 RCTs (35 reports) in the network meta-analysis"
#     - "2 studies in the narrative synthesis"
#   included_reports?: 37                       # checked against assessed - excluded
#
# After rendering, LOOK at the PNG and iterate (see ma-search-bibliography/SKILL.md,
# "Figure polish loop") until every item of the QC checklist passes.
# =============================================================================
suppressPackageStartupMessages({ library(grid); library(yaml) })

args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 2) stop("usage: Rscript prisma2020_flow.R spec.yaml out_prefix")
S <- read_yaml(args[1]); out <- args[2]
dir.create(dirname(out), showWarnings = FALSE, recursive = TRUE)
`%||%` <- function(a, b) if (is.null(a)) b else a
fs <- S$font_size %||% 8.5; W <- S$width_in %||% 7.1; dpi <- S$dpi %||% 300
# BMJ number style: no separator up to 9999, thin space from 10 000
fmt <- function(n) ifelse(abs(n) >= 10000, formatC(n, big.mark = "\u2009", format = "d"), formatC(n, format = "d"))
items <- function(x) sprintf("%s\u00a0(n\u00a0=\u00a0%s)", names(x), vapply(x, fmt, ""))

# ---- 1. Count checks --------------------------------------------------------
I <- S$identification; Sc <- S$screening; issues <- character()
chk <- function(ok, msg) if (!isTRUE(ok)) issues <<- c(issues, msg)
n_id <- sum(unlist(I$databases)) + sum(unlist(I$registers %||% list()))
chk(n_id - sum(unlist(I$removed)) == Sc$screened,
    sprintf("identified (%d) - removed (%d) != screened (%d)", n_id, sum(unlist(I$removed)), Sc$screened))
nxt <- Sc$sought %||% Sc$assessed
chk(Sc$screened - Sc$excluded == nxt,
    sprintf("screened (%d) - excluded (%d) != %s (%d)", Sc$screened, Sc$excluded,
            if (is.null(Sc$sought)) "assessed" else "sought", nxt))
if (!is.null(Sc$sought)) chk(Sc$sought - (Sc$not_retrieved %||% 0) == Sc$assessed,
    "sought - not retrieved != assessed")
n_excl_rep <- if ((Sc$excluded_unit %||% "reports") == "reports") sum(unlist(Sc$excluded_reports)) else Sc$excluded_reports_n
if (!is.null(S$included_reports) && !is.null(n_excl_rep))
  chk(Sc$assessed - n_excl_rep == S$included_reports, "assessed - excluded reports != included_reports")
if (!is.null(Sc$assessed_studies) && !is.null(S$included_studies) && (Sc$excluded_unit %||% "reports") != "reports")
  chk(Sc$assessed_studies - sum(unlist(Sc$excluded_reports)) == S$included_studies,
      "assessed studies - excluded studies != included_studies (from databases)")

# ---- 2. Box text ------------------------------------------------------------
id_txt <- c(sprintf("Records identified from%s:", if (!is.null(I$note)) paste0(" (", I$note, ")") else ""),
            paste0("  ", items(I$databases)),
            if (!is.null(I$registers)) paste0("  ", items(I$registers)))
rows <- list(
  list(phase = "Identification", main = id_txt,
       side = c("Records removed before screening:", paste0("  ", items(I$removed)))),
  list(phase = "Screening", main = c("Records screened", sprintf("(n = %s)", fmt(Sc$screened))),
       side = c("Records excluded", sprintf("(n = %s)", fmt(Sc$excluded)))))
if (!is.null(Sc$sought)) rows[[length(rows) + 1]] <- list(phase = "Screening",
  main = c("Reports sought for retrieval", sprintf("(n = %s)", fmt(Sc$sought))),
  side = c("Reports not retrieved", sprintf("(n = %s)", fmt(Sc$not_retrieved %||% 0))))
unit <- Sc$excluded_unit %||% "reports"
rows[[length(rows) + 1]] <- list(phase = "Screening",
  main = c("Reports assessed for eligibility", sprintf("(n = %s)", fmt(Sc$assessed)),
           if (!is.null(Sc$assessed_note)) Sc$assessed_note),
  side = c(if (unit != "reports" && !is.null(Sc$excluded_reports_n))
             # reasons are counted in `unit`, so the box total is in that unit too (PRISMA 2020 item 16a)
             sprintf("%s excluded (n = %s; %s reports):", tools::toTitleCase(unit), fmt(sum(unlist(Sc$excluded_reports))), fmt(Sc$excluded_reports_n))
           else sprintf("%s%s excluded (n = %s):", toupper(substr(unit, 1, 1)), substring(unit, 2), fmt(sum(unlist(Sc$excluded_reports)))),
           paste0("  ", items(Sc$excluded_reports))))
rows[[length(rows) + 1]] <- list(phase = "Included", main = unlist(S$included), side = NULL)
has_other <- !is.null(S$other)

# ---- 3. Geometry (inches) ---------------------------------------------------
m <- 0.12; bar <- 0.28; gap <- 0.18; hgap <- 0.32; vgap <- 0.30; pad <- 0.08
head_h <- if (has_other) 0.34 else 0
avail <- W - 2 * m - bar - gap - hgap - if (has_other) hgap else 0
x_main <- m + bar + gap
gp_txt <- gpar(fontsize = fs, fontfamily = "sans"); lh <- fs * 1.28 / 72

tmp <- tempfile(fileext = ".png"); png(tmp, 10, 10, units = "in", res = 72, type = "cairo")
.sw <- new.env()
strw <- function(s) { v <- .sw[[s]]; if (is.null(v)) { v <- convertWidth(grobWidth(textGrob(s, gp = gp_txt)), "in", valueOnly = TRUE); .sw[[s]] <- v }; v }
wrap <- function(lines, width) {           # greedy wrap; keeps leading indent on continuation lines
  unlist(lapply(lines, function(l) {
    ind <- sub("^(\\s*).*", "\\1", l); words <- strsplit(trimws(l), " ")[[1]]
    out <- character(); cur <- ind
    for (w in words) {
      cand <- if (trimws(cur) == "") paste0(ind, w) else paste(cur, w)
      if (strw(cand) > width && trimws(cur) != "") { out <- c(out, cur); cur <- paste0(ind, if (nzchar(ind)) "  " else "", w) } else cur <- cand
    }
    c(out, cur)
  }))
}
side_lines <- unlist(lapply(rows, `[[`, "side"))
other_lines <- if (!has_other) NULL else if (!is.null(S$other$lines)) unlist(S$other$lines) else
  c("Records identified from:",
    paste0("  ", if (!is.null(names(S$other$sources))) items(S$other$sources) else unlist(S$other$sources)),
    if (!is.null(S$other$note)) paste0("(", S$other$note, ")"))
# Column widths: search the split that (1) keeps every list item on one line,
# (2) wraps as few headers as possible, (3) gives the shortest figure.
layout_cost <- function(cw) {
  cost <- 0
  wr <- function(lines, w) {
    for (l in lines) { wl <- wrap(l, w - 2 * pad); n <- length(wl) - 1
      orphan <- n > 0 && !grepl(" ", trimws(wl[length(wl)]))   # single word left on the last line
      cost <<- cost + n * (if (grepl("^\\s", l)) 100 else 10) + 30 * orphan }
    length(wrap(lines, w - 2 * pad)) * lh
  }
  height <- 0                                # wr() adds wrap penalties to `cost` as a side effect
  for (r in rows[-length(rows)]) {
    hm <- wr(r$main, cw[1]); hs <- if (!is.null(r$side)) wr(r$side, cw[2]) else 0
    height <- height + max(hm, hs)
  }
  height <- height + wr(rows[[length(rows)]]$main, cw[1] + hgap + cw[2])
  if (has_other) wr(other_lines, cw[3])
  cost + height
}
if (!is.null(S$col_weights)) {
  wts <- unlist(S$col_weights)[seq_len(2 + has_other)]; cw <- avail * wts / sum(wts)
} else {
  g <- expand.grid(a = seq(0.20, 0.50, 0.02), c = if (has_other) seq(0.14, 0.36, 0.02) else 0)
  g <- g[1 - g$a - g$c >= 0.25, ]
  costs <- apply(g, 1, function(v) layout_cost(avail * c(v[1], 1 - v[1] - v[2], if (has_other) v[2])))
  v <- unlist(g[which.min(costs), ]); cw <- avail * c(v[1], 1 - v[1] - v[2], if (has_other) v[2])
}
x_side <- x_main + cw[1] + hgap; x_other <- if (has_other) x_side + cw[2] + hgap
box <- function(lines, x, w) { L <- wrap(lines, w - 2 * pad); list(x = x, w = w, lines = L, h = length(L) * lh + 2 * pad,
                                                                     tw = max(vapply(L, strw, 0))) }
B <- lapply(rows, function(r) list(phase = r$phase, main = box(r$main, x_main, cw[1]),
                                   side = if (!is.null(r$side)) box(r$side, x_side, cw[2])))
OB <- if (has_other) box(other_lines, x_other, cw[3])
lab_h <- function(ph) strw(ph) * 1.1 / 1 + 0.2   # bold label length + margin (rotated, so it needs height)
for (i in seq_along(B)) B[[i]]$lab <- lab_h(B[[i]]$phase)
dev.off(); unlink(tmp)

# Included box spans main + side columns when there is no side box (more room for long text)
last <- length(B)
B[[last]]$main <- box(rows[[last]]$main, x_main, cw[1] + hgap + cw[2])
y <- m + head_h + (if (has_other) 0.12 else 0)
ph_all <- vapply(B, `[[`, "", "phase")
for (i in seq_along(B)) {
  rh <- max(B[[i]]$main$h, B[[i]]$side$h %||% 0)
  if (sum(ph_all == B[[i]]$phase) == 1) rh <- max(rh, B[[i]]$lab)
  B[[i]]$top <- y; B[[i]]$rh <- rh
  B[[i]]$main$y <- y + (rh - B[[i]]$main$h) / 2
  if (!is.null(B[[i]]$side)) B[[i]]$side$y <- y + (rh - B[[i]]$side$h) / 2
  y <- y + rh + vgap
}
if (has_other) OB$y <- B[[1]]$top
H <- y - vgap + m

# ---- 4. Draw ----------------------------------------------------------------
col_line <- "#1f3b57"; arw <- arrow(length = unit(0.07, "in"), type = "closed")
Y <- function(v) H - v                    # convert top-down to grid's bottom-up
draw_box <- function(b, fill = "white") {
  grid.rect(b$x, Y(b$y), b$w, b$h, just = c("left", "top"), default.units = "in",
            gp = gpar(fill = fill, col = col_line, lwd = 0.9))
  for (k in seq_along(b$lines))
    grid.text(b$lines[k], b$x + pad, Y(b$y + pad + (k - 0.5) * lh), just = c("left", "centre"),
              default.units = "in", gp = gp_txt)
}
seg <- function(x0, y0, x1, y1, a = TRUE) grid.segments(x0, Y(y0), x1, Y(y1), default.units = "in",
  arrow = if (a) arw, gp = gpar(col = col_line, fill = col_line, lwd = 0.9))
render <- function() {
  grid.newpage()
  if (has_other) {
    hdr <- function(x0, x1, lab, fill) { grid.rect(x0, Y(m), x1 - x0, head_h, just = c("left", "top"), default.units = "in",
      gp = gpar(fill = fill, col = NA)); grid.text(lab, (x0 + x1) / 2, Y(m + head_h / 2), default.units = "in",
      gp = gpar(fontsize = fs, fontface = "bold")) }
    hdr(m, x_side + cw[2], if (is.null(I$registers)) "Identification of studies via databases" else "Identification of studies via databases and registers", "#f3c969")
    hdr(x_other, x_other + cw[3], "Via other methods", "#d9d9d9")
  }
  for (ph in unique(vapply(B, `[[`, "", "phase"))) {       # phase bars
    ii <- which(vapply(B, `[[`, "", "phase") == ph)
    y0 <- B[[min(ii)]]$top; y1 <- B[[max(ii)]]$top + B[[max(ii)]]$rh
    grid.roundrect(m, Y(y0), bar, y1 - y0, just = c("left", "top"), default.units = "in",
                   r = unit(0.05, "in"), gp = gpar(fill = "#a9c8e8", col = NA))
    grid.text(ph, m + bar / 2, Y((y0 + y1) / 2), rot = 90, default.units = "in",
              gp = gpar(fontsize = fs, fontface = "bold"))
  }
  for (i in seq_along(B)) {
    b <- B[[i]]; draw_box(b$main)
    if (!is.null(b$side)) {
      draw_box(b$side)
      yy <- (max(b$main$y, b$side$y) + min(b$main$y + b$main$h, b$side$y + b$side$h)) / 2
      seg(b$main$x + b$main$w, yy, b$side$x, yy)
    }
    if (i < length(B)) seg(x_main + cw[1] / 2, b$main$y + b$main$h, x_main + cw[1] / 2, B[[i + 1]]$main$y)
  }
  if (has_other) {
    draw_box(OB); lb <- B[[last]]$main; xo <- OB$x + OB$w / 2
    ye <- lb$y + lb$h / 2
    seg(xo, OB$y + OB$h, xo, ye, a = FALSE); seg(xo, ye, lb$x + lb$w, ye)
  }
}
png(paste0(out, ".png"), W, H, units = "in", res = dpi, type = "cairo", bg = "white"); render(); dev.off()
cairo_pdf(paste0(out, ".pdf"), W, H); render(); dev.off()

# ---- 5. Layout QC -----------------------------------------------------------
all_boxes <- c(unlist(lapply(B, function(b) list(b$main, b$side)), recursive = FALSE), if (has_other) list(OB))
all_boxes <- Filter(Negate(is.null), all_boxes)
fill_ratio <- vapply(all_boxes, function(b) (b$tw + 2 * pad) / b$w, 0)
ov <- 0
for (a in seq_along(all_boxes)) for (b in seq_along(all_boxes)) if (a < b) {
  p <- all_boxes[[a]]; q <- all_boxes[[b]]
  if (p$x < q$x + q$w && q$x < p$x + p$w && p$y < q$y + q$h && q$y < p$y + p$h) ov <- ov + 1
}
if (has_other) chk(OB$y + OB$h < B[[last]]$main$y,
  "other-methods connector would cross a box: make the other column box shorter or add rows")
qc <- c("# PRISMA flow QC", "",
        sprintf("- Size: %.2f x %.2f in at %d dpi", W, H, dpi),
        sprintf("- Box overlaps: %d", ov),
        sprintf("- Text width / box width: min %.2f, max %.2f (below ~0.55 means a box is too wide for its text)",
                min(fill_ratio), max(fill_ratio)),
        sprintf("- Count checks: %s", if (length(issues)) "FAIL" else "pass"),
        if (length(issues)) paste0("  - ", issues),
        "", "Visual checklist (inspect the PNG; fix and re-render until all pass):",
        "- [ ] Arrows start and end exactly on box edges; no arrow crosses a box or text",
        "- [ ] Boxes in a column share one width; rows align; spacing is even",
        "- [ ] No large empty areas; text is not cramped; nothing is clipped",
        "- [ ] Phase bars span exactly their rows; labels are centred",
        "- [ ] Every number matches the screening and extraction files")
writeLines(qc, paste0(out, "_qc.md")); cat(qc, sep = "\n")
if (length(issues)) quit(status = 2)
