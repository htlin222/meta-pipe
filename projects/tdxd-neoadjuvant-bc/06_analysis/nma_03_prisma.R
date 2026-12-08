# PRISMA 2020 flow diagram; counts from 02_search logs, 03_screening/screening_final.csv, 05_extraction
suppressPackageStartupMessages(library(ggplot2))
b <- data.frame(
  x = c(1, 3.3, 1, 3.3, 1, 3.3, 1, 3.3, 5.6),
  y = c(9, 9, 7, 7, 5, 5.25, 2.2, 2.2, 5.25),
  w = c(1.9, 1.9, 1.9, 1.9, 1.9, 2.1, 1.9, 1.9, 1.9),
  h = c(1.3, 1.3, 0.9, 0.9, 1.1, 2.3, 1.5, 1.5, 1.5),
  label = c(
    "Records identified\nPubMed n = 229\nScopus n = 461\n(two search rounds)",
    "Removed before screening\nDuplicates n = 198",
    "Records screened\n(title/abstract, dual review)\nn = 492",
    "Records excluded\nn = 415",
    "Reports assessed for eligibility\nn = 77\n(45 trials or analyses)",
    "Excluded (by trial or analysis):\nbiosimilar or IV vs SC route, 8\nall arms in one node, 5\none arm maps to a node, 8\nno arm maps to a node, 4\nno observed counts (I-SPY2), 1\npooled/secondary analyses only, 4",
    "Included in the HER2-positive NMA\n14 RCTs (35 reports)\n31 arms, 5,471 patients",
    "Narrative synthesis of\nneoadjuvant T-DXd outside the network\nI-SPY2.2 (2 reports), TALENT",
    "Other sources (data only)\nClinicalTrials.gov results,\nFDA label, meeting reports"))
g <- ggplot(b) + geom_rect(aes(xmin = x - w/2 - .05, xmax = x + w/2 + .05, ymin = y - h/2, ymax = y + h/2), fill = "white", colour = "#1f4e79") +
  geom_text(aes(x, y, label = label), size = 2.9, lineheight = .95) +
  annotate("segment", x = 1, xend = 1, y = c(8.35, 6.55, 4.45), yend = c(7.45, 5.55, 2.95), arrow = arrow(length = unit(.15, "cm"))) +
  annotate("segment", x = 1, xend = 3.3, y = 3.7, yend = 3.7) + annotate("segment", x = 3.3, xend = 3.3, y = 3.7, yend = 2.95, arrow = arrow(length = unit(.15, "cm"))) +
  annotate("segment", x = c(1.95, 1.95, 1.95), xend = c(2.35, 2.35, 2.2), y = c(9, 7, 5.15), yend = c(9, 7, 5.15), arrow = arrow(length = unit(.15, "cm"))) +
  annotate("segment", x = 5.6, xend = 5.6, y = 4.5, yend = 2.2) + annotate("segment", x = 5.6, xend = 4.36, y = 2.2, yend = 2.2, arrow = arrow(length = unit(.15, "cm"))) +
  annotate("text", x = -0.15, y = c(9, 6, 2.2), label = c("Identification", "Screening", "Included"), angle = 90, fontface = "bold", size = 3.2) +
  xlim(-0.3, 6.6) + ylim(1.4, 9.8) + theme_void()
ggsave("figures/prisma_flow.png", g, width = 8.5, height = 7, dpi = 300, bg = "white")
