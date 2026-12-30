library(meta)
library(metafor)

# Expect objects cont_es or bin_es from 02_effect_sizes.R
#
# Defaults: REML + Hartung-Knapp (Cochrane mandate, July 2025)
#   method.tau = "REML"  -> replaces DerSimonian-Laird for tau² estimation
#   method.random.ci = "HK" -> Hartung-Knapp-Sidik-Jonkman adjustment for CIs/p-values
#                             (`hakn = TRUE` is the deprecated spelling: meta 8 warns)
#   adhoc.hakn.ci = "ci"    -> the reported interval is never narrower than the conventional
#                             (Wald) random-effects interval; see below
#   common = FALSE          -> print(), summary() and forest() show the random-effects model,
#                             the primary one, with no common-effect row, weights or diamond
#                             next to it (meta's default is common = TRUE)
#   test = "knha"           -> metafor's Hartung-Knapp (without the guard: see 10_robustness.R)
#
# Hartung-Knapp interval narrower than the conventional one. The Hartung-Knapp variance is
# the conventional variance times q, a scaled Q statistic. When the trials agree more closely
# than their standard errors predict, q is far below 1 and the interval collapses: five
# trials with SMD -0.50, -0.51, -0.49, -0.505, -0.50 (SE 0.2 to 0.5) gave -0.511 to -0.493,
# P = 9e-09, where the conventional interval is -0.726 to -0.278. Agreement between a few
# trials is not evidence of that precision. The sources:
#   [wiksten2016]   (abstract) with very homogeneous results the method gives narrower
#                   intervals and smaller P values than the classic one; a sensitivity
#                   analysis is recommended.
#   [jackson2017]   (full text) names this the most serious genuine concern, describes the
#                   convention of presenting the wider of the two intervals ("hybrid method
#                   2") and recommends a conventional random-effects analysis as a
#                   sensitivity analysis.
#   [vanaert2019]   (full text) the one concrete recommendation where caution is wanted:
#                   present the wider of the conventional and the Hartung-Knapp interval,
#                   in preference to the older constraint q >= 1.
#   [rover2015]     (full text) recommends the constraint q* = max(1, q) ("mKH",
#                   adhoc.hakn.ci = "se" in meta) for few studies of unequal precision; it
#                   is very conservative with few studies, and it also widens intervals
#                   that are already wider than the conventional one.
# All four support a correction; they differ on which. The pipeline uses the wider of the two
# intervals (adhoc.hakn.ci = "ci"), which changes a result only when the Hartung-Knapp
# interval is the narrower one; that choice between the two published corrections is a
# pipeline setting. MA_HK_ADHOC=se selects mKH, MA_HK_ADHOC=none the unmodified method.
# tables/primary_interval.csv holds the unmodified Hartung-Knapp, the conventional and the
# reported interval for every model, on every run: the sensitivity analysis of [jackson2017].
HK_ADHOC <- tolower(Sys.getenv("MA_HK_ADHOC", "ci"))
if (!HK_ADHOC %in% c("ci", "se", "none")) stop("MA_HK_ADHOC must be ci, se or none (found '", HK_ADHOC, "').")
HK_ADHOC_META <- if (HK_ADHOC == "none") "" else HK_ADHOC

# Study labels. escalc(slab = study) keeps the labels as an attribute of yi, not as a column:
# `cont_es$slab` is NULL, and metagen(studlab = NULL) numbers the studies. Every forest plot,
# funnel plot and leave-one-out table of this chain therefore showed 1, 2, 3 for the studies.
study_labels <- function(es) {
  lab <- if (!is.null(es$study)) es$study else if (!is.null(es$slab)) es$slab else attr(es$yi, "slab")
  if (is.null(lab) || length(lab) != nrow(es) || anyNA(lab)) stop("No study label for every row of the effect sizes: run 02_effect_sizes.R.")
  as.character(lab)
}

if (exists("cont_es")) {
  cont_model <- metagen(
    TE = cont_es$yi,
    seTE = sqrt(cont_es$vi),
    studlab = study_labels(cont_es),
    sm = "SMD",
    method.tau = "REML",
    method.random.ci = "HK",
    adhoc.hakn.ci = HK_ADHOC_META,
    common = FALSE
  )
}

if (exists("bin_es")) {
  bin_model <- metagen(
    TE = bin_es$yi,
    seTE = sqrt(bin_es$vi),
    studlab = study_labels(bin_es),
    sm = "RR",
    method.tau = "REML",
    method.random.ci = "HK",
    adhoc.hakn.ci = HK_ADHOC_META,
    common = FALSE
  )
}

