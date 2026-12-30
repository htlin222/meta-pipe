# =============================================================================
# 11_dose_response.R — Dose-response meta-analysis (linear and restricted cubic spline)
# =============================================================================
# Greenland-Longnecker covariance + one-stage random-effects model (Crippa,
# Discacciati, Bottai, Spiegelman, Orsini, Stat Methods Med Res 2019,
# doi:10.1177/0962280218773122) as the primary analysis, because it keeps
# studies that report only two exposure levels; the classic two-stage model
# (Orsini 2012) is the sensitivity analysis. Both via dosresmeta
# (Crippa & Orsini, J Stat Softw 2016, doi:10.18637/jss.v072.c01).
#
# Models: linear trend; restricted cubic spline with 3 knots at the 10th,
# 50th and 90th percentiles of the pooled dose distribution (Harrell). Wald
# test of the non-linear spline term. Predicted RR at chosen doses vs the
# reference dose, with 95% CI and the curve plot.
#
# Input CSV (one row per exposure level, reference level first in each study,
# logrr = 0 and se empty there):
#   id, author, type (cc = case-control, ci = cumulative incidence, ir = incidence rate),
#   dose, cases, n (persons, or person-time for ir), logrr, se
#   (instead of se: lb, ub = 95% CI on the RR scale)
# Usage (from 06_analysis/):
#   Rscript 11_dose_response.R [infile] [tag]
#   defaults: ../05_extraction/dose_response_input.csv main
# Configuration (environment variables):
#   DR_DOSE_LABEL   x-axis label, e.g. "Total fluid intake (L/day)" (default "Dose")
#   DR_REF          reference dose for predictions (default: smallest dose)
#   DR_DOSES        comma-separated doses to tabulate (default: quartiles of the dose range)
#   DR_OUTCOME      outcome label (default "outcome")
#   DR_KNOTS        comma-separated knot percentiles (default 0.10,0.50,0.90)
#   DR_MAXITER      iteration limit of the REML fit (default 5000)
# Outputs: tables/dose_response_<tag>.csv, figures/dose_response_<tag>.png,
#          dose_response_<tag>.md, manuscript_snippets/dose_response_<tag>_{methods,results}.md
# =============================================================================
suppressPackageStartupMessages({ library(dosresmeta); library(ggplot2) })
env <- function(k, d) { v <- Sys.getenv(k); if (nzchar(v)) v else d }
args   <- commandArgs(trailingOnly = TRUE)
infile <- if (length(args) >= 1) args[1] else "../05_extraction/dose_response_input.csv"
tag    <- if (length(args) >= 2) args[2] else "main"
XLAB   <- env("DR_DOSE_LABEL", "Dose"); OUTC <- env("DR_OUTCOME", "outcome")
for (dd in c("tables", "figures", "manuscript_snippets")) dir.create(dd, showWarnings = FALSE)

d <- read.csv(infile)
.mp <- Sys.getenv("MP_RECORD_INPUTS", "../../../tooling/r/mp_record_inputs.R")  # A06.1 staleness record
if (file.exists(.mp)) source(.mp) else mp_record_inputs <- function(...) warning(
  "mp_record_inputs.R not found (set MP_RECORD_INPUTS): inputs not recorded, stage assertion A06.1 will fail")
mp_record_inputs(infile, run = tag)
stopifnot(all(c("id", "type", "dose", "cases", "n", "logrr") %in% names(d)))
if (!"se" %in% names(d)) {
  stopifnot(all(c("lb", "ub") %in% names(d)))
  d$se <- (log(d$ub) - log(d$lb)) / (2 * qnorm(0.975))
}
d <- d[order(d$id, d$dose), ]
k_st <- length(unique(d$id))

# restricted cubic spline basis (Harrell), first column = dose
rcs3 <- function(x, knots) {
  k <- knots; nk <- length(k); norm <- (k[nk] - k[1])^2
  pp <- function(u) pmax(u, 0)^3
  basis <- sapply(seq_len(nk - 2), function(j)
    (pp(x - k[j]) - pp(x - k[nk - 1]) * (k[nk] - k[j]) / (k[nk] - k[nk - 1]) +
       pp(x - k[nk]) * (k[nk - 1] - k[j]) / (k[nk] - k[nk - 1])) / norm)
  cbind(x, basis)
}
probs <- as.numeric(strsplit(env("DR_KNOTS", "0.10,0.50,0.90"), ",")[[1]])
knots <- unname(quantile(d$dose, probs))
assign("knots", knots, envir = globalenv())
sp <- function(x) rcs3(x, knots)

