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
#   3. Small-study effects / publication bias:
#      PET-PEESE, 3-parameter selection model (metafor::selmodel),
#      limit meta-analysis (metasens::limitmeta), trim-and-fill for comparison
# Every analysis is a SENSITIVITY analysis: the primary estimate stays the
# REML + Hartung-Knapp model, which is re-fitted here for the side-by-side.
#
# Input CSV, one row per trial, either
#   binary : study, eI, nI, eC, nC   [+ year (needed for the TSA), rob (low/some/high)]
#   generic: study, yi, sei          (yi on the analysis scale: log RR/OR/HR, MD, SMD)
# Usage (from 06_analysis/):
#   Rscript 10_robustness.R [infile] [tag]
#   defaults: ../05_extraction/pairwise_input.csv main
# Configuration (environment variables):
#   MA_MEASURE          RR | OR | HR | MD | SMD   (default RR; HR/MD/SMD need the generic format)
#   MA_LOWER_IS_BETTER  "true" if values below the null favour the intervention (default true)
#   MA_MID              minimal important effect on the measure's scale, e.g. 0.90 for RR
#                       (its direction follows MA_LOWER_IS_BETTER: 0.90 and 1.11 are the same MID),
#                       -2 for MD (default: 0.90 for ratios, none for differences)
#   TSA_RRR             anticipated relative risk reduction for TSA (default 0.20; binary only)
#   TSA_PC              control event proportion for TSA (default "observed")
#   MA_TAU_SCALE        scale of the half-normal prior for the between-trial SD (default 0.5 for
#                       ratios and SMD; REQUIRED for MD, in the outcome's unit); the second
#                       Bayesian model uses twice this scale
#   MA_HK_ADHOC         ci (default: primary interval never narrower than the conventional one) | se | none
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
  # drop00: a study with no events in either arm has no ratio. With 0.5 added to every
  # cell, 0/50 vs 0/400 would enter as RR 7.9 [sweeting2004; cheng2016]. It is named below.
  es <- escalc(measure = SM, ai = eI, n1i = nI, ci = eC, n2i = nC, data = d, slab = study, drop00 = TRUE)
} else {
  stopifnot(all(c("study", "yi", "sei") %in% names(d)))
  es <- escalc(measure = "GEN", yi = yi, sei = sei, data = d, slab = study)
}
dropped <- as.character(es$study[!(is.finite(es$yi) & is.finite(es$vi))])
if (length(dropped)) message("No estimable effect, left out of every analysis below: ", paste(dropped, collapse = ", "))
es <- es[is.finite(es$yi) & is.finite(es$vi), ]
k <- nrow(es)
tr  <- function(x) if (RATIO) exp(x) else x
fmt <- function(x) formatC(tr(x), format = "f", digits = 2)
null <- 0
# MID as a distance from the null on the analysis scale, then signed by the direction of
# benefit. So 0.90 and 1.11 mean the same ratio MID, and a mean-difference MID of 5 is
# read as -5 when lower is better. Before this, a higher-is-better ratio outcome with the
# default MID 0.90 reported P(RR > 0.90) as "P(beyond MID)".
mid_abs  <- if (is.na(MID)) NA else abs(if (RATIO) log(MID) else MID)
if (!is.na(mid_abs) && mid_abs == 0) stop("MA_MID equals the null value: give the smallest effect that matters.")
mid_t    <- if (LIB) -mid_abs else mid_abs      # benefit threshold
harm_t   <- -mid_t                              # harm threshold, same size, other side
MID_SHOW <- if (is.na(MID)) NA else if (RATIO) round(exp(mid_t), 2) else mid_t
good <- function(x) if (LIB) x < null else x > null   # direction of benefit on the analysis scale
rows <- list()
add <- function(analysis, est, lo, hi, note = "") rows[[length(rows) + 1]] <<-
  data.frame(analysis = analysis, est = tr(est), lo = tr(lo), hi = tr(hi), status = "fitted", note = note)
