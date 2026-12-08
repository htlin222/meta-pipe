# Summarise Bayesian sensitivity analyses: OR (95% CrI) vs anthracycline-THP and SUCRA for the T-DXd nodes.
# Reads saved tables only (never refits). Figure: table-style forest, shape (not colour) distinguishes regimens.
suppressPackageStartupMessages({library(dplyr); library(readr); library(ggplot2); library(patchwork)})
runs <- c(main = "Main analysis (random effects, ITT)", fixed = "Fixed effect", hn05 = "Half-normal(0, 0.5) heterogeneity prior",
          evaluable = "Evaluable-patient denominators", noTDXdmono = "Excluding T-DXd monotherapy arm",
          noadaptive = "Excluding response-adapted trials",
          noderived = "Excluding counts derived from percentages", noChina = "Excluding China-only trials",
          turner15 = "Empirical prior, Turner 2015 (post hoc)", turner12 = "Empirical prior, Turner 2012 (post hoc)")
tab <- bind_rows(lapply(names(runs), function(t) {
  read_csv(sprintf("tables/bayes_or_vs_ref_%s.csv", t), show_col_types = FALSE) %>%
    filter(treatment %in% c("TDXd_THP", "TDXd")) %>% mutate(analysis = runs[[t]], key = t)
}))
out <- tab %>% mutate(OR_CrI = sprintf("%.2f (%.2f to %.2f)", OR, OR_lo, OR_hi), SUCRA = round(100 * SUCRA)) %>%
  select(analysis, treatment, OR_CrI, SUCRA)
write_csv(out, "tables/sensitivity_summary.csv")

BASE <- 8.5; INK <- "#1f3b57"; FONT <- Sys.getenv("NMA_FONT", "Inter")
tab$treatment <- recode(tab$treatment, TDXd_THP = "T-DXd-THP", TDXd = "T-DXd")
# one row per analysis x regimen, with a header row per analysis
rows <- list(); y <- 0
for (k in names(runs)) {
  d <- tab[tab$key == k, ]; d <- d[order(d$treatment != "T-DXd-THP"), ]
  y <- y + 1; rows[[length(rows) + 1]] <- data.frame(y = y, lab = runs[[k]], head = TRUE, OR = NA, lo = NA, hi = NA, tr = NA, txt = "")
  for (i in seq_len(nrow(d))) { y <- y + 1
    rows[[length(rows) + 1]] <- data.frame(y = y, lab = d$treatment[i], head = FALSE, OR = d$OR[i], lo = d$OR_lo[i], hi = d$OR_hi[i],
      tr = d$treatment[i], txt = sprintf("%.2f (%.2f to %.2f)", d$OR[i], d$OR_lo[i], d$OR_hi[i])) }
  y <- y + 0.35
}
r <- bind_rows(rows); ny <- max(r$y)
th <- theme_void(base_family = FONT) + theme(plot.margin = margin(0, 0, 0, 0))
yl <- scale_y_reverse(limits = c(ny + 2.1, -1.0), expand = c(0, 0))
pL <- ggplot(r) + geom_text(aes(0, y, label = lab, fontface = ifelse(head, "bold", "plain")), x = ifelse(r$head, 0, 0.06),
                            hjust = 0, size = BASE / .pt, family = FONT, colour = "black") +
  annotate("text", 0, -0.45, label = "Analysis", hjust = 0, vjust = 0, fontface = "bold", size = BASE / .pt, family = FONT) +
  xlim(0, 1) + yl + th
pd <- r[!r$head, ]
lims <- range(c(pd$lo, pd$hi)); lims <- c(min(lims[1], 0.9) / 1.1, max(lims[2], 1.1) * 1.1)
# null line spans the data rows only (not the header), as in Fig 3
pM <- ggplot(pd, aes(OR, y)) + annotate("segment", x = 1, xend = 1, y = min(r$y) - 0.5, yend = ny + 0.5, linewidth = 0.3, colour = "grey30") +
  geom_errorbarh(aes(xmin = lo, xmax = hi), height = 0, linewidth = 0.45, colour = INK) +
  geom_point(aes(shape = tr), size = 1.9, colour = INK, fill = "white", stroke = 0.6) +
  scale_shape_manual(values = c("T-DXd-THP" = 15, "T-DXd" = 22), guide = "none") +
  annotate("text", x = c(0.92, 1.09), y = ny + 1.1, label = c("Favours\nanthracycline-THP", "Favours\nT-DXd regimen"),
           hjust = c(1, 0), vjust = 0.5, size = (BASE - 1.5) / .pt, family = FONT, lineheight = 0.9, colour = "grey25") +
  scale_x_log10(limits = lims, breaks = c(0.25, 0.5, 1, 2, 4), labels = c("0.25", "0.5", "1", "2", "4")) + yl +
  labs(x = "Odds ratio (log scale)") +
  theme_classic(base_size = BASE, base_family = FONT) +
  theme(axis.line.y = element_blank(), axis.ticks.y = element_blank(), axis.text.y = element_blank(), axis.title.y = element_blank(),
        axis.line.x = element_line(linewidth = 0.3), axis.text.x = element_text(colour = "black"), plot.margin = margin(0, 4, 0, 4))
pR <- ggplot(r) + geom_text(aes(0, y, label = txt), hjust = 0, size = BASE / .pt, family = FONT) +
  annotate("text", 0, -0.45, label = "Odds ratio (95% CrI)", hjust = 0, vjust = 0, fontface = "bold", size = BASE / .pt, family = FONT) +
  xlim(0, 1) + yl + th
g <- pL + pM + pR + plot_layout(widths = c(2.6, 2.4, 1.6))
H <- 0.2 * ny + 1.1
ggsave("figures/sensitivity_forest.png", g, width = 7.1, height = H, dpi = 300, bg = "white")
ggsave("figures/sensitivity_forest.pdf", g, width = 7.1, height = H, device = cairo_pdf)
print(out, n = 30)
