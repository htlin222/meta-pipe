#!/usr/bin/env Rscript
# =============================================================================
# make_readme_figures.R — regenerate the README images (light + dark variants)
# =============================================================================
# Outputs (docs/assets/readme/):
#   pipeline-light.svg / pipeline-dark.svg     stage diagram (transparent background)
#   nma-showcase-light.png / -dark.png         nmakit network / league / forest / beading
#   social-preview.png                         1280x640 card for GitHub Settings > Social preview
# Data: ma-network-meta-analysis/assets/nmakit/examples/example_continuous_long.csv
#       (Franchini et al. 2012, dopamine agonists in Parkinson's disease, OFF-time mean difference;
#        shipped with netmeta as `parkinson`). Five treatments keep every panel legible at README width.
# Usage: Rscript tooling/scripts/make_readme_figures.R   (from the repository root)
# The dark PNG is derived from the light render in CIELAB: neutral pixels (background, text, rules) have
# their lightness inverted onto GitHub's dark palette, while saturated colours (beads, markers, nodes)
# keep their lightness, so treatment colours match the light image. Dark saturated fills (navy league
# diagonal) are inverted too, which keeps their white labels readable.
# =============================================================================

root <- tryCatch(system("git rev-parse --show-toplevel", intern = TRUE), error = function(e) ".")
out <- file.path(root, "docs", "assets", "readme")
dir.create(out, recursive = TRUE, showWarnings = FALSE)
source(file.path(root, "ma-network-meta-analysis", "assets", "nmakit", "nmakit.R"))

# --- 1. nmakit figures (Lancet style) ----------------------------------------------
tmp <- file.path(tempdir(), "readme_nmakit")
res <- nma_run(file.path(root, "ma-network-meta-analysis", "assets", "nmakit", "examples", "example_continuous_long.csv"),
               sm = "MD", small_values = "desirable", reference = "Placebo", outcome = "OFF time (hours)",
               style = "lancet", figures = c("network", "league", "forest", "beading"), extras = character(0),
               formats = "png", dpi = 300, outdir = tmp, verbose = FALSE, cache = FALSE)
stopifnot(all(res$figures$qc$pass))
png_of <- function(n) file.path(tmp, "figures", paste0(n, ".png"))

# --- 2. 2x2 showcase composite -------------------------------------------------------
compose <- function(file, panels, titles, width_px = 1800, font) {
  # rows sized to the tallest panel at column width, so short panels leave no empty bands
  imgs <- lapply(panels, png::readPNG)
  pad <- 36; title_h <- 56; col_w <- (width_px - 3 * pad) / 2
  h_at <- vapply(imgs, function(im) col_w * nrow(im) / ncol(im), 0)
  row_h <- c(max(h_at[1:2]), max(h_at[3:4])) + title_h
  height_px <- round(sum(row_h) + 3 * pad)
  ragg::agg_png(file, width = width_px, height = height_px, res = 150, background = "white")
  grid::grid.newpage()
  px <- function(v) grid::unit(v, "native")
  py <- function(v) grid::unit(height_px - v, "native")   # measure y from the top
  grid::pushViewport(grid::viewport(xscale = c(0, width_px), yscale = c(0, height_px)))
  for (k in seq_along(imgs)) {
    r <- (k - 1) %/% 2 + 1; c <- (k - 1) %% 2 + 1
    x <- pad + (c - 1) * (col_w + pad); y <- pad + if (r == 1) 0 else row_h[1] + pad
    grid::grid.text(paste0(LETTERS[k], "   ", titles[k]), x = px(x), y = py(y + 30), just = c("left", "centre"),
                    gp = grid::gpar(fontsize = 13, fontface = "bold", fontfamily = font, col = "#1f2328"))
    grid::grid.raster(imgs[[k]], x = px(x), y = py(y + title_h), width = grid::unit(col_w / width_px, "npc"),
                      height = grid::unit(h_at[k] / height_px, "npc"),
                      just = c("left", "top"))
  }
  grDevices::dev.off()
  file
}

