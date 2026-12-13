# =============================================================================
# 10_robustness.R — How robust is a pairwise meta-analysis result?
# =============================================================================
# One standalone script that answers the three questions reviewers now ask of
# a pooled estimate (see references/robustness-analyses.md):
#   1. Random error / premature conclusions:
#      trial sequential analysis (TSA) with the tsaskill package
#      (github.com/htlin222/trial-sequential-analysis-skill; RTSA fallback note)
#   2. Probability of a meaningful effect:
#      Bayesian random-effects meta-analysis (bayesmeta) with weakly
#      informative half-normal heterogeneity priors; posterior P(benefit),
#      P(effect beyond the minimal important difference), P(harm)
#   Estimator check: DerSimonian-Laird tau^2 with Wald CI and with Hartung-Knapp
#      (the classic RevMan model), for reviewers and journals that ask for it
#   3. Small-study effects / publication bias:
#      PET-PEESE, 3-parameter selection model (metafor::selmodel),
#      limit meta-analysis (metasens::limitmeta), trim-and-fill for comparison
# Every analysis is a SENSITIVITY analysis: the primary estimate stays the
# REML + Hartung-Knapp model, which is re-fitted here for the side-by-side.
#
# Input CSV, one row per trial, either
#   binary : study, eI, nI, eC, nC   [+ year, rob (low/some/high)]
#   generic: study, yi, sei          (yi on the analysis scale: log RR/OR/HR, MD, SMD)
# Usage (from 06_analysis/):
#   Rscript 10_robustness.R [infile] [tag]
#   defaults: ../05_extraction/pairwise_input.csv main
# Configuration (environment variables):
#   MA_MEASURE          RR | OR | HR | MD | SMD   (default RR; HR/MD/SMD need the generic format)
#   MA_LOWER_IS_BETTER  "true" if values below the null favour the intervention (default true)
#   MA_MID              minimal important effect on the measure's scale, e.g. 0.90 for RR,
#                       -2 for MD (default: 0.90 for ratios, none for differences)
#   TSA_RRR             anticipated relative risk reduction for TSA (default 0.20; binary only)
#   TSA_PC              control event proportion for TSA (default "observed")
#   MA_SEED             RNG seed (default 20260101)
# Outputs: tables/robustness_<tag>.csv, figures/robustness_<tag>.png,
#          figures/tsa_<tag>.png (binary), robustness_<tag>.md,
#          manuscript_snippets/robustness_<tag>_{methods,results}.md
# =============================================================================
suppressPackageStartupMessages({ library(metafor); library(ggplot2) })
env <- function(k, d) { v <- Sys.getenv(k); if (nzchar(v)) v else d }
set.seed(as.integer(env("MA_SEED", "20260101")))
args   <- commandArgs(trailingOnly = TRUE)
infile <- if (length(args) >= 1) args[1] else "../05_extraction/pairwise_input.csv"
tag    <- if (length(args) >= 2) args[2] else "main"
SM     <- toupper(env("MA_MEASURE", "RR"))
LIB    <- tolower(env("MA_LOWER_IS_BETTER", "true")) == "true"
RATIO  <- SM %in% c("RR", "OR", "HR")
MID    <- as.numeric(env("MA_MID", if (RATIO) "0.90" else NA))
for (dd in c("tables", "figures", "manuscript_snippets")) dir.create(dd, showWarnings = FALSE)

d <- read.csv(infile, check.names = FALSE)
binary <- all(c("eI", "nI", "eC", "nC") %in% names(d))
if (binary) {
  es <- escalc(measure = SM, ai = eI, n1i = nI, ci = eC, n2i = nC, data = d, slab = study)
} else {
  stopifnot(all(c("study", "yi", "sei") %in% names(d)))
  es <- escalc(measure = "GEN", yi = yi, sei = sei, data = d, slab = study)
}
es <- es[is.finite(es$yi) & is.finite(es$vi), ]
k <- nrow(es)
tr  <- function(x) if (RATIO) exp(x) else x
fmt <- function(x) formatC(tr(x), format = "f", digits = 2)
null <- 0
mid_t <- if (is.na(MID)) NA else if (RATIO) log(MID) else MID
good <- function(x) if (LIB) x < null else x > null   # direction of benefit on the analysis scale
rows <- list()
add <- function(analysis, est, lo, hi, note = "") rows[[length(rows) + 1]] <<-
  data.frame(analysis = analysis, est = tr(est), lo = tr(lo), hi = tr(hi), note = note)

