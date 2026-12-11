# CINeMA indirectness domain for the Bayesian estimates, added to the four domains rated in nma_05.
# Run after nma_05_cinema_bayes.R. Reads ../05_extraction/nma_input.csv and ../08_reviews/cinema_bayes.csv;
# rewrites ../08_reviews/cinema_bayes.csv, ../08_reviews/grade_summary.csv and tables/bayes_indirectness_main.csv.
#
# Rule (post hoc, set when the methods gate asked for the domain; stated in the Methods):
#   study level : response adapted trials (PHERGain, Neo-peaks) = some concerns, because patients' treatment changed
#                 with early response, so their arms do not deliver the fixed regimen that defines the node.
#                 Every other trial enrolled the protocol population (HER2-positive stage I-III, neoadjuvant) and
#                 reported ITT total pCR = low concerns.
#   comparison  : contribution-weighted mean (netmeta::netcontrib, random effects) of the study-level scores
#                 (low 1, some 2), the same weighting as within-study bias: < 1.5 no concerns, otherwise some concerns.
#   Confidence is lowered one further level for some concerns. For estimates with no direct evidence the explanation
#   also cites the transitivity check (06_analysis/exchangeability_report.md, nma_17).
suppressPackageStartupMessages({ library(netmeta); library(dplyr); library(readr) })
d <- read_csv("../05_extraction/nma_input.csv", show_col_types = FALSE)
adaptive <- c("PHERGain 2021", "Neo-peaks 2020")
lab <- c(TDXd_THP = "T-DXd-THP", TDXd = "T-DXd", A_HP = "Anthracycline-THP", TCbHP = "TCbHP", THP = "THP",
         TDM1P = "T-DM1+P", TDM1 = "T-DM1", HP = "HP (chemotherapy-free start)", TH = "TH", TP = "TP", SHRA1811 = "SHR-A1811")
pw <- pairwise(treat = treatment, event = event, n = n, studlab = study, data = d, sm = "OR")
pw$ind <- ifelse(pw$studlab %in% adaptive, 2, 1)
nm <- netmeta(pw, common = FALSE, random = TRUE, reference.group = "A_HP")
cm <- netcontrib(nm, common = FALSE, random = TRUE)$random
direct_ind <- vapply(colnames(cm), function(cc) {
  tt <- strsplit(cc, ":", fixed = TRUE)[[1]]
  k <- (pw$treat1 == tt[1] & pw$treat2 == tt[2]) | (pw$treat1 == tt[2] & pw$treat2 == tt[1])
  mean(pw$ind[k])
}, numeric(1))
code <- setNames(names(lab), lab)
cin <- read_csv("../08_reviews/cinema_bayes.csv", show_col_types = FALSE)
score <- vapply(cin$comparison, function(cmp) {
  tt <- strsplit(cmp, " vs ", fixed = TRUE)[[1]]; a <- code[tt[1]]; b <- code[tt[2]]
  ri <- which(rownames(cm) %in% c(paste(a, b, sep = ":"), paste(b, a, sep = ":")))
  if (!length(ri)) return(NA_real_)
  w <- cm[ri[1], ]; w <- w / sum(w); sum(w * direct_ind[names(w)])
}, numeric(1))
levels_ <- c("High", "Moderate", "Low", "Very low")
cin <- cin %>% mutate(
  indirectness_score = round(score, 3),
  indirectness = ifelse(is.na(score), "not assessed", ifelse(score < 1.5, "no concerns", "some concerns")),
  confidence = levels_[pmin(match(confidence, levels_) + (indirectness == "some concerns"), 4)])
write_csv(cin %>% select(comparison, indirectness_score, indirectness), "tables/bayes_indirectness_main.csv")
write_csv(cin %>% select(-indirectness_score), "../08_reviews/cinema_bayes.csv")
expl <- function(r) {
  f <- c(`within-study bias` = r$within_study_bias, imprecision = r$imprecision, heterogeneity = r$heterogeneity,
         incoherence = r$incoherence, indirectness = r$indirectness)
  f <- f[f != "no concerns"]
  paste0(paste(sprintf("%s: %s", names(f), f), collapse = "; "), if (length(f)) ". " else "",
         if (r$indirectness == "no concerns") "Indirectness: no concerns (contributing trials match the protocol population, regimens and outcome). " else
           "Indirectness: response adapted trials (PHERGain, Neo-peaks) contribute half or more of this estimate. ",
         if (!isTRUE(as.logical(r$direct))) "Estimate rests on indirect evidence only; transitivity: no effect modification by comparator-arm risk in the exchangeability check (weighted slope -0.14, P = 0.95). " else "",
         "Reporting bias not rated.")
}
gs <- cin %>% rowwise() %>% mutate(
  outcome = "pCR (ypT0/is ypN0)", estimate_or_95ci = sprintf("%.2f (%.2f-%.2f)", OR, CrI_lo, CrI_hi),
  quality_rating = toupper(confidence), explanation = expl(pick(everything())), study_design = "RCT",
  framework = "CINeMA domains on Bayesian estimates (5/6 domains, rule-based)") %>% ungroup() %>%
  select(outcome, comparison, estimate_or_95ci, quality_rating, indirectness, explanation, study_design, framework)
write_csv(gs, "../08_reviews/grade_summary.csv")
print(cin %>% select(comparison, OR, indirectness_score, indirectness, confidence), n = 60, width = 200)
