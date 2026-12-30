# =============================================================================
# nma_18_decision_threshold.R — Phillippo (2018/2019) Decision Threshold Analysis
# & Minimal Important Difference (MID) / 95% Prediction Interval Profiling
# =============================================================================
# Quantifies how sensitive the #1 ranked treatment in a network meta-analysis is
# to trial-level bias or sampling error (Phillippo et al., J R Stat Soc Ser A
# 2018;181:843-867; Ann Intern Med 2019;170:538-546) and computes posterior
# probabilities of exceeding a prespecified Minimal Important Difference (MID)
# alongside 95% prediction intervals (PrI).
#
# Statistical safeguard (marginal RE GLS identity):
#   In random-effects threshold analysis, passing MCMC cov(d) (which integrates
#   over E[tau^2]) alongside V_lik + median(tau)^2*I violates the influence
#   identity H %*% X = I (yielding H_ii > 1 and artificially narrow thresholds).
#   This script uses the exact marginal RE covariance V_re = V_lik + E[tau^2]*I
#   (including 0.5*v0 and 0.5*E[tau^2] shared-control covariance for multi-arm
#   trials) and V_post_gls = solve(t(X) %*% solve(V_re) %*% X), verifying
#   max(abs(H %*% X - I)) < 1e-10 before calling nmathresh::nma_thresh().
#
# Usage (from 06_analysis/):
#   Rscript nma_18_decision_threshold.R <contrast_csv> [gemtc_rds] [tag=main]
#
# Required columns in <contrast_csv>:
#   study (or study_id), treat1, treat2, TE (log-ratio or MD/SMD), seTE
#   Multi-arm trials: either all k(k-1)/2 comparisons (netmeta format, as in
#   nma_prepared_data.csv) or k - 1 comparisons that share one arm. Each trial enters the
#   threshold analysis as k - 1 correlated contrasts; the threshold table has one row for each.
#
# Optional [gemtc_rds]:
#   A saved gemtc mtc.result object OR list(res = mtc.result, id_map = ...).
#   If omitted or not found, fits a frequentist REML NMA via netmeta to obtain
#   d_hat and tau^2: the table then holds the REML estimate, its Wald 95% CI, netmeta's
#   prediction interval, and P(benefit) / P(MID) from the normal approximation.
#
# Environment variables:
#   NMA_SMALL_VALUES  REQUIRED: "desirable" (lower is better, e.g. HR of death) or
#                     "undesirable" (higher is better, e.g. OR of response)
#   NMA_METRIC        REQUIRED: "ratio" (TE is a log ratio: or give HR, OR, RR, IRR) or
#                     "diff" (TE is a difference: or give MD, SMD, RD)
#                     Neither has a default: which treatment is "optimal" and whether TE is
#                     exponentiated depend on them, and a wrong guess gives a normal-looking table.
#   NMA_REF_TREAT     reference treatment (default: most frequent treat2, announced)
#   NMA_OUTCOME       short outcome label for axis titles
#   NMA_MID           minimal important difference on natural scale. Without it a placeholder
#                     is used (0.85 / 1.15 for a ratio, -0.2 / 0.2 for a difference) and marked
#                     in the table (mid_source = "placeholder"): give the MID of the protocol.
#   NMA_LABELS        optional CSV (treatment,label) for display names
#   NMA_MAX_TRIALS    max trials shown in Panel B threshold forest (default: 8)
#   NMA_SEED          RNG seed for predictive draws (default: 20260101)
#   NMA_SKIP_FIG      "yes" to skip figure rendering (tables only; default: "no")
# =============================================================================
suppressPackageStartupMessages({
  library(dplyr)
  library(readr)
  library(nmathresh)
})

env <- function(k, d) { v <- Sys.getenv(k); if (nzchar(v)) v else d }
set.seed(as.integer(env("NMA_SEED", "20260101")))

args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 1) {
  stop("Usage: Rscript nma_18_decision_threshold.R <contrast_csv> [gemtc_rds] [tag=main]")
}
contrast_csv <- args[1]
rds_path     <- if (length(args) >= 2 && nzchar(args[2]) && args[2] != "none") args[2] else ""
tag          <- if (length(args) >= 3 && nzchar(args[3])) args[3] else "main"

dir.create("tables", showWarnings = FALSE, recursive = TRUE)
dir.create("figures", showWarnings = FALSE, recursive = TRUE)

# --- 1. Load trial-level contrast table --------------------------------------
ext <- read_csv(contrast_csv, show_col_types = FALSE)
if (!"study" %in% names(ext) && "study_id" %in% names(ext)) ext$study <- ext$study_id
req_cols <- c("study", "treat1", "treat2", "TE", "seTE")
miss <- setdiff(req_cols, names(ext))
if (length(miss) > 0) stop("Missing required columns in contrast CSV: ", paste(miss, collapse = ", "))

ext <- ext |>
  mutate(
    study  = as.character(study),
    treat1 = as.character(treat1),
    treat2 = as.character(treat2),
    TE     = suppressWarnings(as.numeric(TE)),
    seTE   = suppressWarnings(as.numeric(seTE))
  )