# An analysis of the set that did not run is a row with its reason, never a missing row.
# Before, a failed selection model (its optimiser often does not converge with few trials)
# or a missing package left no trace, and the Methods paragraph below still said the
# analysis had been done.
skip <- function(analysis, reason) {
  reason <- gsub("\\s+", " ", reason)
  message("NOT RUN: ", analysis, ": ", reason)
  rows[[length(rows) + 1]] <<- data.frame(analysis = analysis, est = NA_real_, lo = NA_real_, hi = NA_real_,
                                          status = "not run", note = reason)
}
ran <- function(pattern) any(vapply(rows, function(r) r$status == "fitted" && grepl(pattern, r$analysis), logical(1)))

# --- primary: REML + Hartung-Knapp, with prediction interval ------------------
m <- rma(yi, vi, data = es, method = "REML", test = if (k >= 2) "knha" else "z")
m_conv <- rma(yi, vi, data = es, method = "REML", test = "z")
# The reported interval is never narrower than the conventional (Wald) one: the same rule as
# 03_models.R (adhoc.hakn.ci = "ci" in meta), where the sources are set out [wiksten2016;
# jackson2017; vanaert2019; rover2015]. When trials agree more closely than their standard
# errors predict, the Hartung-Knapp variance collapses (five trials: -0.51 to -0.49 against
# -0.73 to -0.28). metafor has no option for the wider of the two intervals (test = "adhoc"
# is the stricter constraint of [rover2015]), so the rule is applied here. MA_HK_ADHOC=se
# selects that stricter constraint, MA_HK_ADHOC=none the unmodified method. The conventional
# interval is always a row of its own, the sensitivity analysis [jackson2017] recommends.
HK_ADHOC <- tolower(env("MA_HK_ADHOC", "ci"))
if (!HK_ADHOC %in% c("ci", "se", "none")) stop("MA_HK_ADHOC must be ci, se or none (found '", HK_ADHOC, "').")
hk_narrower <- k >= 2 && (m$ci.ub - m$ci.lb) < (m_conv$ci.ub - m_conv$ci.lb)
prim <- c(m$ci.lb, m$ci.ub); prim_note <- ""
if (k >= 2 && HK_ADHOC == "se" && m$se < m_conv$se) {
  prim <- m$b[1] + c(-1, 1) * qt(0.975, k - 1) * m_conv$se
  prim_note <- sprintf("; Hartung-Knapp variance below the conventional one: interval from the conventional variance with t(k-1) (unmodified %s to %s)", fmt(m$ci.lb), fmt(m$ci.ub))
} else if (hk_narrower && HK_ADHOC == "ci") {
  prim <- c(m_conv$ci.lb, m_conv$ci.ub)
  prim_note <- sprintf("; Hartung-Knapp interval (%s to %s) was narrower than the conventional one, which is reported", fmt(m$ci.lb), fmt(m$ci.ub))
} else if (hk_narrower) {
  prim_note <- "; WARNING: narrower than the conventional interval (MA_HK_ADHOC=none)"
}
if (hk_narrower) message("Hartung-Knapp interval narrower than the conventional one: ", fmt(m$ci.lb), " to ", fmt(m$ci.ub),
                         " against ", fmt(m_conv$ci.lb), " to ", fmt(m_conv$ci.ub), ". Reported for the primary model: ",
                         fmt(prim[1]), " to ", fmt(prim[2]), " (MA_HK_ADHOC=", HK_ADHOC, ").")
# Prediction interval: estimate +/- t(k - 2) * sqrt(tau^2 + Var(estimate)) [higgins2009], with
# Var(estimate) the larger of the conventional and the Hartung-Knapp variance (the "HK2"
# interval of [partlett2017]); the same rule as ma-publication-quality/assets/r/10_hakn_prediction.R.
# metafor's predict() uses k - 1 degrees of freedom and the Hartung-Knapp variance alone, which
# shrinks below the conventional one when the studies agree closely, and meta's default uses the
# conventional variance alone: the two scripts gave two intervals for one model, each of which
# could come out narrower than it should. Fewer than 3 studies: no interval.
pr <- if (k >= 3) {
  se_conv <- m_conv$se
  half <- qt(0.975, k - 2) * sqrt(m$tau2 + max(se_conv, m$se)^2)
  list(pi.lb = m$b[1] - half, pi.ub = m$b[1] + half)
} else list(pi.lb = NA_real_, pi.ub = NA_real_)
qp <- tryCatch(confint(m)$random["tau", 2:3], error = function(e) c(NA, NA))   # Q-profile CI (Cochrane Handbook v6.5)
add("Primary: REML + Hartung-Knapp", m$b[1], prim[1], prim[2],
    sprintf("I2 %.0f%%, tau %.2f (Q-profile 95%% CI %.2f to %.2f); 95%% PI %s%s",
            m$I2, sqrt(m$tau2), qp[1], qp[2],
            if (k >= 3) paste(fmt(pr$pi.lb), "to", fmt(pr$pi.ub)) else "not estimable (fewer than 3 studies)", prim_note))
