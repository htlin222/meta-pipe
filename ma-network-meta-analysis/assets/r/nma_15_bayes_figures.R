# =============================================================================
# nma_15_bayes_figures.R — Journal figures for the arm-level Bayesian NMA
# =============================================================================
# Draws figures ONLY from saved results, never by refitting, so every number in
# a figure matches the tables the manuscript cites (MCMC reruns drift slightly).
#
# Reads (from 06_analysis/, written by nma_15_bayes_armlevel.R):
#   tables/bayes_or_vs_ref_<tag>.csv, tables/bayes_sucra_<tag>.csv
#   bayes_fit_<tag>.rds                      (rank probabilities, trace plots)
#   bayes_nodesplit_<tag>_summary.rds        (optional; node-splitting)
# Writes figures/bayes_{forest,rankogram,nodesplit,trace}_<tag>.{png,pdf}
#
# Usage: Rscript nma_15_bayes_figures.R [tag]          (default tag: main)
# Configuration (environment variables, as for nma_15_bayes_armlevel.R):
#   NMA_REF_TREAT, NMA_LABELS, NMA_OUTCOME
#   NMA_SMALL_VALUES  only for a fit saved without a run record. The direction of benefit is
#                     read from the saved fit; a different value here stops the script.
# A saved fit that did not converge gets no figures (see nma_15_bayes_armlevel.R).
#   NMA_CI_SEP     interval separator: " to " (BMJ, default) or "-" (en dash, Lancet)
#   NMA_FIG_WIDTH  figure width in inches (default 7.1 = BMJ/Lancet two-column width)
#   NMA_FONT       font family (default "sans")
# House rules applied: no in-figure titles (captions carry them); reference row
# shown; "favours" labels under the axis; axis ticks at 0.25/0.5/1/2/4;
# figures sized at final print width with 8-9 pt text; PNG 300 dpi + vector PDF.
# After running, LOOK at every PNG and iterate (see SKILL.md "Figure polish loop").
# =============================================================================
suppressPackageStartupMessages({ library(ggplot2); library(readr); library(dplyr); library(patchwork) })
env <- function(k, d) { v <- Sys.getenv(k); if (nzchar(v)) v else d }
tag   <- commandArgs(trailingOnly = TRUE)[1]; if (is.na(tag)) tag <- "main"
# BMJ numbers: true minus sign, no separator up to 9999, thin space from 10 000
num_bmj <- function(b) {
  out <- ifelse(abs(b) >= 10000, formatC(abs(b), big.mark = "\u2009", format = "d"), format(abs(b), scientific = FALSE, trim = TRUE, drop0trailing = TRUE))
  ifelse(is.na(b), NA, paste0(ifelse(b < 0, "\u2212", ""), out))
}
OUT   <- env("NMA_OUTCOME", "event")
# The saved fit says which direction the SUCRA values in the tables were computed for, and whether
# the run converged. Before, the direction came from NMA_SMALL_VALUES alone: this script run by
# itself ("re-run it alone to restyle figures") after a lower-is-better analysis drew the rank
# probabilities and the "Favours" labels for higher-is-better, under the SUCRA values of the tables.
fit <- readRDS(sprintf("bayes_fit_%s.rds", tag))
if (identical(fit$meta$convergence, "NOT CONVERGED"))
  stop("bayes_fit_", tag, ".rds did not converge (", fit$meta$convergence_detail, "): no figures are drawn from it.", call. = FALSE)
SMALL <- fit$meta$small_values
asked <- Sys.getenv("NMA_SMALL_VALUES", "")
if (is.null(SMALL)) SMALL <- if (nzchar(asked)) asked else "undesirable"
if (!SMALL %in% c("undesirable", "desirable")) stop("NMA_SMALL_VALUES must be undesirable or desirable; got '", SMALL, "'", call. = FALSE)
if (nzchar(asked) && asked != SMALL)
  stop("NMA_SMALL_VALUES is '", asked, "' but bayes_fit_", tag, ".rds was fitted and ranked with '", SMALL,
       "'. Unset it, or re-run nma_15_bayes_armlevel.R with the direction you want.", call. = FALSE)