# A contrast without a usable effect or standard error used to be dropped without a word, and the
# analysis ran on the rest (a trial fewer, or one arm of a multi-arm trial fewer). It stops here.
bad_row <- !is.finite(ext$TE) | !is.finite(ext$seTE) | ext$seTE <= 0
if (any(bad_row)) {
  stop(sum(bad_row), " contrast row(s) with a missing or non-numeric TE, or a missing or non-positive seTE: ",
       paste(sprintf("%s (%s vs %s)", ext$study[bad_row], ext$treat1[bad_row], ext$treat2[bad_row]), collapse = "; "),
       ". Complete or remove them in the contrast CSV: the threshold analysis does not drop trials by itself.")
}

# Direction of benefit and scale are settings of the analysis, stated once and never assumed
# [rucker2015; salanti2011]. They used to default to "desirable" and "ratio", and any other value
# (a typo, "HR", "higher") silently meant the opposite: abstinence analysed as lower-is-better named
# the worst treatment as optimal, and mean differences were exponentiated.
sv_raw <- tolower(trimws(env("NMA_SMALL_VALUES", "")))
if (!sv_raw %in% c("desirable", "undesirable")) {
  stop("NMA_SMALL_VALUES must be set to 'desirable' (lower values are better) or 'undesirable' (higher values are better)",
       if (nzchar(sv_raw)) paste0("; got '", sv_raw, "'") else "; it is not set", ".")
}
SMALL_GOOD <- sv_raw == "desirable"
metric_raw <- toupper(trimws(env("NMA_METRIC", "")))
IS_RATIO <- if (metric_raw %in% c("RATIO", "HR", "OR", "RR", "IRR")) TRUE else
  if (metric_raw %in% c("DIFF", "DIFFERENCE", "MD", "SMD", "RD")) FALSE else
  stop("NMA_METRIC must be set to 'ratio' (TE is a log ratio; HR, OR, RR, IRR are accepted) or 'diff' ",
       "(TE is a difference; MD, SMD, RD are accepted)",
       if (nzchar(metric_raw)) paste0("; got '", metric_raw, "'") else "; it is not set", ".")
cat(sprintf("Settings: %s values are better (NMA_SMALL_VALUES=%s); TE is a %s (NMA_METRIC=%s)\n",
            if (SMALL_GOOD) "lower" else "higher", sv_raw, if (IS_RATIO) "log ratio" else "difference", metric_raw))
OUTCOME    <- env("NMA_OUTCOME", if (IS_RATIO) "Effect ratio" else "Effect difference")
MAX_TRIALS <- as.integer(env("NMA_MAX_TRIALS", "8"))

default_mid <- if (IS_RATIO) {
  if (SMALL_GOOD) 0.85 else 1.15
} else {
  if (SMALL_GOOD) -0.20 else 0.20
}
MID_SOURCE <- if (nzchar(Sys.getenv("NMA_MID"))) "NMA_MID" else "placeholder"
MID_NAT   <- as.numeric(env("NMA_MID", as.character(default_mid)))
if (!is.finite(MID_NAT) || (IS_RATIO && MID_NAT <= 0)) stop("NMA_MID is not a usable number: '", Sys.getenv("NMA_MID"), "'.")
if (MID_SOURCE == "placeholder") {
  warning("NMA_MID is not set: P(beyond MID) uses the placeholder ", MID_NAT,
          ", which is not a minimal important difference for this outcome. Set NMA_MID from the protocol.", call. = FALSE)
}
MID_SCALE <- if (IS_RATIO) log(MID_NAT) else MID_NAT
NULL_VAL  <- if (IS_RATIO) 1.0 else 0.0
xfrm      <- function(x) if (IS_RATIO) exp(x) else x

REF <- env("NMA_REF_TREAT", names(sort(table(ext$treat2), decreasing = TRUE))[1])
if (!nzchar(Sys.getenv("NMA_REF_TREAT"))) cat("NMA_REF_TREAT not set: using '", REF, "' (the most frequent treat2) as reference\n", sep = "")
all_trts <- sort(unique(c(ext$treat1, ext$treat2)))
if (!REF %in% all_trts) stop("Reference treatment '", REF, "' not found in contrast CSV.")

# Display labels
disp_lab <- setNames(all_trts, all_trts)
lf <- env("NMA_LABELS", "")
if (nzchar(lf) && file.exists(lf)) {
  L <- read_csv(lf, show_col_types = FALSE)
  hit <- L$treatment %in% all_trts
  disp_lab[L$treatment[hit]] <- L$label[hit]
}

# --- 2. Extract posterior draws (gemtc .rds) or frequentist REML fallback ----
S <- NULL
d_point <- NULL
tau_draws <- NULL
tau2_bar <- NULL
source_model <- "frequentist_REML"

