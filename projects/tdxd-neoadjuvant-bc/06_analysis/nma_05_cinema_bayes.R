# Confidence in the Bayesian NMA estimates (CINeMA domains, rule-based), plus posterior probabilities.
# Replaces the earlier automated pre-assessment that used the frequentist (netmeta) estimates.
# Reads: bayes_fit_main.rds, bayes_nodesplit_main_summary.rds, ../05_extraction/nma_input.csv
# Writes: tables/bayes_all_contrasts_main.csv, ../08_reviews/cinema_bayes.csv, ../08_reviews/grade_summary.csv
#
# Rules (stated in the Methods; thresholds chosen after the first draft, before this re-rating):
#   imprecision   : clinically important zone OR 0.80-1.25. 95% CrI spans both 0.80 and 1.25 -> major concerns;
#                   CrI includes 1 or crosses one boundary of the zone -> some concerns; otherwise no concerns.
#   heterogeneity : 95% prediction interval would change the conclusion (CrI excludes 1 but PrI includes it, or PrI
#                   spans the whole zone while the CrI does not) -> some concerns.
#   incoherence   : Bayesian node-split P < 0.05 major, < 0.10 some; comparisons without a closed loop are
#                   "not assessable" (no downgrade; global design-by-treatment test P = 0.98, low power).
#   within-study bias: contribution-weighted RoB 2 of the direct comparisons (netmeta::netcontrib, random effects),
#                   RoB scored per comparison (low 1, some concerns 2, high 3): mean < 1.5 none, <= 2.25 some, else major.
#   indirectness and reporting bias: not rated.
#   Confidence starts high; one level down per "some", two per "major".
suppressPackageStartupMessages({ library(gemtc); library(netmeta); library(dplyr); library(readr) })
set.seed(20261208)
fit <- readRDS("bayes_fit_main.rds"); res <- fit$res
ns  <- readRDS("bayes_nodesplit_main_summary.rds")$p.value
d   <- read_csv("../05_extraction/nma_input.csv", show_col_types = FALSE)
lab <- c(TDXd_THP = "T-DXd-THP", TDXd = "T-DXd", A_HP = "Anthracycline-THP", TCbHP = "TCbHP", THP = "THP",
         TDM1P = "T-DM1+P", TDM1 = "T-DM1", HP = "HP (chemotherapy-free start)", TH = "TH", TP = "TP", SHRA1811 = "SHR-A1811")
trts <- as.character(fit$net$treatments$id)

# posterior draws of basic parameters and heterogeneity
S <- as.matrix(res$samples)
sdcol <- grep("^sd.d$", colnames(S), value = TRUE)
dvs <- function(a, b) {               # log OR of a vs b from relative.effect
  as.matrix(relative.effect(res, t1 = b, t2 = a, preserve.extra = FALSE)$samples)[, 1]
}
lo_hi <- function(x) quantile(x, c(0.5, 0.025, 0.975))

# comparison-level risk of bias (DESTINY-Breast11 differs by comparison: T-DXd-alone arm has non-concurrent controls)
score <- c(low = 1, some = 2, high = 3)
pw <- pairwise(treat = treatment, event = event, n = n, studlab = study, data = d, sm = "OR")
pw$rob_cmp <- mapply(function(s, t1, t2) {
  r <- d$rob[d$study == s & d$treatment %in% c(t1, t2)]
  max(score[r])                        # a comparison is as biased as its worse arm-level judgement
}, pw$studlab, pw$treat1, pw$treat2)
nm <- netmeta(pw, common = FALSE, random = TRUE, reference.group = "A_HP")
cm <- netcontrib(nm, common = FALSE, random = TRUE)$random
direct_rob <- vapply(colnames(cm), function(cc) {
  tt <- strsplit(cc, ":", fixed = TRUE)[[1]]
  k <- (pw$treat1 == tt[1] & pw$treat2 == tt[2]) | (pw$treat1 == tt[2] & pw$treat2 == tt[1])
  mean(pw$rob_cmp[k])
}, numeric(1))