DIRN  <- if (SMALL == "desirable") -1 else 1
SEP   <- env("NMA_CI_SEP", " to "); if (SEP == "-") SEP <- "–"
W     <- as.numeric(env("NMA_FIG_WIDTH", "7.1")); FONT <- env("NMA_FONT", "sans")
BASE  <- 8.5; INK <- "#1f3b57"
dir.create("figures", showWarnings = FALSE)

fx <- read_csv(sprintf("tables/bayes_or_vs_ref_%s.csv", tag), show_col_types = FALSE)
rk <- read_csv(sprintf("tables/bayes_sucra_%s.csv", tag), show_col_types = FALSE)
REF <- env("NMA_REF_TREAT", setdiff(rk$treatment, fx$treatment)[1])
lab <- setNames(rk$treatment, rk$treatment)
lf <- env("NMA_LABELS", "")
if (nzchar(lf) && file.exists(lf)) { L <- read_csv(lf, show_col_types = FALSE); hit <- L$treatment %in% names(lab); lab[L$treatment[hit]] <- L$label[hit] }
f2  <- function(x) formatC(x, format = "f", digits = 2)
ci  <- function(m, lo, hi) sprintf("%s (%s%s%s)", f2(m), f2(lo), SEP, f2(hi))
thm <- theme_classic(base_size = BASE, base_family = FONT) +
  theme(axis.line = element_line(linewidth = 0.3), axis.ticks = element_line(linewidth = 0.3),
        strip.background = element_blank(), strip.text = element_text(face = "bold", hjust = 0))
save <- function(g, name, w, h) {
  ggsave(sprintf("figures/%s_%s.png", name, tag), g, width = w, height = h, dpi = 300, bg = "white")
  ggsave(sprintf("figures/%s_%s.pdf", name, tag), g, width = w, height = h, device = cairo_pdf)
}
# 1-2-5 ladder: evenly spaced in pairs on the log scale (0.5 and 2, 0.2 and 5), as in BMJ/Lancet forests;
# switch to a doubling ladder only when the 1-2-5 ladder would give fewer than 4 ticks
log_breaks <- function(lo, hi) {
  keep <- function(b) b[b >= lo / 1.15 & b <= hi * 1.15]
  b <- keep(c(0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100))
  if (length(b) < 4) b <- keep(c(0.125, 0.25, 0.5, 1, 2, 4, 8))
  b
}
fmt_b <- function(b) format(b, drop0trailing = TRUE, trim = TRUE)

# ---- 1. Forest vs reference (table layout) -----------------------------------
fp <- bind_rows(fx |> select(treatment, OR, OR_lo, OR_hi),
                tibble(treatment = REF, OR = 1, OR_lo = NA, OR_hi = NA)) |>
  left_join(rk |> select(treatment, SUCRA), by = "treatment") |>
  arrange(desc(SUCRA)) |>
  mutate(y = rev(seq_len(n())),
         lab = ifelse(treatment == REF, paste(lab[treatment], "(reference)"), lab[treatment]),
         est = ifelse(treatment == REF, "1 (reference)", ci(OR, OR_lo, OR_hi)),
         suc = sprintf("%.0f", 100 * SUCRA))
ny <- nrow(fp); ylim <- c(-0.1, ny + 1.1); hdr <- ny + 0.85
# BMJ: lower-case the first letter of an ordinary word ("anthracycline-THP"), never of an acronym ("T-DXd")
lc1 <- function(s) ifelse(grepl("^[A-Z][a-z]", s), paste0(tolower(substr(s, 1, 1)), substring(s, 2)), s)
fav <- c(paste("Favours", lc1(lab[REF])), "Favours regimen"); if (DIRN == -1) fav <- rev(fav)
txt_col <- function(col, head, hj = 0) ggplot(fp, aes(0, y)) +
  geom_text(aes(label = .data[[col]]), hjust = hj, size = BASE / .pt, family = FONT) +
  annotate("text", 0, hdr, label = head, hjust = hj, fontface = "bold", size = BASE / .pt, family = FONT) +
  scale_x_continuous(limits = c(0, 1), expand = c(0, 0)) +
  coord_cartesian(ylim = ylim, clip = "off") + theme_void() + theme(plot.margin = margin(2, 2, 22, 2))