if (nzchar(rds_path) && file.exists(rds_path)) {
  if (!requireNamespace("gemtc", quietly = TRUE)) {
    stop("gemtc package required to read ", rds_path)
  }
  obj <- readRDS(rds_path)
  res <- if (inherits(obj, "mtc.result")) obj else if (!is.null(obj$res)) obj$res else stop("Unrecognized RDS object: expected mtc.result or list(res=...)")
  id_map <- if (!inherits(obj, "mtc.result")) obj$id_map else NULL
  map_orig <- function(x) {
    x <- as.character(x)
    if (!is.null(id_map) && isTRUE(id_map$changed)) unname(id_map$to_orig[x]) else x
  }
  map_safe <- function(x) {
    x <- as.character(x)
    if (!is.null(id_map) && isTRUE(id_map$changed)) unname(id_map$to_safe[x]) else x
  }
  ref_safe <- map_safe(REF)
  rel <- gemtc::relative.effect(res, t1 = ref_safe, preserve.extra = FALSE)
  S_raw <- do.call(rbind, lapply(rel$samples, as.matrix))
  pref <- paste0("d.", ref_safe, ".")
  keep <- startsWith(colnames(S_raw), pref)
  S <- S_raw[, keep, drop = FALSE]
  colnames(S) <- map_orig(substring(colnames(S), nchar(pref) + 1L))
  M_all <- do.call(rbind, lapply(res$samples, as.matrix))
  tau_draws <- if ("sd.d" %in% colnames(M_all)) as.numeric(M_all[, "sd.d"]) else rep(0, nrow(S))
  tau2_bar  <- mean(tau_draws^2)
  source_model <- "bayesian_gemtc"
} else {
  if (!requireNamespace("netmeta", quietly = TRUE)) {
    stop("Provide a gemtc .rds fit or install netmeta for frequentist REML fallback.")
  }
  # netmeta requires all k*(k-1)/2 pairwise edges for multi-arm trials; complete any
  # missing arm-vs-arm contrasts via shared-reference consistency when input is baseline-relative
  nm_in <- ext
  multi_st <- nm_in |> count(study) |> filter(n >= 2) |> pull(study)
  extra_rows <- list()
  for (st in multi_st) {
    sub_df <- nm_in |> filter(study == st)
    arms <- unique(c(sub_df$treat1, sub_df$treat2))
    if (length(arms) >= 3 && nrow(sub_df) < choose(length(arms), 2)) {
      # Build anchor-relative TE/var for all arms in this study
      refs <- names(sort(table(c(sub_df$treat2, sub_df$treat1)), decreasing = TRUE))
      anchor <- refs[1]
      anc_te <- setNames(0, anchor)
      anc_v  <- setNames(0, anchor)
      for (r in seq_len(nrow(sub_df))) {
        t1 <- sub_df$treat1[r]; t2 <- sub_df$treat2[r]
        if (t2 == anchor) { anc_te[t1] <-  sub_df$TE[r]; anc_v[t1] <- sub_df$seTE[r]^2 }
        if (t1 == anchor) { anc_te[t2] <- -sub_df$TE[r]; anc_v[t2] <- sub_df$seTE[r]^2 }
      }
      v0 <- 0.5 * min(sub_df$seTE^2)
      existing_pairs <- paste(pmin(sub_df$treat1, sub_df$treat2), pmax(sub_df$treat1, sub_df$treat2), sep = "||")
      for (i in seq_along(arms)) {
        for (j in seq_along(arms)) {
          if (i < j) {
            a <- arms[i]; b <- arms[j]
            pk <- paste(min(a, b), max(a, b), sep = "||")
            if (!(pk %in% existing_pairs) && all(c(a, b) %in% names(anc_te))) {
              te_ab <- unname(anc_te[a] - anc_te[b])
              se_ab <- sqrt(max(1e-8, unname(anc_v[a] + anc_v[b] - 2 * v0)))
              extra_rows[[length(extra_rows) + 1L]] <- tibble(
                study = st, treat1 = a, treat2 = b, TE = te_ab, seTE = se_ab
              )
            }
          }
        }
      }
    }
  }
  if (length(extra_rows) > 0) nm_in <- bind_rows(nm_in, bind_rows(extra_rows))
  nm <- netmeta::netmeta(
    TE = nm_in$TE, seTE = nm_in$seTE,
    treat1 = nm_in$treat1, treat2 = nm_in$treat2, studlab = nm_in$study,
    sm = if (metric_raw %in% c("RATIO", "DIFF", "DIFFERENCE")) "" else metric_raw,   # the measure given, never "HR" for any ratio
    reference.group = REF,
    common = FALSE, random = TRUE, method.tau = "REML"
  )
  trts_nr <- setdiff(nm$trts, REF)
  d_reml  <- nm$TE.random[trts_nr, REF]
  # The frequentist results are the model's own: the REML estimate, its Wald interval and netmeta's
  # prediction interval. They used to be the median and quantiles of 20,000 normal draws simulated
  # around the estimate, under the heading "CrI" (smoking cessation, D vs A: 1.164 to 4.914 with a
  # prediction interval of 0.551 to 10.60, where netmeta gives 1.158 to 4.853 and 0.503 to 11.16).
  d_point <- setNames(as.numeric(d_reml), trts_nr)
  freq <- data.frame(row.names = trts_nr, se = nm$seTE.random[trts_nr, REF],
                     lo = nm$lower.random[trts_nr, REF], hi = nm$upper.random[trts_nr, REF],
                     pri_lo = nm$lower.predict[trts_nr, REF], pri_hi = nm$upper.predict[trts_nr, REF])
  tau2_bar  <- nm$tau^2
}
BAYES <- source_model == "bayesian_gemtc"
INT <- if (BAYES) "CrI" else "CI"      # what the interval is called in the table and the figure

