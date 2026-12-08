# Summarise Bayesian sensitivity analyses: OR (95% CrI) vs anthracycline-THP, and SUCRA for the T-DXd nodes
suppressPackageStartupMessages({library(dplyr); library(readr); library(ggplot2)})
runs <- c(main = "Main: random effects, sd ~ U(0,2), ITT", fixed = "Fixed effect", hn05 = "Random effects, sd ~ half-normal(0, 0.5)",
          evaluable = "Evaluable-patient denominators", noTDXdmono = "Excluding T-DXd monotherapy arm (closed early)",
          noadaptive = "Excluding response-adapted trials (PHERGain, Neo-peaks)",
          noderived = "Excluding counts derived from percentages", noChina = "Excluding China-only trials")
tab <- bind_rows(lapply(names(runs), function(t) {
  f <- read_csv(sprintf("tables/bayes_or_vs_ref_%s.csv", t), show_col_types = FALSE)
  f %>% filter(treatment %in% c("TDXd_THP", "TDXd")) %>% mutate(analysis = runs[[t]], key = t)
}))
k <- bind_rows(lapply(names(runs), function(t) read_csv(sprintf("tables/bayes_league_%s.csv", t), show_col_types = FALSE) %>% mutate(key = t)))
out <- tab %>% mutate(OR_CrI = sprintf("%.2f (%.2f to %.2f)", OR, OR_lo, OR_hi), SUCRA = round(100 * SUCRA)) %>%
  select(analysis, treatment, OR_CrI, SUCRA)
write_csv(out, "tables/sensitivity_summary.csv")
tab$analysis <- factor(tab$analysis, levels = rev(runs))
tab$treatment <- recode(tab$treatment, TDXd_THP = "T-DXd-THP", TDXd = "T-DXd monotherapy")
g <- ggplot(tab, aes(OR, analysis, xmin = OR_lo, xmax = OR_hi, colour = treatment)) +
  geom_vline(xintercept = 1, linetype = 2, colour = "grey50") +
  geom_pointrange(position = position_dodge(width = 0.5)) + scale_x_log10() +
  scale_colour_manual(values = c("T-DXd-THP" = "#1f4e79", "T-DXd monotherapy" = "#c55a11")) +
  labs(x = "Odds ratio for pCR vs anthracycline-THP (95% CrI, log scale)", y = NULL, colour = NULL) +
  theme_minimal(base_size = 11) + theme(legend.position = "top")
ggsave("figures/sensitivity_forest.png", g, width = 9, height = 5.5, dpi = 300)
print(out, n = 30)
