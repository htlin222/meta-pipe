library(meta)
library(metafor)

# Expect objects cont_es or bin_es from 02_effect_sizes.R
#
# Defaults: REML + Hartung-Knapp (Cochrane mandate, July 2025)
#   method.tau = "REML"  -> replaces DerSimonian-Laird for tau² estimation
#   method.random.ci = "HK" -> Hartung-Knapp-Sidik-Jonkman adjustment for CIs/p-values
#                             (`hakn = TRUE` is the deprecated spelling: meta 8 warns)
#   test = "knha"           -> metafor equivalent

if (exists("cont_es")) {
  cont_model <- metagen(
    TE = cont_es$yi,
    seTE = sqrt(cont_es$vi),
    studlab = cont_es$slab,
    sm = "SMD",
    method.tau = "REML",
    method.random.ci = "HK"
  )
}

if (exists("bin_es")) {
  bin_model <- metagen(
    TE = bin_es$yi,
    seTE = sqrt(bin_es$vi),
    studlab = bin_es$slab,
    sm = "RR",
    method.tau = "REML",
    method.random.ci = "HK"
  )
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
# without correction) [sweeting2004; bradburn2007; tsujimoto2024]. The module's rule for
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
