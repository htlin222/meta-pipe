# RoB 2 traffic-light plot for pCR (05_extraction/rob_and_tdxd/rob2.csv)
suppressPackageStartupMessages({library(ggplot2); library(tidyr); library(readr); library(dplyr)})
r <- read_csv("../05_extraction/rob_and_tdxd/rob2.csv", show_col_types = FALSE)
r <- r %>% filter(!grepl("I-SPY2|WSG-ADAPT-TP", trial))   # not in the network
l <- r %>% select(trial, D1_randomisation:overall) %>% pivot_longer(-trial, names_to = "domain", values_to = "j") %>%
  mutate(j = factor(j, levels = c("Low", "Some concerns", "High")),
         domain = factor(domain, levels = c("D1_randomisation", "D2_deviations", "D3_missing", "D4_measurement", "D5_selection", "overall"),
                         labels = c("D1\nRandomisation", "D2\nDeviations", "D3\nMissing data", "D4\nMeasurement", "D5\nReporting", "Overall")))
g <- ggplot(l, aes(domain, trial, fill = j)) + geom_tile(colour = "white", linewidth = 1) +
  scale_fill_manual(values = c(Low = "#2e7d32", "Some concerns" = "#f9a825", High = "#c62828"), name = NULL, drop = FALSE) +
  labs(x = NULL, y = NULL) + theme_minimal(base_size = 10) + theme(legend.position = "bottom", panel.grid = element_blank())
ggsave("figures/rob2_traffic_light.png", g, width = 8, height = 6, dpi = 300, bg = "white")