br <- log_breaks(min(fp$OR_lo, na.rm = TRUE), max(fp$OR_hi, na.rm = TRUE))
p_for <- ggplot(fp, aes(OR, y)) +
  # null line spans the data rows only, not the header (as in published table-style forests)
  annotate("segment", x = 1, xend = 1, y = 0.4, yend = ny + 0.5, linewidth = 0.3, colour = "grey35") +
  geom_segment(aes(x = OR_lo, xend = OR_hi, yend = y), linewidth = 0.45, colour = INK, na.rm = TRUE) +
  geom_point(aes(shape = treatment == REF), size = 1.9, colour = INK, fill = "white") +
  scale_shape_manual(values = c(`FALSE` = 15, `TRUE` = 23), guide = "none") +
  scale_x_log10(breaks = br, labels = fmt_b) +
  coord_cartesian(ylim = ylim, clip = "off") +
  labs(x = sprintf("Odds ratio for %s (log scale)", OUT), y = NULL) + thm +
  theme(axis.line.y = element_blank(), axis.ticks.y = element_blank(), axis.text.y = element_blank(),
        plot.margin = margin(2, 6, 2, 6)) +
  annotate("text", 0.92, 0.2, label = fav[1], hjust = 1, size = (BASE - 1) / .pt, colour = "grey25", family = FONT) +
  annotate("text", 1.09, 0.2, label = fav[2], hjust = 0, size = (BASE - 1) / .pt, colour = "grey25", family = FONT)
wl <- max(strwidth_in <- nchar(fp$lab)) * 0.062 + 0.15
we <- max(nchar(c(fp$est, "Odds ratio (95% CrI)"))) * 0.062 + 0.1
wp <- W - wl - we - 0.75
g <- wrap_plots(txt_col("lab", "Regimen"), p_for, txt_col("est", "Odds ratio (95% CrI)"),
                txt_col("suc", "SUCRA, %"), nrow = 1, widths = c(wl, wp, we, 0.75))
save(g, "bayes_forest", W, 0.24 * ny + 0.85)

# ---- 2. Rankograms (ordered by SUCRA, cumulative curve overlaid) -------------
map_orig <- function(x) {
  x <- as.character(x)
  if (!is.null(fit$id_map) && isTRUE(fit$id_map$changed)) unname(fit$id_map$to_orig[x]) else x
}
rp <- gemtc::rank.probability(fit$res, preferredDirection = DIRN)
k <- ncol(rp)
rpl <- as.data.frame(as.table(unclass(rp))); names(rpl) <- c("treatment", "rank", "p")
rpl <- rpl |> mutate(rank = as.integer(rank), treatment = map_orig(treatment)) |>
  group_by(treatment) |> arrange(rank, .by_group = TRUE) |> mutate(cum = cumsum(p)) |> ungroup() |>
  left_join(rk |> select(treatment, SUCRA), by = "treatment") |>
  # name on line 1, SUCRA on line 2: no stacked parentheses, and a long name never pushes the value off the panel
  mutate(panel = factor(sprintf("%s\nSUCRA %.0f%%", lab[treatment], 100 * SUCRA)))
