# RoB 2 traffic-light plot for pCR (05_extraction/rob_and_tdxd/rob2.csv).
# Judgements are coded by symbol as well as fill so the figure reads in greyscale (BMJ: legends must not rely on colour).
suppressPackageStartupMessages({library(ggplot2); library(tidyr); library(readr); library(dplyr)})
FONT <- Sys.getenv("NMA_FONT", "Inter"); BASE <- 8.5
r <- read_csv("../05_extraction/rob_and_tdxd/rob2.csv", show_col_types = FALSE)
r <- r %>% filter(!grepl("I-SPY2|WSG-ADAPT-TP", trial))   # not in the network
lv <- c("Low", "Some concerns", "High")
# display names consistent with the other figures and the text
relabel <- c("LiJJ2025 (SHR-A1811)" = "SHR-A1811 (Li 2025)",
             "DESTINY-Breast11 (T-DXd-THP vs ddAC-THP)" = "DESTINY-Breast11 (T-DXd-THP vs anthracycline-THP)",
             "DESTINY-Breast11 (T-DXd alone vs ddAC-THP)" = "DESTINY-Breast11 (T-DXd vs anthracycline-THP)",
             "WSG-ADAPT-HER2+/HR-" = "WSG-ADAPT HER2+/HR\u2212")
r$trial <- ifelse(r$trial %in% names(relabel), relabel[r$trial], r$trial)
l <- r %>% select(trial, D1_randomisation:overall) %>% pivot_longer(-trial, names_to = "domain", values_to = "j") %>%
  mutate(j = factor(j, levels = lv), trial = factor(trial, levels = rev(unique(trial)[order(tolower(unique(trial)))])),
         domain = factor(domain, levels = c("D1_randomisation", "D2_deviations", "D3_missing", "D4_measurement", "D5_selection", "overall"),
                         labels = c("D1", "D2", "D3", "D4", "D5", "Overall")))
sym <- c(Low = "+", "Some concerns" = "\u2212", High = "\u00d7")
fil <- c(Low = "#2e7d32", "Some concerns" = "#f2b01e", High = "#c62828")
present <- lv[lv %in% l$j]
g <- ggplot(l, aes(domain, trial)) +
  geom_point(aes(fill = j), shape = 21, size = 6.2, colour = "grey20", stroke = 0.3) +
  geom_text(aes(label = sym[as.character(j)]), size = 4.2, family = FONT, fontface = "bold",
            colour = ifelse(l$j == "Some concerns", "black", "white")) +
  geom_vline(xintercept = 5.5, linewidth = 0.3, colour = "grey60") +
  scale_fill_manual(values = fil[present], guide = "none") +
  scale_x_discrete(position = "top") +
  labs(x = NULL, y = NULL,
       caption = paste0("Judgement: ", paste(sprintf("%s %s", sym[present], tolower(c(Low = "low risk of bias", "Some concerns" = "some concerns", High = "high risk of bias")[present])), collapse = "; "), ".\n",
                        "D1 randomisation process; D2 deviations from intended interventions; D3 missing outcome data;\nD4 measurement of the outcome; D5 selection of the reported result.")) +
  theme_minimal(base_size = BASE, base_family = FONT) +
  theme(panel.grid = element_blank(), legend.position = "bottom", axis.text = element_text(colour = "black"),
        axis.text.x.top = element_text(face = "bold"), plot.caption = element_text(hjust = 0, size = BASE - 1),
        plot.caption.position = "plot", legend.title = element_text(face = "bold"))
H <- 0.27 * nlevels(l$trial) + 1.5
ggsave("figures/rob2_traffic_light.png", g, width = 5.8, height = H, dpi = 300, bg = "white")
ggsave("figures/rob2_traffic_light.pdf", g, width = 5.8, height = H, device = cairo_pdf)