# --- primary: REML + Hartung-Knapp, with prediction interval ------------------
m <- rma(yi, vi, data = es, method = "REML", test = if (k >= 2) "knha" else "z")
pr <- predict(m)
qp <- tryCatch(confint(m)$random["tau", 2:3], error = function(e) c(NA, NA))   # Q-profile CI (Cochrane Handbook v6.5)
add("Primary: REML + Hartung-Knapp", m$b[1], m$ci.lb, m$ci.ub,
    sprintf("I2 %.0f%%, tau %.2f (Q-profile 95%% CI %.2f to %.2f); 95%% PI %s to %s",
            m$I2, sqrt(m$tau2), qp[1], qp[2], fmt(pr$pi.lb), fmt(pr$pi.ub)))

# --- estimator check: DerSimonian-Laird (with and without Hartung-Knapp) -------
dl_note <- NULL
if (k >= 2) {
  for (hk in c(FALSE, TRUE)) {
    mdl <- rma(yi, vi, data = es, method = "DL", test = if (hk) "knha" else "z")
    add(if (hk) "DerSimonian-Laird + Hartung-Knapp" else "DerSimonian-Laird (Wald CI)",
        mdl$b[1], mdl$ci.lb, mdl$ci.ub, sprintf("tau %.2f; I2 %.0f%%", sqrt(mdl$tau2), mdl$I2))
  }
  dl_note <- "We repeated the primary analysis with the DerSimonian-Laird estimator of between-trial variance, with Wald-type and with Hartung-Knapp confidence intervals. "
}

# --- Bayesian random effects --------------------------------------------------
bayes <- NULL
if (requireNamespace("bayesmeta", quietly = TRUE)) {
  for (sc in c(0.5, 1.0)) {
    b <- bayesmeta::bayesmeta(y = es$yi, sigma = sqrt(es$vi), labels = es$slab,
                              tau.prior = function(t) bayesmeta::dhalfnormal(t, scale = sc),
                              mu.prior.mean = 0, mu.prior.sd = 4)
    q <- b$qposterior(theta.p = c(0.025, 0.975)); med <- b$qposterior(theta.p = 0.5)
    p_benefit <- if (LIB) b$pposterior(mu = 0) else 1 - b$pposterior(mu = 0)
    p_mid <- if (is.na(mid_t)) NA else if (LIB) b$pposterior(mu = mid_t) else 1 - b$pposterior(mu = mid_t)
    p_harm_mid <- if (is.na(mid_t)) NA else if (LIB) 1 - b$pposterior(mu = -mid_t) else b$pposterior(mu = -mid_t)
    add(sprintf("Bayesian RE, tau ~ half-normal(%.1f)", sc), med, q[1], q[2],
        sprintf("P(benefit) %.1f%%%s", 100 * p_benefit,
                if (is.na(p_mid)) "" else sprintf("; P(beyond MID %s) %.1f%%; P(harm beyond MID) %.1f%%", MID, 100 * p_mid, 100 * p_harm_mid)))
    if (sc == 0.5) bayes <- list(p_benefit = p_benefit, p_mid = p_mid, med = med, lo = q[1], hi = q[2])
  }
}

# --- small-study effects / publication bias ----------------------------------
few <- k < 10
caveat <- if (few) sprintf(" (k = %d < 10: low power, interpret with caution)", k) else ""
es$sei <- sqrt(es$vi)
pet <- rma(yi, vi, mods = ~ sei, data = es, method = "FE")
use_peese <- pet$pval[1] < 0.10 && good(pet$b[1])   # PET intercept shows an effect -> PEESE
pp <- if (use_peese) rma(yi, vi, mods = ~ vi, data = es, method = "FE") else pet
add(if (use_peese) "PET-PEESE (PEESE selected)" else "PET-PEESE (PET selected)",
    pp$b[1], pp$ci.lb[1], pp$ci.ub[1], paste0("conditional estimator (Stanley & Doucouliagos 2014)", caveat))