# One row per model: what Hartung-Knapp alone gives, what the conventional method gives, and
# what is reported. Computed from the standard errors, not read back from the reported
# interval, so a meta version in which adhoc.hakn.ci did nothing would stop here.
primary_interval_row <- function(model, outcome) {
  k <- model$k
  crit_z <- qnorm(1 - (1 - model$level.ma) / 2)
  hk <- if (k >= 2) model$TE.random + c(-1, 1) * qt(1 - (1 - model$level.ma) / 2, k - 1) * model$seTE.hakn.ci else c(NA_real_, NA_real_)
  conv <- model$TE.random + c(-1, 1) * crit_z * model$seTE.classic
  narrower <- k >= 2 && diff(hk) < diff(conv)
  expected <- if (k < 2 || (narrower && HK_ADHOC == "ci")) conv else if (HK_ADHOC == "se") {
    model$TE.random + c(-1, 1) * qt(1 - (1 - model$level.ma) / 2, k - 1) * max(model$seTE.hakn.ci, model$seTE.classic)
  } else hk
  got <- c(model$lower.random, model$upper.random)
  if (!isTRUE(all.equal(got, expected, tolerance = 1e-6))) {
    stop("The ", outcome, " model reports ", signif(got[1], 5), " to ", signif(got[2], 5), " where MA_HK_ADHOC=", HK_ADHOC,
         " should give ", signif(expected[1], 5), " to ", signif(expected[2], 5), " (meta ", as.character(packageVersion("meta")),
         "): the Hartung-Knapp setting did not take effect.")
  }
  reported <- if (k < 2) "conventional (one study)" else if (narrower && HK_ADHOC == "ci") {
    "conventional: the Hartung-Knapp interval was narrower"
  } else if (HK_ADHOC == "se" && model$seTE.hakn.ci < model$seTE.classic) {
    "Hartung-Knapp with the variance not below the conventional one (mKH)"
  } else if (narrower) "Hartung-Knapp, NARROWER than the conventional interval (MA_HK_ADHOC=none)" else "Hartung-Knapp"
  if (narrower) {
    message("Hartung-Knapp interval narrower than the conventional one (", outcome, ", k = ", k, "): ",
            sprintf("%.3f to %.3f against %.3f to %.3f", hk[1], hk[2], conv[1], conv[2]), " on the ",
            if (model$sm %in% c("RR", "OR", "HR")) paste("log", model$sm) else model$sm, " scale. Reported: ", reported,
            ". See tables/primary_interval.csv.")
  }
  data.frame(outcome = outcome, measure = model$sm, scale = if (model$sm %in% c("RR", "OR", "HR")) paste("log", model$sm) else model$sm,
             k = k, estimate = model$TE.random, hk_ci_low = hk[1], hk_ci_high = hk[2],
             conventional_ci_low = conv[1], conventional_ci_high = conv[2],
             reported_ci_low = got[1], reported_ci_high = got[2], p_reported = model$pval.random,
             reported_interval = reported, hk_adhoc = HK_ADHOC)
}
primary_interval <- rbind(if (exists("cont_model")) primary_interval_row(cont_model, "continuous"),
                          if (exists("bin_model")) primary_interval_row(bin_model, "binary"))
if (!is.null(primary_interval)) {
  dir.create("tables", showWarnings = FALSE)
  write.csv(primary_interval, "tables/primary_interval.csv", row.names = FALSE)
}

# Example metafor model
if (exists("cont_es")) {
  cont_rma <- rma(yi = cont_es$yi, vi = cont_es$vi, method = "REML", test = "knha")
}

