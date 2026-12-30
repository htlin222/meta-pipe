library(meta)
library(metafor)

# ---------------------------------------------------------------------------
# Publication bias assessment with funnel plots + asymmetry tests
#
# Why log scale? For ratio measures (HR, RR, OR), the funnel plot's confidence
# region is only symmetric on the log scale. On the natural scale, the shading
# is skewed, making visual assessment of asymmetry misleading.
#
# backtransf = FALSE  -> x-axis shows log(HR), log(RR), or log(OR)
# studlab = TRUE      -> label points with study names
#
# Test selection (references: ma-meta-analysis/references/methods.bib):
#   - SMD: the standard error of an SMD is a function of the SMD itself, so Egger's
#     regression on that standard error rejects too often even with no bias. The
#     test here regresses on sqrt(1/n1 + 1/n2) instead [pustejovsky2019; zwetsloot2017].
#   - Binary outcomes: Peters' test on the 2x2 counts. Egger's test on a log odds
#     ratio rejects too often because the estimate and its standard error are
#     correlated [peters2006; sterne2000]. Egger is printed for comparison only.
#   - Fewer than 10 studies: no test. Power is too low to tell chance from real
#     asymmetry [sterne2011], and a P value printed under a funnel plot is read as
#     if it meant something. The plot says "not tested" instead.
#   The counts and arm summaries come from 02_effect_sizes.R (bin_arms, cont_arms).
# ---------------------------------------------------------------------------

BIAS_K_MIN <- 10

# One line for the plot subtitle. `test` is NULL when the test was not run.
.bias_line <- function(label, test, k) {
  if (k < BIAS_K_MIN) {
    return(sprintf("%s not done: %d studies (fewer than %d; Sterne 2011)", label, k, BIAS_K_MIN))
  }
  if (is.null(test) || is.null(test$pval)) stop(label, " returned no result for ", k, " studies.")
  sprintf("%s: t = %.2f, p = %.3f", label, test$statistic, test$pval)
}
.run_bias <- function(model, method) {
  if (model$k < BIAS_K_MIN) return(NULL)
  metabias(model, method.bias = method, k.min = BIAS_K_MIN)
}

# --- Continuous outcomes (SMD, MD) ---
if (exists("cont_model")) {
  n_cont <- cont_model$k
  if (cont_model$sm == "SMD") {
    if (!exists("cont_arms")) stop("cont_arms not found: run 02_effect_sizes.R first.")
    cont_raw <- with(cont_arms, metacont(n1i, m1i, sd1i, n2i, m2i, sd2i, studlab = study, sm = "SMD"))
    cont_bias <- .run_bias(cont_raw, "Pustejovsky")
    cont_label <- "Pustejovsky-Rodgers test"
  } else {
    cont_bias <- .run_bias(cont_model, "linreg")
    cont_label <- "Egger's test"
  }

  # Funnel plot (continuous outcomes are already on linear scale, no log needed)
  png("figures/funnel_continuous_bias.png",
      width = 7, height = 6, units = "in", res = 300)
  funnel(cont_model,
         studlab = TRUE, cex.studlab = 0.8,
         xlab = cont_model$sm,
         col = "navy", pch = 16)
  title(sub = .bias_line(cont_label, cont_bias, n_cont),
        cex.sub = 0.9, col.sub = "gray40")
  dev.off()

  # Contour-enhanced funnel
  png("figures/funnel_continuous_contour.png",
      width = 7, height = 6, units = "in", res = 300)
  funnel(cont_model,
         contour.levels = c(0.90, 0.95, 0.99),
         col.contour = c("gray90", "gray75", "gray60"),
         studlab = TRUE, cex.studlab = 0.8,
         xlab = cont_model$sm,
         col = "navy", pch = 16)
  legend("topright",
         c("p > 0.10", "0.05 < p < 0.10", "0.01 < p < 0.05", "p < 0.01"),
         fill = c("white", "gray90", "gray75", "gray60"),
         bty = "n", cex = 0.7)
  dev.off()
}

# --- Binary / ratio outcomes (RR, OR, HR) ---
if (exists("bin_model")) {
  n_bin <- bin_model$k

  if (!exists("bin_arms")) stop("bin_arms not found: run 02_effect_sizes.R first.")
  # Peters' test needs the 2x2 counts; bin_model (metagen) only has estimates.
  bin_raw <- with(bin_arms, metabin(ai, n1i, ci, n2i, studlab = study, sm = "OR"))
  bin_peters <- .run_bias(bin_raw, "peters")
  bin_egger  <- .run_bias(bin_model, "linreg")   # comparison only
  sub_text <- .bias_line("Peters' test", bin_peters, n_bin)
  if (n_bin >= BIAS_K_MIN) {
    sub_text <- paste0(sub_text, "  |  ", .bias_line("Egger's test (comparison)", bin_egger, n_bin))
  }

  png("figures/funnel_binary_bias.png",
      width = 7, height = 6, units = "in", res = 300)
  funnel(bin_model, backtransf = FALSE,
         studlab = TRUE, cex.studlab = 0.8,
         xlab = paste0("Log ", bin_model$sm),
         col = "navy", pch = 16)
  title(sub = sub_text, cex.sub = 0.9, col.sub = "gray40")
  dev.off()

  # Contour-enhanced funnel on log scale
  png("figures/funnel_binary_contour.png",
      width = 7, height = 6, units = "in", res = 300)
  funnel(bin_model, backtransf = FALSE,
         contour.levels = c(0.90, 0.95, 0.99),
         col.contour = c("gray90", "gray75", "gray60"),
         studlab = TRUE, cex.studlab = 0.8,
         xlab = paste0("Log ", bin_model$sm),
         col = "navy", pch = 16)
  legend("topright",
         c("p > 0.10", "0.05 < p < 0.10", "0.01 < p < 0.05", "p < 0.01"),
         fill = c("white", "gray90", "gray75", "gray60"),
         bty = "n", cex = 0.7)
  dev.off()
}

# --- metafor models ---
if (exists("cont_rma")) {
  cont_regtest <- regtest(cont_rma, model = "rma")
}