rpl$panel <- factor(rpl$panel, levels = unique(rpl$panel[order(-rpl$SUCRA)]))
nc <- if (k <= 6) 3 else 4
g2 <- ggplot(rpl, aes(rank, p)) +
  geom_col(fill = INK, width = 0.75) +
  geom_hline(yintercept = 0, linewidth = 0.3, colour = "grey20") +   # baseline in every panel, not only the bottom row
  geom_line(aes(y = cum), colour = "#c0392b", linewidth = 0.45) +
  facet_wrap(~ panel, ncol = nc) +
  scale_x_continuous(breaks = seq_len(k), expand = c(0.02, 0.02)) +
  scale_y_continuous(limits = c(0, 1), breaks = c(0, 0.5, 1), expand = c(0, 0)) +
  labs(x = sprintf("Rank (1 = best for %s)", OUT), y = "Probability") + thm +
  theme(panel.spacing = unit(0.5, "lines"), axis.text.x = element_text(size = BASE - 2))
save(g2, "bayes_rankogram", W, 1.45 * ceiling(k / nc) + 0.5)

# ---- 3. Node-splitting -------------------------------------------------------
nsf <- sprintf("bayes_nodesplit_%s_summary.rds", tag)
if (file.exists(nsf)) {
  ns <- readRDS(nsf)
  # gemtc returns treatment ids as factors: convert before indexing labels by name
  for (nm in c("p.value", "dir.effect", "ind.effect", "cons.effect")) { ns[[nm]]$t1 <- map_orig(ns[[nm]]$t1); ns[[nm]]$t2 <- map_orig(ns[[nm]]$t2) }
  pv <- ns$p.value; ef <- ns$dir.effect; ie <- ns$ind.effect; ne <- ns$cons.effect
  mk <- function(d, src) data.frame(t1 = d$t1, t2 = d$t2, src = src, OR = exp(d$pe), lo = exp(d$ci.l), hi = exp(d$ci.u))
  nd <- rbind(mk(ef, "Direct"), mk(ie, "Indirect"), mk(ne, "Network"))
  nd$comp <- sprintf("%s vs %s", lab[nd$t2], lab[nd$t1])
  pv$comp <- sprintf("%s vs %s", lab[pv$t2], lab[pv$t1])
  nd <- merge(nd, pv[, c("comp", "p")], by = "comp")
  comps <- unique(nd$comp); y <- 0; rows <- list(); heads <- list()
  for (cc in comps) {
    y <- y + 1; heads[[cc]] <- data.frame(comp = cc, y = y, p = nd$p[nd$comp == cc][1])
    for (s in c("Direct", "Indirect", "Network")) { y <- y + 1; rows[[length(rows) + 1]] <- cbind(nd[nd$comp == cc & nd$src == s, ], y = y) }
    y <- y + 0.4
  }
  R <- do.call(rbind, rows); H <- do.call(rbind, heads); ymax <- y
  R$y <- ymax + 1 - R$y; H$y <- ymax + 1 - H$y
  R$est <- ci(R$OR, R$lo, R$hi)
  H$lab <- sprintf("%s (P for inconsistency = %s)", H$comp, formatC(H$p, format = "f", digits = 2))
  yl <- c(0.4, ymax + 1.4); hd <- ymax + 1.1
  ltxt <- ggplot() + geom_text(data = H, aes(0, y, label = lab), hjust = 0, fontface = "bold", size = BASE / .pt, family = FONT) +
    annotate("text", 0, hd, label = "Comparison and source", hjust = 0, fontface = "bold", size = BASE / .pt, family = FONT) +
    geom_text(data = R, aes(0.06, y, label = src), hjust = 0, size = BASE / .pt, family = FONT) +
    scale_x_continuous(limits = c(0, 1), expand = c(0, 0)) + coord_cartesian(ylim = yl, clip = "off") + theme_void() +
    theme(plot.margin = margin(2, 2, 18, 2))
  rtxt <- ggplot(R, aes(0, y, label = est)) + geom_text(hjust = 0, size = BASE / .pt, family = FONT) +
    annotate("text", 0, hd, label = "Odds ratio (95% CrI)", hjust = 0, fontface = "bold", size = BASE / .pt, family = FONT) +
    scale_x_continuous(limits = c(0, 1), expand = c(0, 0)) + coord_cartesian(ylim = yl, clip = "off") + theme_void() +
    theme(plot.margin = margin(2, 2, 18, 2))
  brn <- log_breaks(min(R$lo), max(R$hi))
  # null line from the axis to the first comparison only, not through the header row
  pf <- ggplot(R, aes(OR, y)) + annotate("segment", x = 1, xend = 1, y = yl[1], yend = max(H$y) + 0.4, linewidth = 0.3, colour = "grey35") +
    geom_segment(aes(x = lo, xend = hi, yend = y), linewidth = 0.45, colour = INK) +
    geom_point(aes(shape = src), size = 1.8, colour = INK, fill = "white") +
    scale_shape_manual(values = c(Direct = 15, Indirect = 22, Network = 18), guide = "none") +
    scale_x_log10(breaks = brn, labels = fmt_b) + coord_cartesian(ylim = yl, clip = "off") +
    labs(x = "Odds ratio (log scale)", y = NULL) + thm +
    theme(axis.line.y = element_blank(), axis.ticks.y = element_blank(), axis.text.y = element_blank(), plot.margin = margin(2, 6, 4, 6))
  wl2 <- max(nchar(H$lab)) * 0.06 + 0.1
  g3 <- wrap_plots(ltxt, pf, rtxt, nrow = 1, widths = c(wl2, W - wl2 - 1.6, 1.5))
  save(g3, "bayes_nodesplit", W, 0.2 * ymax + 0.9)
}