zone <- c(0.80, 1.25)
pairs <- combn(trts, 2)
rows <- lapply(seq_len(ncol(pairs)), function(k) {
  a <- pairs[1, k]; b <- pairs[2, k]
  # orient so that the first-named regimen is the one with higher posterior median pCR
  x <- dvs(a, b); if (median(x) < 0) { tmp <- a; a <- b; b <- tmp; x <- -x }
  q <- exp(lo_hi(x)); pred <- exp(lo_hi(x + rnorm(length(x), 0, S[, sdcol])))
  ci_null <- q[2] < 1 & q[3] > 1
  imp <- if (q[2] < zone[1] & q[3] > zone[2]) "major" else
         if (ci_null | (q[2] < zone[2] & q[3] > zone[2]) | (q[2] < zone[1] & q[3] > zone[1])) "some" else "ok"
  het <- if ((!ci_null & pred[2] < 1 & pred[3] > 1) | (pred[2] < zone[1] & pred[3] > zone[2] & !(q[2] < zone[1] & q[3] > zone[2]))) "some" else "ok"
  hit <- ns[(ns$t1 == a & ns$t2 == b) | (ns$t1 == b & ns$t2 == a), ]
  inc <- if (nrow(hit)) { p <- hit$p[1]; if (p < 0.05) "major" else if (p < 0.10) "some" else "ok" } else "not assessable"
  key <- c(paste(a, b, sep = ":"), paste(b, a, sep = ":")); ri <- which(rownames(cm) %in% key)
  wsb <- if (length(ri)) { w <- cm[ri[1], ]; w <- w / sum(w); s <- sum(w * direct_rob[names(w)])
          if (s < 1.5) "ok" else if (s <= 2.25) "some" else "major" } else "not assessed"
  doms <- c(wsb, imp, het, inc)
  down <- sum(doms == "some") + 2 * sum(doms == "major")
  verdict <- function(v) c(ok = "no concerns", some = "some concerns", major = "major concerns")[v] %>% ifelse(is.na(.), v, .)
  data.frame(comparison = sprintf("%s vs %s", lab[a], lab[b]), t1 = a, t2 = b,
             OR = q[1], CrI_lo = q[2], CrI_hi = q[3], PrI_lo = pred[2], PrI_hi = pred[3],
             P_OR_gt_1 = mean(x > 0), P_OR_gt_1.25 = mean(x > log(1.25)),
             direct = length(ri) > 0 && any(colnames(cm) %in% key) && sum(cm[ri[1], colnames(cm) %in% key]) > 0,
             within_study_bias = verdict(wsb), imprecision = verdict(imp), heterogeneity = verdict(het),
             incoherence = verdict(inc), indirectness = "not rated", reporting_bias = "not rated",
             confidence = c("High", "Moderate", "Low", "Very low")[min(down, 3) + 1], row.names = NULL)
})
out <- bind_rows(rows) %>% arrange(t1 != "TDXd_THP", desc(OR))
write_csv(out, "tables/bayes_all_contrasts_main.csv")
dir.create("../08_reviews", showWarnings = FALSE)
write_csv(out %>% select(-t1, -t2), "../08_reviews/cinema_bayes.csv")

expl <- function(r) {
  f <- c(`within-study bias` = r$within_study_bias, imprecision = r$imprecision, heterogeneity = r$heterogeneity,
         incoherence = r$incoherence)
  f <- f[f != "no concerns"]
  paste0(paste(sprintf("%s: %s", names(f), f), collapse = "; "),
         if (length(f)) ". " else "", "Indirectness and reporting bias not rated.")
}
gs <- out %>% rowwise() %>% mutate(
  outcome = "pCR (ypT0/is ypN0)",
  estimate_or_95ci = sprintf("%.2f (%.2f-%.2f)", OR, CrI_lo, CrI_hi),
  quality_rating = toupper(confidence), explanation = expl(pick(everything())),
  study_design = "RCT", framework = "CINeMA domains on Bayesian estimates (4/6 domains, rule-based)") %>%
  ungroup() %>% select(outcome, comparison, estimate_or_95ci, quality_rating, explanation, study_design, framework)
write_csv(gs, "../08_reviews/grade_summary.csv")
print(out %>% filter(t1 %in% c("TDXd_THP", "TDXd") | t2 %in% c("TDXd_THP", "TDXd")) %>%
        mutate(across(where(is.numeric), ~ round(.x, 2))) %>%
        select(comparison, OR, CrI_lo, CrI_hi, P_OR_gt_1, P_OR_gt_1.25, within_study_bias, imprecision, heterogeneity, incoherence, confidence),
      width = 220)
