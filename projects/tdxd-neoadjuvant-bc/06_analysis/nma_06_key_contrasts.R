# Key contrasts across the primary and all sensitivity models (reads saved fits; never refits).
# The T-DXd-THP vs anthracycline-THP contrast rests on DESTINY-Breast11 alone, so its point estimate cannot move
# unless that trial's data change; the contrasts with anthracycline-free regimens depend on the rest of the network.
suppressPackageStartupMessages({ library(gemtc); library(dplyr); library(readr) })
runs <- c(main = "Primary (random effects, U(0,2) prior, ITT)", fixed = "Fixed effect",
          hn05 = "Half-normal(0, 0.5) heterogeneity prior", turner15 = "Empirical prior, Turner 2015",
          turner12 = "Empirical prior, Turner 2012", evaluable = "Evaluable-patient denominators",
          noTDXdmono = "Excluding T-DXd-alone arm", noadaptive = "Excluding response-adapted trials",
          noderived = "Excluding counts derived from percentages", noChina = "Excluding China-only trials",
          tryphaenaPub = "TRYPHAENA publication counts", splitAnthra = "TRAIN-2 anthracycline arm split")
cons <- list(c("TDXd_THP", "A_HP"), c("TDXd_THP", "THP"), c("TDXd_THP", "TCbHP"), c("TDXd", "A_HP"))
clab <- c("T-DXd-THP vs anthracycline-THP", "T-DXd-THP vs THP", "T-DXd-THP vs TCbHP", "T-DXd vs anthracycline-THP")
out <- bind_rows(lapply(names(runs), function(t) {
  f <- readRDS(sprintf("bayes_fit_%s.rds", t)); tr <- as.character(f$net$treatments$id)
  bind_rows(lapply(seq_along(cons), function(i) {
    a <- cons[[i]][1]; b <- cons[[i]][2]
    if (!all(c(a, b) %in% tr)) return(NULL)
    x <- as.matrix(relative.effect(f$res, t1 = b, t2 = a, preserve.extra = FALSE)$samples)[, 1]
    q <- exp(quantile(x, c(.5, .025, .975)))
    data.frame(key = t, analysis = runs[[t]], contrast = clab[i], OR = q[1], lo = q[2], hi = q[3],
               P_gt_1 = mean(x > 0), n_trials = length(unique(f$net$data.ab$study)), row.names = NULL)
  }))
}))
write_csv(out, "tables/key_contrasts_sensitivity.csv")
w <- out %>% mutate(cell = sprintf("%.2f (%.2f to %.2f); %.0f%%", OR, lo, hi, 100 * P_gt_1)) %>%
  select(analysis, n_trials, contrast, cell) %>% tidyr::pivot_wider(names_from = contrast, values_from = cell)
write_csv(w, "tables/key_contrasts_sensitivity_wide.csv")
print(as.data.frame(w))
