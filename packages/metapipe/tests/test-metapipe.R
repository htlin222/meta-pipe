# Package tests (run by R CMD check, or: Rscript tests/test-metapipe.R with metapipe installed).
# Parity with the pipeline's own scripts is checked by tooling/python/tests/test_metapipe.py.
suppressMessages(library(metapipe))
ok <- 0; fail <- 0
check <- function(name, expr) {
  r <- tryCatch(isTRUE(expr), error = function(e) { message("  error: ", conditionMessage(e)); FALSE })
  if (r) { ok <<- ok + 1; cat("PASS ", name, "\n") } else { fail <<- fail + 1; cat("FAIL ", name, "\n") }
}
td <- file.path(tempdir(), "metapipe_test")

# frequentist engine (nmakit)
b <- suppressWarnings(mp_nma(mp_example("binary"), small_values = "undesirable", outdir = file.path(td, "bin"),
                             formats = "png", dpi = 150, nsim = 2000, verbose = FALSE))
check("nma: OR default", b$fit$net$sm == "OR")
check("nma: reference auto = No contact", b$fit$net$reference.group == "No contact")
check("nma: higher-is-better ranks counselling top", b$fit$rank$table$treatment[1] == "Group counselling")
check("nma: P-score matches netrank", abs(b$fit$rank$table$Pscore[1] -
  max(netmeta::netrank(b$fit$net, small.values = "undesirable")$ranking.random)) < 1e-8)
check("nma: all figures pass QC", all(b$figures$qc$pass))
check("nma: report written", file.exists(file.path(td, "bin", "report.md")))

# Bayesian engine (chains just long enough to converge: these test behaviour, not the published numbers)
if (all(vapply(c("gemtc", "rjags", "coda", "readr"), requireNamespace, logical(1), quietly = TRUE))) {
  fast <- function(...) suppressMessages(mp_bayes_nma(mp_example("tdxd_pcr"), n_adapt = 1000, n_iter = 20000,
                                                      nodesplit_iter = 1000, ...))
  x1 <- fast(); x2 <- fast(); xs <- fast(parallel = FALSE)
  check("bayes: same seed -> identical tables", identical(x1$or_vs_ref, x2$or_vs_ref) && identical(x1$league, x2$league))
  check("bayes: parallel chains == serial chains", isTRUE(all.equal(x1$or_vs_ref, xs$or_vs_ref, tolerance = 1e-10)) &&
          identical(x1$league, xs$league))
  check("bayes: one row per non-reference treatment", nrow(x1$or_vs_ref) == nrow(x1$sucra) - 1)
  check("bayes: SUCRA within [0, 1]", all(x1$sucra$SUCRA >= 0 & x1$sucra$SUCRA <= 1))
  check("bayes: node-splitting ran", !is.null(x1$nodesplit))
  check("bayes: node-splitting status recorded", identical(x1$nodesplit_status$status, "done"))
  check("bayes: fitted prior recorded", identical(x1$settings$prior_distribution, "std.dev ~ dunif(0, 2)"))
  check("bayes: unknown prior name -> error", inherits(tryCatch(mp_bayes_nma(mp_example("tdxd_pcr"), prior = "hn50"), error = identity), "error"))
  x3 <- fast(seed = 7)
  check("bayes: another seed -> other draws", !identical(x1$or_vs_ref$OR, x3$or_vs_ref$OR))
  check("bayes: gemtc's mtc.run restored", identical(get("mtc.run", asNamespace("gemtc")), metapipe:::.mtc_run_orig()))
  check("bayes: rjags tracer removed", !inherits(get("jags.model", asNamespace("rjags")), "functionWithTrace"))
  f <- mp_write(x1, file.path(td, "bayes"), "t")
  check("bayes: tables written", all(file.exists(f)))
  run <- utils::read.csv(file.path(td, "bayes", "tables", "bayes_run_t.csv"))
  check("bayes: run record written", identical(run$value[run$field == "reference"], x1$reference) &&
          identical(readRDS(file.path(td, "bayes", "bayes_fit_t.rds"))$meta$nodesplit, "done"))
  if (requireNamespace("patchwork", quietly = TRUE)) {
    g <- mp_bayes_figures(x1, file.path(td, "bayes"), "t")
    check("bayes: 4 figures x 2 formats", length(g) == 8)
  }
  # a fit that has not converged returns no estimates and writes no result table
  xn <- suppressWarnings(suppressMessages(mp_bayes_nma(mp_example("tdxd_pcr"), n_adapt = 20, n_iter = 40, thin = 1, nodesplit = FALSE)))
  check("bayes: converged fit says so", isTRUE(x1$convergence$ok) && identical(x1$convergence$status, "converged"))
  check("bayes: short chains -> NOT CONVERGED, no estimates", identical(xn$convergence$status, "NOT CONVERGED") &&
          is.null(xn$or_vs_ref) && is.null(xn$sucra) && is.null(xn$league) && identical(xn$nodesplit_status$status, "not_run"))
  wn <- tryCatch(mp_write(xn, file.path(td, "bayes_nc"), "t"), error = identity)
  check("bayes: mp_write stops on a fit that did not converge", inherits(wn, "error") && grepl("did not converge", conditionMessage(wn)))
  check("bayes: ... and leaves diagnostics but no result table",
        file.exists(file.path(td, "bayes_nc", "tables", "bayes_diagnostics_t.csv")) &&
          !file.exists(file.path(td, "bayes_nc", "tables", "bayes_or_vs_ref_t.csv")) &&
          grepl("^NOT CONVERGED", readLines(file.path(td, "bayes_nc", "bayes_summary_t.txt"))[1]))
  check("bayes: no figures from a fit that did not converge",
        inherits(tryCatch(mp_bayes_figures(xn, file.path(td, "bayes_nc"), "t"), error = identity), "error"))
  check("bayes: bad columns -> clear error", inherits(tryCatch(mp_bayes_nma(data.frame(a = 1)), error = identity), "error"))
} else cat("SKIP bayes tests (gemtc/rjags/coda/readr not installed)\n")

cat(sprintf("\n%d passed, %d failed\n", ok, fail))
if (fail > 0) quit(status = 1)