add("Sensitivity: REML, conventional (Wald) interval", m_conv$b[1], m_conv$ci.lb, m_conv$ci.ub,
    "the interval without the Hartung-Knapp adjustment, for comparison (Jackson 2017)")

# --- Bayesian random effects --------------------------------------------------
# Priors. Half-normal(0.5) and half-normal(1.0) for tau are the weakly informative priors of
# [rover2021] for log ratios, and are used for SMD as well, which has no unit (the paper
# discusses bounding P(tau <= 1) there). For a mean difference the paper says that no
# universal scale can be given, because the scale follows the unit of the outcome: the same
# data in minutes and in hours need different priors. This script used 0.5 and 1.0 and a
# N(0, 4^2) prior on the pooled effect for every measure. Six trials with mean differences of
# -8 to -30 (SE 4 to 6) then gave a posterior median of -14.1 (95% CrI -17.4 to -10.7) under
# the label "vague", against REML -17.9 (-26.9 to -8.9): tau was held near 0 where REML
# estimates 7, and the pooled effect was pulled towards 0.
# So for a mean difference: MA_TAU_SCALE (in the outcome's unit) is required, and the pooled
# effect gets bayesmeta's improper uniform prior. Without MA_TAU_SCALE the Bayesian analysis
# is a "not run" row. The second model doubles the scale, as 1.0 doubles 0.5. Read of
# [rover2021]: sections 4.1 and 4.2 of the arXiv version (2007.08352); the doubling and the
# flat prior for the effect are pipeline settings.
bayes <- NULL
TAU_SCALE <- suppressWarnings(as.numeric(env("MA_TAU_SCALE", if (SM == "MD") NA else "0.5")))
if (nzchar(Sys.getenv("MA_TAU_SCALE")) && (is.na(TAU_SCALE) || TAU_SCALE <= 0)) stop("MA_TAU_SCALE must be a positive number.")
sc_lab <- function(x) if (abs(10 * x - round(10 * x)) < 1e-9) sprintf("%.1f", x) else format(x)
MU_PRIOR <- if (SM == "MD") "an improper uniform prior" else "a vague normal prior (mean 0, SD 4)"
if (!requireNamespace("bayesmeta", quietly = TRUE)) {
  skip("Bayesian RE", "R package bayesmeta is not installed")
} else if (is.na(TAU_SCALE)) {
  skip("Bayesian RE", paste("for a mean difference the prior for tau depends on the unit of the outcome: set MA_TAU_SCALE,",
                            "the scale of the half-normal prior for the between-trial SD in that unit (for example half the within-group SD)"))
} else {
  for (sc in c(TAU_SCALE, 2 * TAU_SCALE)) {
    b <- if (SM == "MD") {
      bayesmeta::bayesmeta(y = es$yi, sigma = sqrt(es$vi), labels = as.character(es$study),
                           tau.prior = function(t) bayesmeta::dhalfnormal(t, scale = sc))
    } else {
      bayesmeta::bayesmeta(y = es$yi, sigma = sqrt(es$vi), labels = as.character(es$study),
                           tau.prior = function(t) bayesmeta::dhalfnormal(t, scale = sc),
                           mu.prior.mean = 0, mu.prior.sd = 4)
    }
    q <- b$qposterior(theta.p = c(0.025, 0.975)); med <- b$qposterior(theta.p = 0.5)
    p_benefit <- if (LIB) b$pposterior(mu = 0) else 1 - b$pposterior(mu = 0)
    p_mid <- if (is.na(mid_t)) NA else if (LIB) b$pposterior(mu = mid_t) else 1 - b$pposterior(mu = mid_t)
    p_harm_mid <- if (is.na(mid_t)) NA else if (LIB) 1 - b$pposterior(mu = harm_t) else b$pposterior(mu = harm_t)
    add(sprintf("Bayesian RE, tau ~ half-normal(%s)", sc_lab(sc)), med, q[1], q[2],
        sprintf("P(benefit) %.1f%%%s", 100 * p_benefit,
                if (is.na(p_mid)) "" else sprintf("; P(benefit beyond MID %s) %.1f%%; P(harm beyond MID) %.1f%%", MID_SHOW, 100 * p_mid, 100 * p_harm_mid)))
    if (sc == TAU_SCALE) bayes <- list(p_benefit = p_benefit, p_mid = p_mid, med = med, lo = q[1], hi = q[2])
  }
}