sel <- tryCatch(selmodel(rma(yi, vi, data = es, method = "ML"), type = "stepfun",
                         steps = c(0.025), alternative = if (LIB) "less" else "greater"),
                error = function(e) NULL)
if (!is.null(sel)) add("3-parameter selection model (p < 0.025 one-sided)", sel$b[1], sel$ci.lb, sel$ci.ub,
                       sprintf("LRT for selection P = %s%s", format.pval(sel$LRTp, digits = 2), caveat))
if (requireNamespace("metasens", quietly = TRUE) && requireNamespace("meta", quietly = TRUE) && k >= 3) {
  mg <- meta::metagen(es$yi, sqrt(es$vi), studlab = es$slab, common = FALSE, random = TRUE)
  lm_ <- tryCatch(metasens::limitmeta(mg), error = function(e) NULL)
  if (!is.null(lm_)) add("Limit meta-analysis (Rucker)", lm_$TE.adjust, lm_$lower.adjust, lm_$upper.adjust,
                         paste0("effect expected in a study of infinite precision", caveat))
}
tf <- tryCatch(trimfill(rma(yi, vi, data = es, method = "REML")), error = function(e) NULL)
if (!is.null(tf)) add("Trim-and-fill (for comparison only)", tf$b[1], tf$ci.lb, tf$ci.ub,
                      sprintf("%d studies imputed; not recommended as a correction", tf$k0))

# --- trial sequential analysis --------------------------------------------------
tsa <- NULL
if (binary && SM %in% c("RR", "OR") && requireNamespace("tsaskill", quietly = TRUE)) {
  pc <- env("TSA_PC", "observed"); if (pc != "observed") pc <- as.numeric(pc)
  tri <- data.frame(study = d$study, year = if ("year" %in% names(d)) d$year else seq_len(nrow(d)),
                    eI = d$eI, nI = d$nI, eC = d$eC, nC = d$nC)
  if ("rob" %in% names(d)) tri$rob <- d$rob
  tsa <- tryCatch({
    tr_ <- tsaskill::read_trials(tri, "binary")
    st <- list(outcome = "binary", measure = SM, lower_is_better = LIB,
               anticipated = list(rrr = as.numeric(env("TSA_RRR", "0.20")), pc = pc))
    f <- tsaskill::run_tsa(tr_, st)
    tsaskill::save_figure(tsaskill::plot_tsa(f), file.path("figures", paste0("tsa_", tag)), formats = "png")
    sens <- tsaskill::tsa_sensitivity(tr_, st)
    write.csv(sens, file.path("tables", paste0("tsa_sensitivity_", tag, ".csv")), row.names = FALSE)
    list(fit = f, sens = sens)
  }, error = function(e) { message("TSA skipped: ", conditionMessage(e)); NULL })
  if (!is.null(tsa)) {
    f <- tsa$fit
    rows[[length(rows) + 1]] <- data.frame(analysis = "TSA-adjusted CI", est = f$estimate$est,
      lo = f$estimate$tsa_lo, hi = f$estimate$tsa_hi,
      note = sprintf("RIS %s; %.0f%% accrued; %s", format(round(f$ris), big.mark = ","), 100 * f$t_final, f$conclusion$status))
  }
} else if (binary) {
  message("tsaskill not installed: TSA skipped. Install: R CMD INSTALL <clone of htlin222/trial-sequential-analysis-skill>")
}

res <- do.call(rbind, rows)
write.csv(res, file.path("tables", paste0("robustness_", tag, ".csv")), row.names = FALSE)

# --- figure: every estimate side by side ---------------------------------------
res$analysis <- factor(res$analysis, levels = rev(res$analysis))
g <- ggplot(res, aes(est, analysis)) +
  geom_vline(xintercept = if (RATIO) 1 else 0, colour = "grey50") +
  { if (!is.na(MID)) geom_vline(xintercept = MID, linetype = 2, colour = "grey60") } +
  geom_errorbar(aes(xmin = lo, xmax = hi), width = 0.2, orientation = "y", na.rm = TRUE) +
  geom_point(size = 2) +
  { if (RATIO) scale_x_log10() } +
  labs(x = sprintf("%s (95%% CI or CrI)%s", SM, if (!is.na(MID)) sprintf("; dashed line = MID %s", MID) else ""), y = NULL,
       title = "Robustness of the pooled estimate", subtitle = sprintf("%d trials", k)) +
  theme_minimal(base_size = 9) + theme(plot.title.position = "plot")