# A fit counts only when it converged. dosresmeta stops after 100 iterations by default and
# returns the estimates it has reached with `converged = FALSE` and a warning: the one-stage
# spline model did not converge on the package's own example data (alcohol_cvd, 6 studies),
# and this script reported it as the primary result. The limit is now DR_MAXITER (5000); a
# fit that still has not converged is treated like one that failed, and is named in the
# report. Each model is labelled with the procedure that produced it: the label used to come
# from the spline fit alone, so a one-stage linear trend next to a two-stage spline was
# called "two-stage", and the Methods paragraph said "one-stage" whatever was fitted.
MAXITER <- as.integer(env("DR_MAXITER", "5000"))
if (is.na(MAXITER) || MAXITER < 1) stop("DR_MAXITER must be a positive whole number.")
PROC_NAME <- c("1stage" = "one-stage", "2stage" = "two-stage")
fit_problems <- character(0)
fit <- function(formula, proc) {
  what <- sprintf("%s, %s", if (grepl("sp(", deparse(formula), fixed = TRUE)) "spline" else "linear", PROC_NAME[[proc]])
  m <- tryCatch(
    withCallingHandlers(
      dosresmeta(formula = formula, id = id, type = type, se = se, cases = cases, n = n,
                 data = d, proc = proc, method = "reml", control = list(maxiter = MAXITER)),
      # the convergence warning is replaced by the check below; Nelder-Mead in one dimension is dosresmeta's own choice
      warning = function(w) if (grepl("convergence not reached|Nelder-Mead", conditionMessage(w))) invokeRestart("muffleWarning")),
    error = function(e) conditionMessage(e))
  problem <- if (is.character(m)) paste("failed:", m) else if (!isTRUE(m$converged))
    sprintf("did not converge in %d iterations", MAXITER)
  if (is.null(problem)) return(m)
  fit_problems <<- c(fit_problems, sprintf("%s model %s", what, problem))
  message(fit_problems[length(fit_problems)], if (!is.character(m)) " (raise DR_MAXITER)")
  NULL
}
lin1 <- fit(logrr ~ dose, "1stage"); spl1 <- fit(logrr ~ sp(dose), "1stage")
lin2 <- fit(logrr ~ dose, "2stage"); spl2 <- fit(logrr ~ sp(dose), "2stage")
primary_spl <- if (!is.null(spl1)) spl1 else spl2
primary_lin <- if (!is.null(lin1)) lin1 else lin2
if (is.null(primary_spl) || is.null(primary_lin)) {
  stop("No dose-response result written: no ", if (is.null(primary_lin)) "linear" else "spline",
       " model could be fitted. ", paste(fit_problems, collapse = "; "))
}
proc_spl <- if (!is.null(spl1)) "one-stage" else "two-stage"
proc_lin <- if (!is.null(lin1)) "one-stage" else "two-stage"

wald <- waldtest(b = coef(primary_spl), Sigma = vcov(primary_spl), Terms = 2:length(coef(primary_spl)))
p_nonlin <- unname(wald$chitest["P"])

REF   <- as.numeric(env("DR_REF", min(d$dose)))
grid  <- data.frame(dose = seq(min(d$dose), max(d$dose), length.out = 200))
pred_curve <- function(m, newd, lin = FALSE) {
  X <- if (lin) cbind(newd$dose - REF) else sp(newd$dose) - matrix(sp(REF), nrow(newd), length(coef(m)), byrow = TRUE)
  est <- drop(X %*% coef(m)); se <- sqrt(rowSums((X %*% vcov(m)) * X))
  data.frame(dose = newd$dose, rr = exp(est), lo = exp(est - 1.96 * se), hi = exp(est + 1.96 * se))
}
cs <- pred_curve(primary_spl, grid); cl <- pred_curve(primary_lin, grid, lin = TRUE)
doses <- if (nzchar(Sys.getenv("DR_DOSES"))) as.numeric(strsplit(Sys.getenv("DR_DOSES"), ",")[[1]]) else
  signif(unname(quantile(d$dose, c(0.25, 0.5, 0.75, 0.95))), 3)
tab <- rbind(cbind(model = sprintf("Spline (%s)", proc_spl), pred_curve(primary_spl, data.frame(dose = doses))),
             cbind(model = sprintf("Linear (%s)", proc_lin), pred_curve(primary_lin, data.frame(dose = doses), lin = TRUE)))
if (!is.null(spl2) && proc_spl == "one-stage")
  tab <- rbind(tab, cbind(model = "Spline (two-stage, sensitivity)", pred_curve(spl2, data.frame(dose = doses))))
tab$reference_dose <- REF
write.csv(tab, file.path("tables", paste0("dose_response_", tag, ".csv")), row.names = FALSE)

slope <- coef(primary_lin)[1]; slope_se <- sqrt(vcov(primary_lin)[1, 1])
het <- if (is.null(lin2)) NULL else tryCatch(summary(lin2)$qstat, error = function(e) NULL)
i2 <- if (!is.null(het) && length(het$Q)) max(0, (het$Q[1] - het$df[1]) / het$Q[1]) * 100 else NA