# --- small-study effects / publication bias ----------------------------------
few <- k < 10
caveat <- if (few) sprintf(" (k = %d < 10: low power, interpret with caution)", k) else ""
es$sei <- sqrt(es$vi)
# PET-PEESE is weighted least squares with weights 1/vi; its standard errors come from the
# residual variance of that regression (a multiplicative dispersion), with t on k - 2 df
# [stanley2014]. rma(method = "FE") has the same coefficients but fixes the dispersion at 1,
# so its interval is too narrow whenever there is heterogeneity, and the PET test that
# picks between PET and PEESE rejects too often.
# The dispersion is not allowed below 1. It is the same quantity as the Hartung-Knapp scaling
# factor [vanaert2019], and collapses in the same way when the trials agree more closely than
# their standard errors predict: six SMDs of -0.49 to -0.51 (SE 0.15 to 0.5) gave PET-PEESE
# -0.50 (-0.51 to -0.49) beside a primary interval of -0.68 to -0.32, and the PET test then
# chose PEESE on that false precision. Applying the guard of the primary model here is a
# pipeline setting; MA_HK_ADHOC=none switches it off, as for the primary interval.
pp_note <- ""
if (k >= 3) {
  wls <- function(f) {
    fit <- lm(f, data = es, weights = 1 / vi)
    sm_ <- summary(fit); co <- sm_$coefficients
    scale <- if (HK_ADHOC != "none" && is.finite(sm_$sigma) && sm_$sigma < 1) 1 / max(sm_$sigma, .Machine$double.eps) else 1
    se <- co[1, 2] * scale; half <- qt(0.975, fit$df.residual) * se
    list(b = co[1, 1], lo = co[1, 1] - half, hi = co[1, 1] + half,
         p = 2 * pt(-abs(co[1, 1] / se), fit$df.residual), floored = scale > 1)
  }
  pet <- wls(yi ~ sei)
  use_peese <- is.finite(pet$p) && pet$p < 0.10 && good(pet$b)   # PET intercept shows an effect -> PEESE
  pp <- if (use_peese) wls(yi ~ vi) else pet
  add(if (use_peese) "PET-PEESE (PEESE selected)" else "PET-PEESE (PET selected)",
      pp$b, pp$lo, pp$hi, paste0("conditional estimator, WLS with t interval (Stanley & Doucouliagos 2014)",
                                 if (pp$floored || pet$floored) "; residual dispersion below 1 was set to 1" else "", caveat))
} else {
  skip("PET-PEESE", sprintf("needs at least 3 studies (k = %d)", k))
}
sel <- tryCatch(selmodel(rma(yi, vi, data = es, method = "ML"), type = "stepfun",
                         steps = c(0.025), alternative = if (LIB) "less" else "greater"),
                error = function(e) conditionMessage(e))