trts_nonref <- if (BAYES) colnames(S) else trts_nr
K <- length(trts_nonref)
if (K < 2) stop("Threshold analysis requires at least 2 non-reference treatments.")

# --- 3. Posterior 95% CrI, 95% PrI, P(benefit), P(exceeds MID) ---------------
q3 <- function(x) quantile(x, c(0.5, 0.025, 0.975), names = FALSE)

mid_pri_df <- bind_rows(lapply(trts_nonref, function(tr) {
  if (BAYES) {
    d_s <- S[, tr]
    pred_s <- d_s + rnorm(length(d_s), 0, tau_draws)
    cr <- q3(xfrm(d_s))
    pr <- q3(xfrm(pred_s))
    p_ben <- if (SMALL_GOOD) mean(d_s < 0) else mean(d_s > 0)
    p_mid <- if (SMALL_GOOD) mean(d_s < MID_SCALE) else mean(d_s > MID_SCALE)
  } else {
    # p_benefit and p_mid: the normal approximation around the estimate (not posterior probabilities)
    f <- freq[tr, ]
    cr <- xfrm(c(d_point[[tr]], f$lo, f$hi)); pr <- xfrm(c(NA, f$pri_lo, f$pri_hi))
    below <- function(x) pnorm((x - d_point[[tr]]) / f$se)
    p_ben <- if (SMALL_GOOD) below(0) else 1 - below(0)
    p_mid <- if (SMALL_GOOD) below(MID_SCALE) else 1 - below(MID_SCALE)
  }
  tibble(
    treatment    = tr,
    label        = unname(disp_lab[tr]),
    est          = cr[1],
    cri_lo       = cr[2],
    cri_hi       = cr[3],
    pri_lo       = pr[2],
    pri_hi       = pr[3],
    cri_txt      = sprintf("%.2f (%.2f to %.2f)", cr[1], cr[2], cr[3]),
    pri_txt      = sprintf("%.2f to %.2f", pr[2], pr[3]),
    p_benefit    = p_ben,
    p_mid        = p_mid,
    mid_value    = MID_NAT,
    mid_source   = MID_SOURCE,
    source_model = source_model,
    interval     = if (BAYES) "95% credible interval (posterior quantiles)" else "95% confidence interval (Wald, REML)"
  )
})) |>
  arrange(if (SMALL_GOOD) est else desc(est))

write_csv(mid_pri_df, sprintf("tables/nma_mid_pri_%s.csv", tag))

# --- 4. Exact Marginal RE GLS Phillippo (2018) Threshold Analysis ------------
# A k-arm trial carries k - 1 independent contrasts, and two contrasts that share an arm are
# correlated: cov(y_a0, y_b0) is the variance of the shared arm, (v_a0 + v_b0 - v_ab) / 2, and the
# random effects add tau^2 / 2 [franchini2012; dias2013]. The contrast CSV may list a multi-arm
# trial either way the pipeline writes it:
#   all k(k-1)/2 contrasts (netmeta format, nma_prepared_data.csv): reduced here to k - 1 contrasts
#     against one arm, with the exact covariance. Entering all of them as data points, as this
#     script did, counts the trial more than once and gives standard errors that are too small;
#   k - 1 contrasts that share one arm, in either column: the shared-arm variance is not in the
#     data and is approximated as half the smallest contrast variance (a pipeline setting, the
#     same one the netmeta fallback above uses).
# Anything else (a repeated comparison, contrasts that do not add up) stops the run.
reduce_multiarm <- function(ext, ref) {
  rows <- list(); blocks <- list(); notes <- character(0); pos <- 0L
  for (st in unique(ext$study)) {
    r <- ext[ext$study == st, , drop = FALSE]
    arms <- unique(c(r$treat1, r$treat2)); k <- length(arms)
    if (any(r$treat1 == r$treat2)) stop("Study ", st, ": a contrast compares a treatment with itself.")
    if (anyDuplicated(paste(pmin(r$treat1, r$treat2), pmax(r$treat1, r$treat2), sep = "||")))
      stop("Study ", st, ": the same comparison is listed more than once. Use one row per comparison and trial.")
    if (nrow(r) == 1L) {
      rows[[length(rows) + 1L]] <- r[, c("study", "treat1", "treat2", "TE", "seTE")]
      blocks[[length(blocks) + 1L]] <- list(idx = pos + 1L, lik = matrix(r$seTE^2, 1, 1)); pos <- pos + 1L
      next
    }
    pair <- function(a, b) {               # effect and variance of a vs b, NULL when not listed
      i <- which(r$treat1 == a & r$treat2 == b); j <- which(r$treat1 == b & r$treat2 == a)
      if (length(i)) c(r$TE[i], r$seTE[i]^2) else if (length(j)) c(-r$TE[j], r$seTE[j]^2) else NULL
    }
    deg <- vapply(arms, function(a) sum(r$treat1 == a | r$treat2 == a), 1L)
    full <- nrow(r) == choose(k, 2)
    if (full) {
      base <- if (ref %in% arms) ref else names(sort(-table(r$treat2)))[1]
    } else if (nrow(r) == k - 1L && sum(deg == k - 1L) == 1L) {
      base <- arms[deg == k - 1L]
    } else {
      stop("Study ", st, ": ", k, " arms with ", nrow(r), " contrast rows. Give all ", choose(k, 2),
           " comparisons, or ", k - 1L, " that share one arm.")
    }
    others <- setdiff(arms, base)
    eff <- t(vapply(others, function(a) pair(a, base), numeric(2)))
    lik <- diag(eff[, 2], nrow = length(others))
    for (i in seq_along(others)) for (j in seq_along(others)) if (i < j) {
      if (full) {
        ij <- pair(others[i], others[j])
        if (abs(eff[i, 1] - eff[j, 1] - ij[1]) > 1e-3)
          stop("Study ", st, ": the contrasts of this multi-arm trial do not add up (",
               others[i], " vs ", others[j], ").")
        v0 <- (eff[i, 2] + eff[j, 2] - ij[2]) / 2
        if (!is.finite(v0) || v0 <= 0)
          stop("Study ", st, ": the contrast standard errors give no positive variance for the shared arm.")
      } else {
        v0 <- 0.5 * min(eff[, 2])
      }
      lik[i, j] <- lik[j, i] <- v0
    }
    notes <- c(notes, sprintf("%s: %d-arm trial entered as %d contrasts vs %s (%s)", st, k, k - 1L, base,
                              if (full) "exact shared-arm covariance" else "shared-arm variance approximated as half the smallest contrast variance"))
    rows[[length(rows) + 1L]] <- tibble(study = st, treat1 = others, treat2 = base, TE = eff[, 1], seTE = sqrt(eff[, 2]))
    blocks[[length(blocks) + 1L]] <- list(idx = pos + seq_along(others), lik = lik); pos <- pos + length(others)
  }
  list(ext = bind_rows(rows), blocks = blocks, notes = notes)
}
red <- reduce_multiarm(ext, REF)
ext <- red$ext
if (length(red$notes)) cat("Multi-arm trials:\n", paste0("  ", red$notes, "\n"), sep = "")
n_con <- nrow(ext)
V_lik <- matrix(0, n_con, n_con)
V_re  <- matrix(0, n_con, n_con)
for (b in red$blocks) {
  m <- length(b$idx)
  V_lik[b$idx, b$idx] <- b$lik
  V_re[b$idx, b$idx]  <- b$lik + tau2_bar * (diag(0.5, m) + matrix(0.5, m, m))
}