# ---- 4. Trace plots (all basic parameters + heterogeneity SD) ---------------
sm <- fit$res$samples
long <- do.call(rbind, lapply(seq_along(sm), function(ch) {
  m <- as.matrix(sm[[ch]]); data.frame(iter = rep(stats::time(sm[[ch]]), ncol(m)), chain = factor(ch),
                                       par = rep(colnames(m), each = nrow(m)), value = as.vector(m))
}))
# autoburnin = FALSE: the R-hat of all saved draws, the number in tables/bayes_diagnostics_<tag>.csv and the
# one the convergence check uses. The default drops the first half of each chain and gave another value.
psrf <- coda::gelman.diag(sm, autoburnin = FALSE, multivariate = FALSE)$psrf[, 1]
nice <- function(p) {
  if (p == "sd.d") return("Heterogeneity SD")
  q <- strsplit(sub("^d\\.", "", p), ".", fixed = TRUE)[[1]]
  if (length(q) == 2) sprintf("%s vs %s (log OR)", lab[map_orig(q[2])], lab[map_orig(q[1])]) else p
}
pars <- unique(long$par)   # label each parameter once, not each of its draws
panel_of <- setNames(sprintf("%s\nR-hat %.2f", vapply(pars, nice, ""), psrf[pars]), pars)
long$panel <- factor(panel_of[long$par], levels = sort(unique(panel_of)))
g4 <- ggplot(long, aes(iter, value, colour = chain)) + geom_line(linewidth = 0.12, alpha = 0.7) +
  facet_wrap(~ panel, ncol = 3, scales = "free_y") +
  scale_colour_manual(values = c("#1f3b57", "#c0392b", "#2e8b57", "#d4a017"), name = "Chain") +
  scale_x_continuous(labels = num_bmj) + scale_y_continuous(labels = num_bmj) +
  labs(x = "Iteration", y = NULL) + thm +
  guides(colour = guide_legend(override.aes = list(linewidth = 0.8, alpha = 1))) +
  theme(strip.text = element_text(size = BASE - 1.5, face = "bold", lineheight = 0.95), axis.text = element_text(size = BASE - 2),
        legend.position = "bottom", legend.title = element_text(size = BASE - 1), legend.text = element_text(size = BASE - 1),
        legend.margin = margin(0, 0, 0, 0))
save(g4, "bayes_trace", W, 1.35 * ceiling(length(unique(long$par)) / 3) + 0.7)
cat("figures written for", tag, "\n")