if (is.character(sel)) {
  skip("3-parameter selection model (p < 0.025 one-sided)", sel)
} else if (!all(is.finite(c(sel$b[1], sel$ci.lb, sel$ci.ub)))) {
  skip("3-parameter selection model (p < 0.025 one-sided)", "the model returned no finite estimate and interval")
} else {
  add("3-parameter selection model (p < 0.025 one-sided)", sel$b[1], sel$ci.lb, sel$ci.ub,
      sprintf("LRT for selection P = %s%s", format.pval(sel$LRTp, digits = 2), caveat))
}
if (k < 3) {
  skip("Limit meta-analysis (Rucker)", sprintf("needs at least 3 studies (k = %d)", k))
} else if (!requireNamespace("metasens", quietly = TRUE) || !requireNamespace("meta", quietly = TRUE)) {
  skip("Limit meta-analysis (Rucker)", "R packages metasens and meta are needed")
} else {
  mg <- meta::metagen(es$yi, sqrt(es$vi), studlab = as.character(es$study), common = FALSE, random = TRUE)
  lm_ <- tryCatch(metasens::limitmeta(mg), error = function(e) conditionMessage(e))
  if (is.character(lm_)) skip("Limit meta-analysis (Rucker)", lm_) else
    add("Limit meta-analysis (Rucker)", lm_$TE.adjust, lm_$lower.adjust, lm_$upper.adjust,
        paste0("effect expected in a study of infinite precision", caveat))
}
tf <- tryCatch(trimfill(rma(yi, vi, data = es, method = "REML")), error = function(e) conditionMessage(e))
if (is.character(tf)) skip("Trim-and-fill (for comparison only)", tf) else
  add("Trim-and-fill (for comparison only)", tf$b[1], tf$ci.lb, tf$ci.ub,
      sprintf("%d studies imputed; not recommended as a correction", tf$k0))

# --- trial sequential analysis --------------------------------------------------
tsa <- NULL
if (!(binary && SM %in% c("RR", "OR"))) {
  skip("TSA-adjusted CI", "trial sequential analysis here needs arm-level counts (eI, nI, eC, nC) and MA_MEASURE RR or OR")
} else if (!"year" %in% names(d)) {
  # The cumulative analysis follows the order of publication, and "crossed the boundary at
  # look N" depends on it. Without the column the script used to pass the row number as the
  # year, which tsaskill refuses as "Implausible year in rows: 1, 2, ...": a reason that
  # sends the reader to look for a wrong year in a file that has none.
  skip("TSA-adjusted CI", "the input has no `year` column: trial sequential analysis is cumulative in order of publication")
} else if (!requireNamespace("tsaskill", quietly = TRUE)) {
  skip("TSA-adjusted CI", "R package tsaskill is not installed")
  message("Install: R CMD INSTALL <clone of htlin222/trial-sequential-analysis-skill>")
} else {
  pc <- env("TSA_PC", "observed"); if (pc != "observed") pc <- as.numeric(pc)
  tri <- data.frame(study = d$study, year = d$year, eI = d$eI, nI = d$nI, eC = d$eC, nC = d$nC)
  if ("rob" %in% names(d)) tri$rob <- d$rob
  # The trials of the TSA are the trials of every other analysis here. tsaskill keeps a trial
  # with no events in either arm "for information, not pooled": its participants were added
  # to the accrued information and to the denominator of the control event proportion while
  # the Z-curve did not move (six trials + one such trial of 400: 78% accrued, RIS 6,625;
  # the six pooled trials alone: 79%, RIS 6,062), and it was a look of its own, so the
  # crossing was reported at "look 6 of 7". Left out here as above [sweeting2004; cheng2016].
  tri <- tri[!as.character(tri$study) %in% dropped, ]
  tsa <- tryCatch({
    tr_ <- tsaskill::read_trials(tri, "binary")
    # tau_method: tsaskill pools with DerSimonian-Laird by default; the estimate in this row
    # is then not the estimate of the primary (REML) model it stands beside.
    st <- list(outcome = "binary", measure = SM, lower_is_better = LIB, tau_method = "REML",
               anticipated = list(rrr = as.numeric(env("TSA_RRR", "0.20")), pc = pc))
    f <- tsaskill::run_tsa(tr_, st)
    tsaskill::save_figure(tsaskill::plot_tsa(f), file.path("figures", paste0("tsa_", tag)), formats = "png")
    sens <- tsaskill::tsa_sensitivity(tr_, st)
    write.csv(sens, file.path("tables", paste0("tsa_sensitivity_", tag, ".csv")), row.names = FALSE)
    list(fit = f, sens = sens)
  }, error = function(e) conditionMessage(e))
  if (is.character(tsa)) {
    skip("TSA-adjusted CI", tsa); tsa <- NULL
  } else {
    f <- tsa$fit
    # What tsaskill had to say about the data (a trial it did not pool, for example) goes
    # into the row; it was dropped.
    tsa_warn <- as.character(unlist(f$warnings))
    if (length(tsa_warn)) message("TSA: ", paste(tsa_warn, collapse = "; "))
    rows[[length(rows) + 1]] <- data.frame(analysis = "TSA-adjusted CI", est = f$estimate$est,
      lo = f$estimate$tsa_lo, hi = f$estimate$tsa_hi, status = "fitted",
      note = paste0(sprintf("RIS %s; %.0f%% accrued; %s", format(round(f$ris), big.mark = ","), 100 * f$t_final, f$conclusion$status),
                    if (length(dropped)) paste0("; without ", paste(dropped, collapse = ", "), " (no estimable effect)") else "",
                    if (length(tsa_warn)) paste0("; tsaskill: ", paste(tsa_warn, collapse = "; ")) else ""))
  }
}