X <- matrix(0, nrow = n_con, ncol = K, dimnames = list(paste0(ext$study, ": ", ext$treat1, " v ", ext$treat2), trts_nonref))
for (i in seq_len(n_con)) {
  t1 <- ext$treat1[i]; t2 <- ext$treat2[i]
  if (t1 != REF) X[i, t1] <-  1
  if (t2 != REF) X[i, t2] <- -1
}

V_post_gls <- solve(t(X) %*% solve(V_re) %*% X)
H_mat      <- V_post_gls %*% t(X) %*% solve(V_re)
H_err      <- max(abs(H_mat %*% X - diag(K)))
if (H_err >= 1e-10) {
  stop(sprintf("Threshold influence identity violated: max|H*X - I| = %.3e", H_err))
}
cat(sprintf("Phillippo threshold check: max|H*X - I| = %.2e, E[tau^2] = %.5f\n", H_err, tau2_bar))

# Bayesian fit: posterior means. Frequentist fallback: the REML estimates; the mean of 20,000
# draws simulated around them, used before, moved every threshold by simulation noise.
d_hat <- if (BAYES) colMeans(S) else d_point[trts_nonref]
trt_names_all <- c(REF, trts_nonref)
thr <- nma_thresh(
  mean.dk  = d_hat,
  lhood    = V_re,
  post     = V_post_gls,
  nmatype  = "fixed",
  X        = X,
  opt.max  = !SMALL_GOOD,
  trt.code = trt_names_all
)

clean_alt <- function(x) {
  x <- as.character(x)
  ifelse(is.na(x) | x == "NA" | x == "", NA_character_, x)
}

obs_est <- xfrm(ext$TE)
obs_lci <- xfrm(ext$TE - 1.96 * ext$seTE)
obs_uci <- xfrm(ext$TE + 1.96 * ext$seTE)
opt_trt <- if (is.numeric(thr$kstar)) trt_names_all[thr$kstar] else as.character(thr$kstar)

thr_tbl <- tibble(
  study         = ext$study,
  treat1        = ext$treat1,
  treat2        = ext$treat2,
  contrast      = paste0(unname(disp_lab[ext$treat1]), " vs ", unname(disp_lab[ext$treat2])),
  optimal_trt   = opt_trt,
  obs_est       = obs_est,
  obs_lci       = obs_lci,
  obs_uci       = obs_uci,
  obs_te        = ext$TE,
  lo_shift_te   = thr$thresholds$lo,
  hi_shift_te   = thr$thresholds$hi,
  lo_thresh     = ifelse(is.finite(thr$thresholds$lo), xfrm(ext$TE + thr$thresholds$lo), NA_real_),
  hi_thresh     = ifelse(is.finite(thr$thresholds$hi), xfrm(ext$TE + thr$thresholds$hi), NA_real_),
  lo_new_opt    = clean_alt(thr$thresholds$lo.newkstar),
  hi_new_opt    = clean_alt(thr$thresholds$hi.newkstar),
  min_abs_shift = pmin(abs(thr$thresholds$lo), abs(thr$thresholds$hi), na.rm = TRUE),
  inside_ci     = (!is.na(lo_thresh) & lo_thresh >= obs_lci & lo_thresh <= obs_uci) |
                  (!is.na(hi_thresh) & hi_thresh >= obs_lci & hi_thresh <= obs_uci),
  max_hx_err    = H_err
) |>
  arrange(min_abs_shift)