# --- Sparse binary data: a sensitivity analysis without continuity correction ----
# The primary binary model above is inverse variance on log risk ratios, and escalc()
# adds 0.5 to every cell of a study with a zero cell. With few events that correction
# biases the pooled estimate and, because it pulls the corrected studies towards each
# other, the Hartung-Knapp interval can come out far too narrow (six trials with 4/1420
# vs 27/710 events: RR 0.10, 0.07 to 0.14, against 0.07, 0.03 to 0.21 by Mantel-Haenszel
# without correction; with the guard above the primary row is now 0.04 to 0.25)
# [sweeting2004; bradburn2007; tsujimoto2024]. The module's rule for
# rare events (SKILL.md, step 12) was never applied by any template, and nothing told the
# reader that a correction had been made.
#
# So whenever an arm has fewer than RARE_EVENTS events (default 5, a pipeline setting) or a
# study has a zero cell, two analyses that need no correction are fitted and written next
# to the primary one in tables/rare_events_sensitivity.csv:
#   - Mantel-Haenszel risk ratio without continuity correction (common effect);
#   - a binomial-normal GLMM (odds ratio, unconditional model with fixed study effects).
# A study with no events in either arm adds nothing to either: Mantel-Haenszel gives it
# weight 0, and metafor::rma.glmm() leaves it out of the fit. It stays in
# tables/excluded_double_zero.csv and is counted in the note of the primary row.
# The sources compared these methods for odds ratios; using Mantel-Haenszel on the risk
# ratio is this pipeline's reading of them. The file is written on every run, also when
# the data are not sparse, so a table from an earlier run never stands in for this one.
# An analysis that cannot be fitted is a row with its reason, not a missing row.
if (exists("bin_model") && exists("bin_arms")) {
  RARE_EVENTS <- as.numeric(Sys.getenv("MA_RARE_EVENTS", "5"))
  if (is.na(RARE_EVENTS) || RARE_EVENTS < 1) stop("MA_RARE_EVENTS must be a number of events, 1 or more.")
  all_arms <- if (exists("bin_double_zero")) rbind(bin_arms, bin_double_zero) else bin_arms
  zero_cell <- with(bin_arms, ai == 0 | ci == 0 | ai == n1i | ci == n2i)
  few_events <- with(all_arms, ai < RARE_EVENTS | ci < RARE_EVENTS)
  sparse <- any(zero_cell) || any(few_events)

  sens_row <- function(analysis, measure, k, est = NA_real_, lo = NA_real_, hi = NA_real_, status = "fitted", note = "") {
    data.frame(analysis = analysis, measure = measure, k = k, estimate = exp(est), ci_low = exp(lo), ci_high = exp(hi),
               status = status, note = note)
  }
  rare_sens <- sens_row(
    "Primary: inverse variance, 0.5 added to the cells of a study with a zero cell, REML + Hartung-Knapp", "RR",
    bin_model$k, bin_model$TE.random, bin_model$lower.random, bin_model$upper.random,
    note = sprintf("%d of %d studies in the model have a zero cell; %d of all %d studies have an arm with fewer than %g events; %d left out for no events in either arm",
                   sum(zero_cell), nrow(bin_arms), sum(few_events), nrow(all_arms), RARE_EVENTS, nrow(all_arms) - nrow(bin_arms)))
  if (sparse) {
    # suppressWarnings: with no correction the single-study log RR of a zero-cell study is
    # infinite, which rma.mh() and rma.glmm() report; the pooled estimates do not use it.
    mh <- tryCatch(
      suppressWarnings(metafor::rma.mh(measure = "RR", ai = ai, n1i = n1i, ci = ci, n2i = n2i, data = bin_arms,
                                       add = 0, to = "none", correct = FALSE)),
      error = function(e) conditionMessage(e))
    mh_label <- "Sensitivity: Mantel-Haenszel, no continuity correction, common effect"
    rare_sens <- rbind(rare_sens, if (is.character(mh) || !is.finite(mh$b[1]) || !is.finite(mh$se)) {
      sens_row(mh_label, "RR", nrow(bin_arms), status = "not fitted",
               note = if (is.character(mh)) mh else "no finite estimate (no events in one arm of every study?)")
    } else {
      sens_row(mh_label, "RR", mh$k, mh$b[1], mh$ci.lb, mh$ci.ub)
    })
    glmm <- tryCatch(
      suppressWarnings(metafor::rma.glmm(measure = "OR", ai = ai, n1i = n1i, ci = ci, n2i = n2i,
                                         data = bin_arms, model = "UM.FS")),
      error = function(e) conditionMessage(e))
    glmm_label <- "Sensitivity: binomial-normal GLMM (unconditional, fixed study effects), no continuity correction"
    rare_sens <- rbind(rare_sens, if (is.character(glmm) || !is.finite(glmm$b[1]) || !is.finite(glmm$se)) {
      sens_row(glmm_label, "OR", nrow(bin_arms), status = "not fitted",
               note = if (is.character(glmm)) glmm else "no finite estimate")
    } else {
      sens_row(glmm_label, "OR", glmm$k, glmm$b[1], glmm$ci.lb, glmm$ci.ub,
               note = sprintf("tau2 %.3f; an odds ratio, close to the risk ratio only when events are rare", glmm$tau2))
    })
    message("Sparse binary data (", sum(zero_cell), " studies with a zero cell, ", sum(few_events),
            " with an arm under ", RARE_EVENTS, " events): the primary model uses a 0.5 continuity correction. ",
            "Compare it with tables/rare_events_sensitivity.csv and report both; where they disagree, ",
            "the analyses without a correction are the ones to rely on (SKILL.md, step 12).")
  } else {
    rare_sens$note <- paste0(rare_sens$note, "; data are not sparse: no sensitivity analysis needed")
  }
  dir.create("tables", showWarnings = FALSE)
  write.csv(rare_sens, "tables/rare_events_sensitivity.csv", row.names = FALSE)
}