ggsave(file.path("figures", paste0("robustness_", tag, ".png")), g, width = 7.2, height = 1.4 + 0.38 * nrow(res), dpi = 300, bg = "white")

# --- report + manuscript snippets -----------------------------------------------
tab <- c("| Analysis | Estimate (95% interval) | Note |", "|---|---|---|",
         sprintf("| %s | %.2f (%.2f to %.2f) | %s |", res$analysis, res$est, res$lo, res$hi, res$note))
writeLines(c(sprintf("# Robustness analyses (%s)", tag), "", tab), paste0("robustness_", tag, ".md"))

parts <- c(
  if (!is.null(bayes)) sprintf("we fitted Bayesian random-effects models with a vague normal prior on the pooled effect and half-normal priors on the between-trial standard deviation (scale 0.5 and 1.0), and report posterior probabilities of any benefit%s. ",
                               if (!is.na(MID)) sprintf(" and of an effect beyond the minimal important difference (%s %s)", SM, MID) else ""),
  if (!is.null(tsa)) sprintf("as a supplementary analysis (Cochrane Handbook chapter 22 advises against sequential methods for the main conclusions), we performed trial sequential analysis with Lan-DeMets O'Brien-Fleming monitoring and non-binding futility boundaries (two-sided alpha 5%%, power 80%%), an anticipated relative risk reduction of %.0f%%, the observed control event proportion and a diversity-adjusted required information size; results were checked across a range of anticipated effects and heterogeneity corrections. ",
                             100 * as.numeric(env("TSA_RRR", "0.20"))),
  paste0("we judged the risk of bias due to missing evidence with ROB-ME and examined small-study effects with contour-enhanced funnel plots and adjusted the estimate with PET-PEESE, a three-parameter selection model and limit meta-analysis, with trim-and-fill shown for comparison only",
         if (few) "; with fewer than ten trials these methods have low power and were interpreted cautiously" else "", "."))
# number only the analyses that actually ran, so a skipped package never leaves "Third" without "First"
ucfirst <- function(x) paste0(toupper(substr(x, 1, 1)), substring(x, 2))
counts <- c("one way", "two ways", "three ways")
ords <- c("First", "Second", "Third")
methods <- paste0(dl_note,
  if (length(parts) == 1) paste0("As a sensitivity analysis, ", parts)
  else paste0(sprintf("As sensitivity analyses we assessed the robustness of the pooled estimate in %s. ", counts[length(parts)]),
              paste0(ords[seq_along(parts)], ", ", parts, collapse = "")))
methods <- trimws(methods)
r1 <- res[1, ]
results <- paste0(
  sprintf("The primary estimate was %s %.2f (95%% CI %.2f to %.2f). ", SM, r1$est, r1$lo, r1$hi),
  if (!is.null(bayes)) sprintf("Bayesian analysis gave a posterior median of %.2f (95%% CrI %.2f to %.2f), with a %.0f%% probability of any benefit%s. ",
                               tr(bayes$med), tr(bayes$lo), tr(bayes$hi), 100 * bayes$p_benefit,
                               if (!is.na(bayes$p_mid)) sprintf(" and %.0f%% probability of an effect beyond the minimal important difference", 100 * bayes$p_mid) else "") else "",
  if (!is.null(tsa)) sprintf("In trial sequential analysis the accrued information was %.0f%% of the required information size (%s participants); %s ",
                             100 * tsa$fit$t_final, format(round(tsa$fit$ris), big.mark = ","),
                             sub("^(.)", "\\L\\1", tsa$fit$conclusion$text, perl = TRUE)) else "",
  "Bias-adjusted estimates are shown in the robustness table and figure.")
writeLines(methods, file.path("manuscript_snippets", paste0("robustness_", tag, "_methods.md")))
writeLines(results, file.path("manuscript_snippets", paste0("robustness_", tag, "_results.md")))
cat(paste(tab, collapse = "\n"), "\n")