g <- ggplot() +
  geom_hline(yintercept = 1, colour = "grey50") +
  geom_ribbon(data = cs, aes(dose, ymin = lo, ymax = hi), fill = "grey85") +
  geom_line(data = cs, aes(dose, rr), linewidth = 0.8) +
  geom_line(data = cl, aes(dose, rr), linetype = 2) +
  geom_rug(data = d, aes(x = dose), sides = "b", alpha = 0.4) +
  geom_vline(xintercept = knots, linetype = 3, colour = "grey60") +
  scale_y_log10() +
  labs(x = XLAB, y = sprintf("Relative risk of %s (log scale)", OUTC),
       title = sprintf("Dose-response: %d studies, reference dose %s", k_st, format(REF)),
       subtitle = sprintf("Solid: restricted cubic spline (%s, knots at %s); dashed: linear (%s). P non-linearity = %s",
                          proc_spl, paste(signif(knots, 3), collapse = ", "), proc_lin, format.pval(p_nonlin, digits = 2))) +
  theme_minimal(base_size = 9) + theme(plot.title.position = "plot")
ggsave(file.path("figures", paste0("dose_response_", tag, ".png")), g, width = 7.2, height = 4.6, dpi = 300, bg = "white")

f2 <- function(x) formatC(x, format = "f", digits = 2)
md <- c(sprintf("# Dose-response (%s)", tag), "",
        sprintf("- Studies: %d; spline model: %s, linear model: %s; REML", k_st, proc_spl, proc_lin),
        if (length(fit_problems)) sprintf("- NOT FITTED: %s", fit_problems),
        sprintf("- Linear trend: RR per 1-unit increase %s (95%% CI %s to %s); I2 (two-stage) %s",
                f2(exp(slope)), f2(exp(slope - 1.96 * slope_se)), f2(exp(slope + 1.96 * slope_se)),
                if (is.na(i2)) "NA" else sprintf("%.0f%%", i2)),
        sprintf("- Non-linearity (Wald test of spline term): P = %s", format.pval(p_nonlin, digits = 2)), "",
        "| Model | Dose | RR | 95% CI |", "|---|---|---|---|",
        sprintf("| %s | %s | %s | %s to %s |", tab$model, signif(tab$dose, 3), f2(tab$rr), f2(tab$lo), f2(tab$hi)))
writeLines(md, paste0("dose_response_", tag, ".md"))

writeLines(paste0(
  "We performed a dose-response meta-analysis using the Greenland-Longnecker method to account for the correlation of ",
  "estimates sharing a reference group. ",
  if (proc_spl == "one-stage" && proc_lin == "one-stage") paste0(
    "The primary model was a one-stage random-effects model (Crippa 2019), which retains studies with only two exposure categories",
    if (!is.null(spl2)) "; the two-stage model was a sensitivity analysis. " else ". ")
  else sprintf(paste0("The planned primary model was a one-stage random-effects model (Crippa 2019); because it could not be fitted for ",
                      "every model (%s), the linear trend is from a %s and the spline from a %s random-effects model. "),
               paste(fit_problems, collapse = "; "), proc_lin, proc_spl),
  "We modelled a linear trend and ",
  sprintf("a restricted cubic spline with three knots at the %s percentiles of the dose distribution, ", paste0(100 * probs, "th", collapse = ", ")),
  "and tested non-linearity with a Wald test of the spline term. A dose-response gradient was considered for rating up ",
  "certainty only for observational evidence without serious risk of bias and only when the gradient was not explained by confounding (GRADE guidance 38)."),
  file.path("manuscript_snippets", paste0("dose_response_", tag, "_methods.md")))
mid <- tab[tab$model == sprintf("Spline (%s)", proc_spl), ]
writeLines(paste0(
  sprintf("Across %d studies, each 1-unit increase in %s was associated with an RR of %s (95%% CI %s to %s) for %s. ",
          k_st, tolower(XLAB), f2(exp(slope)), f2(exp(slope - 1.96 * slope_se)), f2(exp(slope + 1.96 * slope_se)), OUTC),
  sprintf("There was %s of non-linearity (P = %s). ", if (p_nonlin < 0.05) "evidence" else "no evidence", format.pval(p_nonlin, digits = 2)),
  sprintf("Compared with %s, the spline model gave RRs of %s.", format(REF),
          paste(sprintf("%s (95%% CI %s to %s) at %s", f2(mid$rr), f2(mid$lo), f2(mid$hi), signif(mid$dose, 3)), collapse = "; "))),
  file.path("manuscript_snippets", paste0("dose_response_", tag, "_results.md")))
cat(paste(md, collapse = "\n"), "\n")