write_csv(thr_tbl, sprintf("tables/nma_threshold_%s.csv", tag))
cat(sprintf("Optimal #1 treatment: %s | Decision-switch thresholds inside 95%% CI: %d / %d contrasts (%d trials)\n",
            opt_trt, sum(thr_tbl$inside_ci), nrow(thr_tbl), length(unique(thr_tbl$study[thr_tbl$inside_ci]))))

# --- 5. Publication Figure (3-column aligned grid, 7.15 in, 300 DPI) ---------
if (tolower(env("NMA_SKIP_FIG", "no")) != "yes") {
  suppressPackageStartupMessages({
    library(ggplot2)
    library(patchwork)
    library(ragg)
  })

  INK   <- "#1B365D"
  RED   <- "#B22222"
  TEAL  <- "#0072B2"
  FONT  <- "sans"

  # Panel A: 95% CrI + 95% PrI + P(benefit) + P(MID)
  p7a_df <- mid_pri_df |>
    mutate(
      y       = rev(seq_len(n())),
      sig     = if (SMALL_GOOD) cri_hi < NULL_VAL else cri_lo > NULL_VAL,
      sig_lab = ifelse(sig, sprintf("95%% %s excludes %.2f", INT, NULL_VAL), sprintf("95%% %s crosses %.2f", INT, NULL_VAL)),
      pben_tx = sprintf("%.0f%%", 100 * p_benefit),
      pmid_tx = sprintf("%.0f%%", 100 * p_mid)
    )
  ny7 <- nrow(p7a_df)
  ylim7 <- c(0.2, ny7 + 1.50)
  hdr7  <- ny7 + 0.95
  sig_levels <- c(sprintf("95%% %s excludes %.2f", INT, NULL_VAL), sprintf("95%% %s crosses %.2f", INT, NULL_VAL))

  xmin_a <- if (IS_RATIO) max(0.10, min(p7a_df$pri_lo, na.rm = TRUE) * 0.85) else min(p7a_df$pri_lo, na.rm = TRUE) * 1.1
  xmax_a <- if (IS_RATIO) min(10.0, max(p7a_df$pri_hi, na.rm = TRUE) * 1.15) else max(p7a_df$pri_hi, na.rm = TRUE) * 1.1
  p7a_df <- p7a_df |>
    mutate(pri_lo_p = pmax(pri_lo, xmin_a), pri_hi_p = pmin(pri_hi, xmax_a))

  p7a_left <- ggplot(p7a_df, aes(0, y)) +
    geom_text(aes(label = label, fontface = ifelse(sig, "bold", "plain")),
              hjust = 0, size = 2.7, family = FONT, colour = "#111827") +
    annotate("text", 0, hdr7, label = sprintf("Regimen vs %s", disp_lab[REF]),
             hjust = 0, fontface = "bold", size = 2.75, family = FONT) +
    scale_x_continuous(limits = c(0, 1), expand = c(0, 0)) +
    coord_cartesian(ylim = ylim7, clip = "off") +
    theme_void() + theme(plot.margin = margin(4, 2, 30, 8))

  p7a_mid <- ggplot(p7a_df, aes(est, y)) +
    annotate("rect",
             xmin = if (SMALL_GOOD) xmin_a else MID_NAT,
             xmax = if (SMALL_GOOD) MID_NAT else xmax_a,
             ymin = 0.45, ymax = ny7 + 0.5, fill = "#EBF4FA", alpha = 0.75) +
    annotate("segment", x = NULL_VAL, xend = NULL_VAL, y = 0.45, yend = ny7 + 0.5,
             linewidth = 0.4, colour = "#374151") +
    annotate("segment", x = MID_NAT, xend = MID_NAT, y = 0.45, yend = ny7 + 0.5,
             linewidth = 0.4, linetype = "dashed", colour = TEAL) +
    geom_segment(aes(x = pri_lo_p, xend = pri_hi_p, yend = y), linewidth = 0.45, colour = "#94A3B8") +
    geom_segment(aes(x = cri_lo, xend = cri_hi, yend = y, colour = sig_lab), linewidth = 1.15, show.legend = FALSE) +
    geom_point(aes(shape = sig_lab, fill = sig_lab, colour = sig_lab), size = 2.15) +
    scale_colour_manual(values = setNames(c(INK, "#475569"), sig_levels), breaks = sig_levels, name = NULL) +
    scale_fill_manual(values = setNames(c(INK, "white"), sig_levels), breaks = sig_levels, name = NULL) +
    scale_shape_manual(values = setNames(c(21, 22), sig_levels), breaks = sig_levels, name = NULL) +
    { if (IS_RATIO) scale_x_log10(limits = c(xmin_a, xmax_a)) else scale_x_continuous(limits = c(xmin_a, xmax_a)) } +
    coord_cartesian(ylim = ylim7, clip = "off") +
    annotate("text", MID_NAT, hdr7, label = sprintf("MID (%.2f)", MID_NAT),
             hjust = if (SMALL_GOOD) 1.08 else -0.08, size = 2.45, fontface = "bold", colour = TEAL, family = FONT) +
    annotate("text", NULL_VAL, hdr7, label = "Null",
             hjust = if (SMALL_GOOD) -0.15 else 1.15, size = 2.45, colour = "#374151", family = FONT) +
    labs(x = sprintf("%s (%sthick = 95%% %s, thin = 95%% PrI)", OUTCOME, if (IS_RATIO) "log scale; " else "", INT), y = NULL) +
    theme_classic(base_size = 8.1, base_family = FONT) +
    theme(axis.line.y = element_blank(), axis.ticks.y = element_blank(), axis.text.y = element_blank(),
          axis.title.x = element_text(size = 7.6, margin = margin(t = 4)),
          legend.position = "bottom", legend.text = element_text(size = 7.3),
          legend.margin = margin(t = -3), legend.key.width = unit(0.9, "lines"),
          plot.margin = margin(4, 4, 2, 4))

  cmp_sym <- if (SMALL_GOOD) "<" else ">"
  p7a_right <- ggplot(p7a_df, aes(y = y)) +
    geom_text(aes(x = 0.00, label = pri_txt, fontface = ifelse(sig, "bold", "plain")),
              hjust = 0, size = 2.55, family = FONT, colour = "#334155") +
    geom_text(aes(x = 0.54, label = pben_tx, fontface = ifelse(sig, "bold", "plain")),
              hjust = 0.5, size = 2.55, family = FONT, colour = "#111827") +
    geom_text(aes(x = 0.88, label = pmid_tx, fontface = ifelse(sig, "bold", "plain"),
                  colour = ifelse(sig, INK, "#334155")),
              hjust = 0.5, size = 2.55, family = FONT) +
    scale_colour_identity() +
    annotate("text", 0.00, hdr7, label = "95% PrI", hjust = 0, fontface = "bold", size = 2.7, family = FONT) +
    annotate("text", 0.54, hdr7, label = sprintf("P(%s%.2f)", cmp_sym, NULL_VAL), hjust = 0.5, fontface = "bold", size = 2.7, family = FONT) +
    annotate("text", 0.88, hdr7, label = sprintf("P(%s%.2f)", cmp_sym, MID_NAT), hjust = 0.5, fontface = "bold", size = 2.7, family = FONT) +
    scale_x_continuous(limits = c(0, 1.06), expand = c(0, 0)) +
    coord_cartesian(ylim = ylim7, clip = "off") +
    theme_void() + theme(plot.margin = margin(4, 6, 30, 2))

  panel_a <- wrap_elements(full = wrap_plots(p7a_left, p7a_mid, p7a_right, nrow = 1, widths = c(1.95, 2.35, 2.05))) +
    labs(tag = "A") +
    theme(plot.tag = element_text(face = "bold", size = 11, family = FONT), plot.tag.position = c(0.01, 0.99))

  # Panel B: 3-column aligned Threshold Invariance Plot
  p7b_df <- thr_tbl |>
    filter(is.finite(lo_thresh) | is.finite(hi_thresh)) |>
    slice_head(n = MAX_TRIALS) |>
    mutate(
      y         = rev(seq_len(n())),
      trial_lab = sprintf("%s (%s)", study, sub(paste0(" vs ", disp_lab[REF], "$"), "", contrast)),
      thr_lab   = ifelse(inside_ci, "Switch threshold inside 95% CI", "Switch threshold outside 95% CI"),
      switch_txt = ifelse(
        !is.na(hi_thresh) & (is.na(lo_thresh) | abs(hi_shift_te) <= abs(lo_shift_te)),
        sprintf("> %.3f \u2192 %s", hi_thresh, unname(disp_lab[hi_new_opt])),
        sprintf("< %.3f \u2192 %s", lo_thresh, unname(disp_lab[lo_new_opt]))
      )
    )

  xmin_b <- if (IS_RATIO) max(0.15, min(c(p7b_df$obs_lci, p7b_df$lo_thresh), na.rm = TRUE) * 0.85) else min(c(p7b_df$obs_lci, p7b_df$lo_thresh), na.rm = TRUE) * 1.1
  xmax_b <- if (IS_RATIO) min(5.0,  max(c(p7b_df$obs_uci, p7b_df$hi_thresh[p7b_df$hi_thresh < 4.5]), na.rm = TRUE) * 1.2) else max(c(p7b_df$obs_uci), na.rm = TRUE) * 1.2
  p7b_df <- p7b_df |>
    mutate(
      lo_inv = ifelse(is.na(lo_thresh), xmin_b, pmax(lo_thresh, xmin_b)),
      hi_inv = ifelse(is.na(hi_thresh), xmax_b, pmin(hi_thresh, xmax_b))
    )

  ny7b <- nrow(p7b_df)
  ylim7b <- c(0.35, ny7b + 1.15)
  hdr7b  <- ny7b + 0.72
  thr_levels <- c("Switch threshold inside 95% CI", "Switch threshold outside 95% CI")

  p7b_left <- ggplot(p7b_df, aes(0, y)) +
    geom_text(aes(label = trial_lab, fontface = ifelse(inside_ci, "bold", "plain")),
              hjust = 0, size = 2.55, family = FONT, colour = "#111827") +
    annotate("text", 0, hdr7b, label = "Trial (Contrast)", hjust = 0, fontface = "bold", size = 2.75, family = FONT) +
    scale_x_continuous(limits = c(0, 1), expand = c(0, 0)) +
    coord_cartesian(ylim = ylim7b, clip = "off") +
    theme_void() + theme(plot.margin = margin(6, 2, 30, 8))

  p7b_mid <- ggplot(p7b_df, aes(y = y)) +
    geom_segment(aes(x = lo_inv, xend = hi_inv, yend = y), linewidth = 4.5, colour = "#DBEAFE", lineend = "butt") +
    geom_segment(aes(x = obs_lci, xend = obs_uci, yend = y, colour = thr_lab), linewidth = 0.92, show.legend = FALSE) +
    geom_point(aes(x = obs_est, colour = thr_lab, shape = thr_lab), size = 2.2) +
    geom_point(data = filter(p7b_df, !is.na(lo_thresh) & lo_thresh >= xmin_b),
               aes(x = lo_thresh, y = y), shape = 124, size = 3.5, colour = RED, stroke = 1.2) +
    geom_point(data = filter(p7b_df, !is.na(hi_thresh) & hi_thresh <= xmax_b),
               aes(x = hi_thresh, y = y), shape = 124, size = 3.5, colour = RED, stroke = 1.2) +
    scale_colour_manual(values = setNames(c(RED, INK), thr_levels), breaks = thr_levels, name = NULL) +
    scale_shape_manual(values = setNames(c(16, 15), thr_levels), breaks = thr_levels, name = NULL) +
    { if (IS_RATIO) scale_x_log10(limits = c(xmin_b, xmax_b)) else scale_x_continuous(limits = c(xmin_b, xmax_b)) } +
    coord_cartesian(ylim = ylim7b, clip = "off") +
    annotate("text", xmin_b * (if (IS_RATIO) 1.03 else 0.98), hdr7b,
             label = sprintf("Invariant band (%s #1)", unname(disp_lab[opt_trt])),
             hjust = 0, size = 2.45, family = FONT, colour = TEAL, fontface = "bold") +
    labs(x = sprintf("Trial-level %s%s", OUTCOME, if (IS_RATIO) " (log scale)" else ""), y = NULL) +
    theme_classic(base_size = 8.1, base_family = FONT) +
    theme(axis.line.y = element_blank(), axis.ticks.y = element_blank(), axis.text.y = element_blank(),
          axis.title.x = element_text(size = 7.6, margin = margin(t = 4)),
          legend.position = "bottom", legend.text = element_text(size = 7.3),
          legend.margin = margin(t = -3), legend.key.width = unit(0.9, "lines"),
          plot.margin = margin(6, 4, 2, 4))

  p7b_right <- ggplot(p7b_df, aes(y = y)) +
    geom_text(aes(x = 0.00, label = switch_txt, colour = inside_ci, fontface = ifelse(inside_ci, "bold", "plain")),
              hjust = 0, size = 2.5, family = FONT) +
    scale_colour_manual(values = c(`TRUE` = RED, `FALSE` = INK), guide = "none") +
    annotate("text", 0.00, hdr7b, label = "Decision switch threshold", hjust = 0,
             fontface = "bold", size = 2.7, family = FONT, colour = "#111827") +
    scale_x_continuous(limits = c(0, 1.06), expand = c(0, 0)) +
    coord_cartesian(ylim = ylim7b, clip = "off") +
    theme_void() + theme(plot.margin = margin(6, 6, 30, 2))

  panel_b <- wrap_elements(full = wrap_plots(p7b_left, p7b_mid, p7b_right, nrow = 1, widths = c(1.95, 2.35, 2.05))) +
    labs(tag = "B") +
    theme(plot.tag = element_text(face = "bold", size = 11, family = FONT), plot.tag.position = c(0.01, 0.99))

  fig_h <- min(8.8, max(5.8, 0.34 * ny7 + 0.42 * ny7b + 2.2))
  fig <- (panel_a / panel_b) + plot_layout(heights = c(max(1.0, ny7 / max(ny7b, 1) * 0.72), 1.0))

  png_out <- sprintf("figures/nma_mid_threshold_%s.png", tag)
  pdf_out <- sprintf("figures/nma_mid_threshold_%s.pdf", tag)
  ragg::agg_png(png_out, width = 7.15, height = fig_h, units = "in", res = 300, background = "white")
  print(fig)
  dev.off()
  ggsave(pdf_out, fig, width = 7.15, height = fig_h, device = cairo_pdf, bg = "white")
  cat(sprintf("Saved %s and %s (7.15 x %.2f in)\n", png_out, pdf_out, fig_h))
}