# Lightness inversion in CIELAB: white -> GitHub dark canvas, black -> GitHub dark foreground.
darken <- function(src, dst, bg_L = 6.5, fg_L = 92) {
  im <- png::readPNG(src)
  if (dim(im)[3] == 4) im <- im[, , 1:3]
  d <- dim(im)
  rgb <- cbind(as.vector(im[, , 1]), as.vector(im[, , 2]), as.vector(im[, , 3])) * 255
  lab <- farver::convert_colour(rgb, from = "rgb", to = "lab")
  L <- lab[, 1]; C <- sqrt(lab[, 2]^2 + lab[, 3]^2)
  inv <- fg_L - (L / 100) * (fg_L - bg_L)
  clamp <- function(x) pmin(1, pmax(0, x))
  keep <- clamp((C - 12) / 22) * clamp((L - 34) / 10)   # 1 = saturated & not dark: keep lightness
  lab[, 1] <- keep * L + (1 - keep) * inv
  back <- farver::convert_colour(lab, from = "lab", to = "rgb") / 255
  back[back < 0] <- 0; back[back > 1] <- 1
  png::writePNG(array(back, dim = d), dst)
  dst
}

font <- res$figures$font
light <- compose(file.path(out, "nma-showcase-light.png"),
                 c(png_of("fig1_network"), png_of("fig2_league"), png_of("fig3_forest"), png_of("fig4_beading")),
                 c("Network graph", "League table", "Forest plot vs placebo", "Beading plot"),
                 font = font)
darken(light, file.path(out, "nma-showcase-dark.png"))

# --- 3. Pipeline diagram (SVG, light + dark) -----------------------------------------
stages <- list(
  c("00", "Topic", "feasibility check"), c("01", "Protocol", "PICO \u00b7 PROSPERO"),
  c("02", "Search", "PubMed \u00b7 Scopus \u00b7 more"), c("03", "Screening", "dual AI review \u00b7 \u03ba"),
  c("04", "Full text", "open-access retrieval"), c("05", "Extraction", "arm data \u00b7 RoB 2"),
  c("06", "Analysis", "pairwise MA \u00b7 NMA"), c("07", "Manuscript", "Quarto \u00b7 PRISMA 2020"),
  c("08", "Certainty", "GRADE \u00b7 CINeMA"), c("09", "QA", "overclaim audit \u00b7 score"),
  c("10", "Submission", "checklists"))