res <- do.call(rbind, rows)
write.csv(res, file.path("tables", paste0("robustness_", tag, ".csv")), row.names = FALSE)

# --- figure: every estimate side by side ---------------------------------------
fig <- res[res$status == "fitted", ]
fig$analysis <- factor(fig$analysis, levels = rev(fig$analysis))
g <- ggplot(fig, aes(est, analysis)) +
  geom_vline(xintercept = if (RATIO) 1 else 0, colour = "grey50") +
  { if (!is.na(MID)) geom_vline(xintercept = MID_SHOW, linetype = 2, colour = "grey60") } +
  geom_errorbar(aes(xmin = lo, xmax = hi), width = 0.2, orientation = "y", na.rm = TRUE) +
  geom_point(size = 2) +
  { if (RATIO) scale_x_log10() } +
  labs(x = sprintf("%s (95%% CI or CrI)%s", SM, if (!is.na(MID)) sprintf("; dashed line = MID %s", MID_SHOW) else ""), y = NULL,
       title = "Robustness of the pooled estimate", subtitle = sprintf("%d trials", k)) +
  theme_minimal(base_size = 9) + theme(plot.title.position = "plot")
ggsave(file.path("figures", paste0("robustness_", tag, ".png")), g, width = 7.2, height = 1.4 + 0.38 * nrow(fig), dpi = 300, bg = "white")

# --- report + manuscript snippets -----------------------------------------------
tab <- c("| Analysis | Estimate (95% interval) | Note |", "|---|---|---|",
         ifelse(res$status == "fitted",
                sprintf("| %s | %.2f (%.2f to %.2f) | %s |", res$analysis, res$est, res$lo, res$hi, res$note),
                sprintf("| %s | NOT RUN | %s |", res$analysis, res$note)))
# Not part of this script, and so not in its Methods paragraph: the paragraph used to say, for
# every run, "we judged the risk of bias due to missing evidence with ROB-ME and examined
# small-study effects with contour-enhanced funnel plots". No ROB-ME judgement is made or read
# here and no funnel plot is drawn (08_bias.R draws them), so the sentence went into
# manuscripts whether or not either had been done.
NOT_HERE <- c("", "Not done by this script (describe in the Methods only if done):",
              "- ROB-ME judgement of the risk of bias due to missing evidence (methods-best-practices.md);",
              "- funnel plots, contour-enhanced funnel plots and the asymmetry test (08_bias.R).")
writeLines(c(sprintf("# Robustness analyses (%s)", tag), "", tab, NOT_HERE), paste0("robustness_", tag, ".md"))

# The Methods paragraph lists the analyses that produced a result in this run, and says which
# of the set did not. It used to be fixed text: "in three ways. First ... Third ..." when the
# TSA had not run, and "adjusted the estimate with PET-PEESE, a three-parameter selection
# model and limit meta-analysis" when the selection model had failed.
adjusters <- c(if (ran("^PET-PEESE")) "PET-PEESE", if (ran("selection model")) "a three-parameter selection model",
               if (ran("^Limit meta-analysis")) "limit meta-analysis")
listing <- function(x) if (length(x) < 2) x else paste(paste(x[-length(x)], collapse = ", "), "and", x[length(x)])
parts <- c(
  if (!is.null(bayes)) sprintf("we fitted Bayesian random-effects models with %s on the pooled effect and half-normal priors on the between-trial standard deviation (scale %s and %s), and report posterior probabilities of any benefit%s",
                               MU_PRIOR, sc_lab(TAU_SCALE), sc_lab(2 * TAU_SCALE),
                               if (!is.na(MID)) sprintf(" and of an effect beyond the minimal important difference (%s %s)", SM, MID_SHOW) else ""),
  if (!is.null(tsa)) sprintf("as a supplementary analysis (Cochrane Handbook chapter 22 advises against sequential methods for the main conclusions), we performed trial sequential analysis with Lan-DeMets O'Brien-Fleming monitoring and non-binding futility boundaries (two-sided alpha 5%%, power 80%%), an anticipated relative risk reduction of %.0f%%, the observed control event proportion and a diversity-adjusted required information size; results were checked across a range of anticipated effects and heterogeneity corrections",
                         100 * as.numeric(env("TSA_RRR", "0.20"))),
  if (length(adjusters) || ran("^Trim-and-fill")) paste0(
         "we examined how far small-study effects could change the estimate",
         if (length(adjusters)) paste0(" by adjusting it with ", listing(adjusters)) else "",
         if (ran("^Trim-and-fill")) paste0(if (length(adjusters)) ", with trim-and-fill shown for comparison only" else " with trim-and-fill, for comparison only") else "",
         if (few) "; with fewer than ten trials these methods have low power and were interpreted cautiously" else ""))
ordinal <- c("First", "Second", "Third")
not_run <- res[res$status == "not run", ]
# The conventional interval is a sensitivity analysis that always runs [jackson2017]; with two
# trials and no Bayesian model the paragraph used to say that none could be run, beside its row.
methods <- paste0(
  if (k >= 2) "As a sensitivity analysis of the primary (Hartung-Knapp) interval we report the conventional (Wald) random-effects interval. " else "",
  if (!length(parts)) sprintf("None of the %splanned sensitivity analyses of the pooled estimate could be run.", if (k >= 2) "other " else "") else
  if (length(parts) == 1) paste0("As a further sensitivity analysis of the pooled estimate, ", parts, ".") else paste0(
    sprintf("As further sensitivity analyses we assessed the robustness of the pooled estimate in %s ways. ", c("two", "three")[length(parts) - 1]),
    paste0(ordinal[seq_along(parts)], ", ", parts, ".", collapse = " ")),
  if (nrow(not_run)) paste0(" Planned but not run: ", paste(sprintf("%s (%s)", not_run$analysis, sub("\\.$", "", not_run$note)), collapse = "; "), ".") else "")
r1 <- res[1, ]
# A probability is never printed as 100% or 0%: 99.7% rounded to "a 100% probability of any
# benefit" in the Results paragraph.
pct <- function(p) if (p > 0.995) "more than 99%" else if (p < 0.005) "less than 1%" else sprintf("%.0f%%", 100 * p)
results <- paste0(
  sprintf("The primary estimate was %s %.2f (95%% CI %.2f to %.2f). ", SM, r1$est, r1$lo, r1$hi),
  if (hk_narrower && HK_ADHOC == "ci") sprintf("The Hartung-Knapp interval (%s to %s) was narrower than the conventional random-effects interval, so the conventional interval is reported. ", fmt(m$ci.lb), fmt(m$ci.ub)) else "",
  if (!is.null(bayes)) sprintf("Bayesian analysis gave a posterior median of %.2f (95%% CrI %.2f to %.2f), with a probability of any benefit of %s%s. ",
                               tr(bayes$med), tr(bayes$lo), tr(bayes$hi), pct(bayes$p_benefit),
                               if (!is.na(bayes$p_mid)) sprintf(" and of an effect beyond the minimal important difference of %s", pct(bayes$p_mid)) else "") else "",
  if (!is.null(tsa)) sprintf("In trial sequential analysis the information accrued after the last of %d trials was %.0f%% of the required information size (%s participants); %s ",
                             nrow(tsa$fit$cum), 100 * tsa$fit$t_final, format(round(tsa$fit$ris), big.mark = ","),
                             sub("^(.)", "\\L\\1", tsa$fit$conclusion$text, perl = TRUE)) else "",
  "Bias-adjusted estimates are shown in the robustness table and figure.")
writeLines(methods, file.path("manuscript_snippets", paste0("robustness_", tag, "_methods.md")))
writeLines(results, file.path("manuscript_snippets", paste0("robustness_", tag, "_results.md")))
cat(paste(tab, collapse = "\n"), "\n")