svg_pipeline <- function(theme) {
  pal <- if (theme == "dark") list(fill = "#161b22", stroke = "#30363d", text = "#e6edf3", sub = "#9198a1", accent = "#4493f8", arrow = "#6e7681")
         else list(fill = "#f6f8fa", stroke = "#d0d7de", text = "#1f2328", sub = "#59636e", accent = "#0969da", arrow = "#8c959f")
  W <- 960; bw <- 156; bh <- 66; gap <- 32; per_row <- 5
  x0 <- (W - (per_row * bw + (per_row - 1) * gap)) / 2
  rows <- split(seq_along(stages), ceiling(seq_along(stages) / per_row))
  H <- length(rows) * (bh + 44) + 16
  esc <- function(s) gsub("&", "&amp;", s, fixed = TRUE)
  parts <- c(sprintf('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif" role="img" aria-labelledby="t">', W, H, W, H),
             '<title id="t">meta-pipe stages: topic, protocol, search, screening, full text, extraction, analysis, manuscript, certainty of evidence, quality assurance, submission</title>',
             sprintf('<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="%s"/></marker></defs>', pal$arrow))
  pos <- list()
  for (ri in seq_along(rows)) {
    idx <- rows[[ri]]; y <- 12 + (ri - 1) * (bh + 44)
    for (j in seq_along(idx)) {
      k <- idx[j]
      jj <- if (ri %% 2 == 1) j else per_row - j + 1          # snake layout: row 2 runs right-to-left
      x <- x0 + (jj - 1) * (bw + gap)
      pos[[k]] <- c(x, y)
      s <- stages[[k]]; hl <- s[1] == "06"
      parts <- c(parts,
        sprintf('<rect x="%.1f" y="%.1f" width="%d" height="%d" rx="10" fill="%s" stroke="%s" stroke-width="%s"/>',
                x, y, bw, bh, pal$fill, if (hl) pal$accent else pal$stroke, if (hl) "2" else "1"),
        sprintf('<text x="%.1f" y="%.1f" font-size="11" font-weight="600" fill="%s">%s</text>', x + 12, y + 20, pal$accent, s[1]),
        sprintf('<text x="%.1f" y="%.1f" font-size="15" font-weight="600" fill="%s">%s</text>', x + 34, y + 21, pal$text, esc(s[2])),
        sprintf('<text x="%.1f" y="%.1f" font-size="11.5" fill="%s">%s</text>', x + 12, y + 48, pal$sub, esc(s[3])))
    }
  }
  for (k in seq_len(length(stages) - 1)) {
    a <- pos[[k]]; b <- pos[[k + 1]]
    if (abs(a[2] - b[2]) < 1) {
      if (b[1] > a[1]) parts <- c(parts, sprintf('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="1.6" marker-end="url(#a)"/>', a[1] + bw + 3, a[2] + bh / 2, b[1] - 4, b[2] + bh / 2, pal$arrow))
      else parts <- c(parts, sprintf('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="1.6" marker-end="url(#a)"/>', a[1] - 3, a[2] + bh / 2, b[1] + bw + 4, b[2] + bh / 2, pal$arrow))
    } else {
      parts <- c(parts, sprintf('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="1.6" marker-end="url(#a)"/>', a[1] + bw / 2, a[2] + bh + 3, b[1] + bw / 2, b[2] - 4, pal$arrow))
    }
  }
  c(parts, "</svg>")
}
for (th in c("light", "dark")) writeLines(svg_pipeline(th), file.path(out, sprintf("pipeline-%s.svg", th)))

# --- 4. Social preview card (1280 x 640) ---------------------------------------------
ragg::agg_png(file.path(out, "social-preview.png"), width = 1280, height = 640, res = 96, background = "white")
grid::grid.newpage()
grid::grid.rect(gp = grid::gpar(fill = "#ffffff", col = NA))
grid::grid.rect(x = 0, width = grid::unit(10, "points"), just = "left", gp = grid::gpar(fill = "#0B4F9C", col = NA))
grid::grid.text("meta-pipe", x = 0.05, y = 0.78, just = "left", gp = grid::gpar(fontsize = 54, fontface = "bold", fontfamily = font, col = "#1f2328"))
grid::grid.text("AI-assisted systematic review\n& meta-analysis pipeline", x = 0.05, y = 0.56, just = "left",
                gp = grid::gpar(fontsize = 26, fontfamily = font, col = "#1f2328", lineheight = 1.15))
grid::grid.text("PRISMA 2020 \u00b7 pairwise & network meta-analysis\nGRADE / CINeMA \u00b7 Quarto manuscript \u00b7 Claude Code",
                x = 0.05, y = 0.30, just = "left", gp = grid::gpar(fontsize = 17, fontfamily = font, col = "#59636e", lineheight = 1.3))
grid::grid.text("github.com/htlin222/meta-pipe", x = 0.05, y = 0.1, just = "left", gp = grid::gpar(fontsize = 15, fontfamily = font, col = "#0969da"))
sc <- png::readPNG(light)
grid::pushViewport(grid::viewport(x = 0.76, y = 0.5, width = 0.44, height = 0.88))
grid::grid.raster(sc, height = grid::unit(1, "npc"))
grid::popViewport()
grDevices::dev.off()

cat("README images written to", out, "\n")
print(file.info(list.files(out, full.names = TRUE))[, "size", drop = FALSE])
