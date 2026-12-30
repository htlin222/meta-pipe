# Arm-level Bayesian NMA for a binary outcome (gemtc + JAGS), as a function.
# Port of ma-network-meta-analysis/assets/r/nma_15_bayes_armlevel.R: the same model, priors,
# seeds and RNG order, so mp_bayes_nma() + mp_write() give the same tables as the script
# (tests/test-bayes.R and tooling/python/tests/test_metapipe.py compare them).

.mp_env <- new.env(parent = emptyenv())

.need <- function(pkgs) {
  miss <- pkgs[!vapply(pkgs, requireNamespace, logical(1), quietly = TRUE)]
  if (length(miss)) stop("Install ", paste(miss, collapse = ", "),
                         " (Rscript tooling/setup/r_deps.R --groups nma)", call. = FALSE)
}

# rjags seeds each chain from the clock unless the inits carry .RNG.seed. While expr runs, every
# chain without one gets a seed drawn from R's RNG, so set.seed() fixes every fit (as in the
# script, which installs the same tracer for its whole run). Removed afterwards.
.with_seeded_jags <- function(expr) {
  suppressMessages(trace("jags.model", where = asNamespace("rjags"), print = FALSE, tracer = quote({
    nc <- if (is.numeric(n.chains)) n.chains else 1L
    base_inits <- if (is.function(inits)) lapply(seq_len(nc), function(i) inits())
                  else if (is.list(inits) && length(inits) && is.list(inits[[1]])) inits
                  else if (is.list(inits) && length(inits)) rep(list(inits), nc) else rep(list(list()), nc)
    inits <- lapply(seq_len(nc), function(i) {
      x <- base_inits[[i]]
      if (is.null(x[[".RNG.seed"]])) {
        x[[".RNG.name"]] <- "base::Mersenne-Twister"
        x[[".RNG.seed"]] <- sample.int(.Machine$integer.max, 1)
      }
      x
    })
  })))
  on.exit(suppressMessages(untrace("jags.model", where = asNamespace("rjags"))), add = TRUE)
  expr
}

.read_labels <- function(labels, trts) {
  lab <- stats::setNames(trts, trts)
  if (is.null(labels)) return(lab)
  if (is.character(labels) && length(labels) == 1 && is.null(names(labels))) {
    if (!file.exists(labels)) return(lab)
    L <- utils::read.csv(labels, stringsAsFactors = FALSE)
    labels <- stats::setNames(L$label, L$treatment)
  }
  hit <- names(labels) %in% trts
  lab[names(labels)[hit]] <- labels[hit]
  lab
}

# The heterogeneity prior as the fitted model holds it, in JAGS notation
.hy_text <- function(h) sprintf("%s ~ %s(%s)%s", h$type, h$distr, paste(format(unlist(h$args)), collapse = ", "),
                                if (h$distr %in% c("dhnorm", "dnorm", "dlnorm")) " [2nd argument is a precision]" else "")

.gemtc_id_map <- function(trts) {
  trts <- unique(as.character(trts))
  if (!any(!grepl("^[A-Za-z0-9_]+$", trts))) {
    return(list(to_safe = stats::setNames(trts, trts), to_orig = stats::setNames(trts, trts), changed = FALSE))
  }
  used <- character(0); safe <- character(length(trts))
  for (i in seq_along(trts)) {
    s <- gsub("^_+|_+$", "", gsub("[^A-Za-z0-9_]+", "_", trts[i]))
    if (!nzchar(s)) s <- "T"
    cand <- s; k <- 2L
    while (cand %in% used) { cand <- paste0(s, "_", k); k <- k + 1L }
    used <- c(used, cand); safe[i] <- cand
  }
  list(to_safe = stats::setNames(safe, trts), to_orig = stats::setNames(trts, safe), changed = TRUE)
}

#' Bayesian arm-level network meta-analysis of a binary outcome
#'
#' Binomial likelihood, logit link, 4 chains run in parallel (identical draws to a serial run).
#' @param data CSV path or data frame with columns study, treatment, event, n.
#' @param reference reference node (default: most connected node).
#' @param small_values "undesirable" (higher event rate is better, e.g. pCR) or "desirable".
#' @param model "random" or "fixed". @param prior heterogeneity prior: "unif2" (sd ~ U(0, 2)) or "hn05" (half-normal(0, 0.5)).
#' @param labels named vector c(id = "display name") or a CSV with columns treatment,label.
#' @param nodesplit run node-splitting (random-effects only). @param parallel run chains in parallel.
#' @return an object of class mp_bayes: or_vs_ref, sucra, league, nodesplit, nodesplit_status
#'   (done, not_applicable, failed, not_requested or not_run), convergence, summary_text, fit, network.
#'   Convergence needs R-hat < 1.05 and an effective sample size of at least 400 for every
#'   parameter (pipeline settings). A fit that misses them is returned for diagnosis with a
#'   warning, with or_vs_ref, sucra and league set to NULL; mp_write() then writes the diagnostic
#'   files only and stops, and mp_bayes_figures() stops.
mp_bayes_nma <- function(data, reference = NULL, small_values = c("undesirable", "desirable"),
                         model = c("random", "fixed"), prior = c("unif2", "hn05"), labels = NULL,
                         outcome = "event", seed = 20260101L, n_adapt = 5000, n_iter = 50000, thin = 10,
                         nodesplit = TRUE, nodesplit_iter = 30000, parallel = TRUE, n_chain = 4) {
  .need(c("gemtc", "rjags", "coda"))
  small_values <- match.arg(small_values); model <- match.arg(model); prior <- match.arg(prior)
  data_label <- if (is.character(data)) data else "data frame"
  .with_seeded_jags({
    set.seed(as.integer(seed))
    d <- if (is.character(data)) utils::read.csv(data, stringsAsFactors = FALSE, check.names = FALSE) else as.data.frame(data)
    miss <- setdiff(c("study", "treatment", "event", "n"), names(d))
    if (length(miss)) stop("data needs columns study, treatment, event, n; missing: ", paste(miss, collapse = ", "), call. = FALSE)
    if (!nrow(d) || anyNA(d[c("study", "treatment", "event", "n")]) ||
        any(!nzchar(trimws(d$study))) || any(!nzchar(trimws(d$treatment))) ||
        anyDuplicated(d[c("study", "treatment")])) {
      stop("Each study/treatment arm must be present and unique. Resolve duplicate nodes before fitting.")
    }
    if (!is.numeric(d$event) || !is.numeric(d$n) || any(!is.finite(c(d$event, d$n))) ||
        any(d$event < 0 | d$n <= 0 | d$event > d$n | d$event %% 1 != 0 | d$n %% 1 != 0)) {
      stop("Arm counts must be finite integers with 0 <= event <= n and n > 0.")
    }
    id_map <- .gemtc_id_map(d$treatment)
    dat <- data.frame(study = d$study, treatment = unname(id_map$to_safe[as.character(d$treatment)]),
                      responders = d$event, sampleSize = d$n)
    net <- gemtc::mtc.network(data.ab = dat)
    trts_safe <- as.character(net$treatments$id)
    trts <- unname(id_map$to_orig[trts_safe])
    ref <- reference %||% names(sort(table(as.character(d$treatment)), decreasing = TRUE))[1]
    if (!ref %in% trts) stop("reference '", ref, "' is not a treatment in the network", call. = FALSE)
    ref_safe <- unname(id_map$to_safe[ref])
    lab <- .read_labels(labels, trts)
    dirn <- if (small_values == "desirable") -1 else 1
    # as in the script: uniform [dias2013] or half-normal [rover2021] prior on the SD; dhnorm takes a precision
    hy <- switch(prior, hn05 = gemtc::mtc.hy.prior("std.dev", "dhnorm", 0, 4),
                 unif2 = gemtc::mtc.hy.prior("std.dev", "dunif", 0, 2))
    mod <- if (model == "fixed") {
      gemtc::mtc.model(net, likelihood = "binom", link = "logit", linearModel = "fixed", n.chain = n_chain)
    } else {
      gemtc::mtc.model(net, likelihood = "binom", link = "logit", linearModel = "random",
                       n.chain = n_chain, hy.prior = hy)
    }
    res <- mtc_run_par(mod, n.adapt = n_adapt, n.iter = n_iter, thin = thin, parallel = parallel)

    # As in the script: R-hat [brooks1998] and effective sample size [vehtari2021] for every
    # monitored parameter; the cut-offs 1.05 and 400 are pipeline settings. A fit that misses
    # them yields no estimates (it used to be a warning, with every table filled in).
    gd <- coda::gelman.diag(res$samples, autoburnin = FALSE)
    rhat <- gd$psrf[, 1]
    ess  <- unname(coda::effectiveSize(res$samples)[rownames(gd$psrf)])
    conv_ok <- all(is.finite(rhat) & rhat < 1.05) && all(is.finite(ess) & ess >= 400)
    conv_text <- sprintf("max R-hat %.3f, min effective sample size %.0f; needed: R-hat < %g and effective sample size >= %g for every parameter",
                         max(rhat, na.rm = TRUE), min(ess, na.rm = TRUE), 1.05, 400)
    conv <- if (conv_ok) "converged" else "NOT CONVERGED"
    if (!conv_ok) warning("MCMC did not converge (", conv_text, "). No estimates are returned: increase n_iter / n_adapt.", call. = FALSE)

    if (res$model$linearModel != model) stop("fitted model is ", res$model$linearModel, ", asked for ", model)
    hy_text <- if (model == "fixed") "none (fixed effect)" else .hy_text(res$model$hy.prior)
    summary_text <- utils::capture.output({
      if (!conv_ok) cat("NOT CONVERGED (", conv_text, ").\nThe posterior summary below is kept for diagnosis only. ",
                        "No results are reported from this run: rerun with a larger NMA_ITER / NMA_ADAPT.\n\n", sep = "")
      cat("Model:", model, " Heterogeneity prior:", if (model == "fixed") "none" else prior, "\n")
      cat("Prior distribution:", hy_text, "\n")
      cat("Data:", data_label, "\nStudies:", length(unique(dat$study)), " Arms:", nrow(dat),
          " Patients:", sum(dat$sampleSize), "\nReference:", ref, "\nSmall values:", small_values,
          "\nConvergence:", conv, paste0("(", conv_text, ")"), "\n\n")
      print(summary(res))
      cat("\nGelman-Rubin PSRF (multivariate):", gd$mpsrf, "\n")
      print(gd)
      cat("\nEffective sample sizes:\n"); print(coda::effectiveSize(res$samples))
      cat("\nResidual deviance (compare Dbar with the number of arms):\n")
      print(res$deviance[c("Dbar", "pD", "DIC")])
    })

    fx <- rk <- M <- nss <- NULL
    ns <- list(status = "not_run", detail = "the model did not converge")
    if (conv_ok) {
    s <- summary(gemtc::relative.effect(res, t1 = ref_safe, preserve.extra = FALSE))$summaries$quantiles
    pref <- paste0("d.", ref_safe, ".")
    fx <- data.frame(param = rownames(s), lo = s[, "2.5%"], md = s[, "50%"], hi = s[, "97.5%"])
    fx <- fx[startsWith(fx$param, pref), ]
    fx$treatment <- unname(id_map$to_orig[substring(fx$param, nchar(pref) + 1L)])
    fx$OR <- exp(fx$md); fx$OR_lo <- exp(fx$lo); fx$OR_hi <- exp(fx$hi)

    rp <- gemtc::rank.probability(res, preferredDirection = dirn)
    sucra <- apply(rp, 1, function(p) { k <- length(p); sum(cumsum(p)[-k]) / (k - 1) })
    rk <- data.frame(treatment = unname(id_map$to_orig[rownames(rp)]), SUCRA = round(sucra, 3), P_best = round(rp[, 1], 3))
    rk <- rk[order(rk$SUCRA, decreasing = TRUE), ]; rownames(rk) <- NULL
    fx <- cbind(fx, rk[match(fx$treatment, rk$treatment), c("SUCRA", "P_best")])
    fx <- fx[order(fx$OR, decreasing = TRUE), c("treatment", "OR", "OR_lo", "OR_hi", "SUCRA", "P_best")]
    rownames(fx) <- NULL

    M <- matrix("", length(trts), length(trts), dimnames = list(lab[trts], lab[trts]))
    for (i in trts) for (j in trts) {
      M[lab[i], lab[j]] <- if (i == j) lab[i] else {
        q <- stats::quantile(exp(as.matrix(gemtc::relative.effect(res, t1 = unname(id_map$to_safe[j]), t2 = unname(id_map$to_safe[i]))$samples)[, 1]), c(.5, .025, .975))
        sprintf("%.2f (%.2f to %.2f)", q[1], q[2], q[3])
      }
    }

    # Node-splitting: "nothing to split" [vanvalkenhoef2016], "failed" and "done" are told apart
    # and recorded (as in the script); a failure is a warning here, since the fit is still returned.
    nss <- NULL
    ns <- list(status = "not_requested", detail = "node-splitting runs for the main random-effects model only")
    if (nodesplit && model == "random") {
      ns_comp <- gemtc::mtc.nodesplit.comparisons(net)
      if (!nrow(ns_comp)) {
        ns <- list(status = "not_applicable", detail = "no comparison has both direct and independent indirect evidence")
      } else {
        set.seed(as.integer(seed) + 1L)   # its own seed: node-splitting does not depend on what ran before
        nsr <- tryCatch(with_parallel_chains(
          gemtc::mtc.nodesplit(net, likelihood = "binom", link = "logit", linearModel = "random",
                               n.adapt = n_adapt, n.iter = nodesplit_iter, thin = thin, hy.prior = hy),
          parallel = parallel), error = function(e) e)
        # Each node-split model is held to the convergence criteria of the main model (as in the script)
        ns_conv <- if (inherits(nsr, "error")) NULL else vapply(nsr, function(r) tryCatch({
          g <- coda::gelman.diag(r$samples, autoburnin = FALSE, multivariate = FALSE)$psrf[, 1]
          c(rhat = max(g), ess = min(coda::effectiveSize(r$samples)[names(g)]))
        }, error = function(e) c(rhat = NA_real_, ess = NA_real_)), numeric(2))
        ns_bad <- if (is.null(ns_conv)) character(0) else
          colnames(ns_conv)[!(is.finite(ns_conv["rhat", ]) & ns_conv["rhat", ] < 1.05 & is.finite(ns_conv["ess", ]) & ns_conv["ess", ] >= 400)]
        if (inherits(nsr, "error")) {
          ns <- list(status = "failed", detail = gsub("\\s+", " ", conditionMessage(nsr)))
        } else if (length(ns_bad)) {
          ns <- list(status = "failed", detail = sprintf(
            "%d of %d node-splitting model(s) did not converge (%s; max R-hat %.3f, min effective sample size %.0f; needed: R-hat < %g and effective sample size >= %g): rerun with a larger nodesplit_iter",
            length(ns_bad), ncol(ns_conv), paste(ns_bad, collapse = ", "), max(ns_conv["rhat", ]), min(ns_conv["ess", ]), 1.05, 400))
        } else {
          nss <- summary(nsr)
          ns <- list(status = "done", detail = sprintf("%d comparison(s) split", nrow(ns_comp)))
        }
        if (ns$status == "failed") warning("node-splitting failed (", ns$detail, "): inconsistency has not been assessed", call. = FALSE)
      }
    }
    }
  })
  structure(list(or_vs_ref = fx, sucra = rk, league = M, nodesplit = nss, nodesplit_status = ns, summary_text = summary_text,
                 convergence = list(ok = conv_ok, status = conv, detail = conv_text),
                 fit = res, network = net, reference = ref, labels = lab, id_map = id_map,
                 settings = list(model = model, prior = prior, prior_distribution = hy_text,
                                 small_values = small_values, outcome = outcome,
                                 seed = seed, n_adapt = n_adapt, n_iter = n_iter, thin = thin, data = data_label)),
            class = "mp_bayes")
}

#' @export
print.mp_bayes <- function(x, ...) {
  s <- x$settings
  cat(sprintf("Bayesian arm-level NMA (%s effects, prior %s): %d treatments, reference %s\n",
              s$model, if (s$model == "fixed") "none" else s$prior, nrow(x$network$treatments), x$reference))
  if (!isTRUE(x$convergence$ok)) {
    cat("NOT CONVERGED (", x$convergence$detail, ").\nNo estimates: refit with a larger n_iter / n_adapt. ",
        "The fit is in $fit for diagnosis.\n", sep = "")
    return(invisible(x))
  }
  psrf <- coda::gelman.diag(x$fit$samples, autoburnin = FALSE)$mpsrf
  cat(sprintf("Convergence: multivariate PSRF %.3f%s\n\n", psrf, if (psrf > 1.05) "  (check: > 1.05)" else ""))
  tab <- x$or_vs_ref
  out <- data.frame(Treatment = x$labels[tab$treatment],
                    `OR (95% CrI)` = sprintf("%.2f (%.2f to %.2f)", tab$OR, tab$OR_lo, tab$OR_hi),
                    SUCRA = sprintf("%.0f%%", 100 * tab$SUCRA), check.names = FALSE, row.names = NULL)
  print(out, row.names = FALSE)
  if (!is.null(x$nodesplit)) cat("\nNode-splitting: ", nrow(x$nodesplit$p.value), " comparison(s), min P = ",
                                 formatC(min(x$nodesplit$p.value$p), format = "f", digits = 2), "\n", sep = "")
  invisible(x)
}

#' Write the tables, summary and saved fit, with the file names nma_15_bayes_armlevel.R uses
#' @param x an mp_bayes object. @param dir output folder (06_analysis). @param tag run name.
mp_write <- function(x, dir = ".", tag = "main") {
  .need("readr")
  dir.create(file.path(dir, "tables"), recursive = TRUE, showWarnings = FALSE)
  writeLines(x$summary_text, file.path(dir, sprintf("bayes_summary_%s.txt", tag)))
  gd <- coda::gelman.diag(x$fit$samples, autoburnin = FALSE)
  diagnostics <- data.frame(parameter = rownames(gd$psrf), rhat = gd$psrf[, 1],
                            ess = unname(coda::effectiveSize(x$fit$samples)[rownames(gd$psrf)]))
  readr::write_csv(diagnostics, file.path(dir, "tables", sprintf("bayes_diagnostics_%s.csv", tag)))
  writeLines(c(utils::capture.output(utils::sessionInfo()), paste("JAGS", rjags::jags.version())),
             file.path(dir, sprintf("session_info_%s.txt", tag)))
  s <- x$settings
  run_meta <- list(model = s$model, prior = if (s$model == "fixed") "none" else s$prior,
                   prior_distribution = s$prior_distribution, reference = x$reference, small_values = s$small_values,
                   nodesplit = x$nodesplit_status$status, nodesplit_detail = x$nodesplit_status$detail,
                   convergence = x$convergence$status, convergence_detail = x$convergence$detail)
  readr::write_csv(data.frame(field = names(run_meta), value = unlist(run_meta, use.names = FALSE)),
                   file.path(dir, "tables", sprintf("bayes_run_%s.csv", tag)))
  saveRDS(list(res = x$fit, net = x$network, id_map = x$id_map, meta = run_meta), file.path(dir, sprintf("bayes_fit_%s.rds", tag)))
  # As in the script: a fit that did not converge leaves the diagnostic files only, and no result
  # table or figure of an earlier run with this tag.
  trace_pdf <- file.path(dir, "figures", sprintf("bayes_trace_%s_NOT_CONVERGED.pdf", tag))
  if (!isTRUE(x$convergence$ok)) {
    stale <- file.path(dir, c(sprintf("tables/bayes_%s_%s.csv", c("sucra", "or_vs_ref", "league"), tag),
               sprintf("tables/bayes_nodesplit_%s.txt", tag), sprintf("bayes_nodesplit_%s_summary.rds", tag),
               as.vector(outer(sprintf("figures/bayes_%s_%s", c("forest", "rankogram", "nodesplit", "trace"), tag), c(".png", ".pdf"), paste0))))
    file.remove(stale[file.exists(stale)])
    dir.create(file.path(dir, "figures"), showWarnings = FALSE)
    grDevices::pdf(trace_pdf, width = 8, height = 10); plot(x$fit$samples); invisible(grDevices::dev.off())
    stop("MCMC did not converge (", x$convergence$detail, "). No result table was written. For diagnosis: tables/bayes_diagnostics_",
         tag, ".csv, bayes_summary_", tag, ".txt, figures/bayes_trace_", tag, "_NOT_CONVERGED.pdf and the saved fit.", call. = FALSE)
  }
  unlink(trace_pdf)
  readr::write_csv(x$sucra, file.path(dir, "tables", sprintf("bayes_sucra_%s.csv", tag)))
  readr::write_csv(x$or_vs_ref, file.path(dir, "tables", sprintf("bayes_or_vs_ref_%s.csv", tag)))
  utils::write.csv(x$league, file.path(dir, "tables", sprintf("bayes_league_%s.csv", tag)))
  if (is.null(x$nodesplit)) unlink(file.path(dir, c(sprintf("tables/bayes_nodesplit_%s.txt", tag), sprintf("bayes_nodesplit_%s_summary.rds", tag),
                                                   sprintf("figures/bayes_nodesplit_%s.%s", tag, c("png", "pdf")))))
  if (!is.null(x$nodesplit)) {
    writeLines(utils::capture.output(print(x$nodesplit)), file.path(dir, "tables", sprintf("bayes_nodesplit_%s.txt", tag)))
    saveRDS(x$nodesplit, file.path(dir, sprintf("bayes_nodesplit_%s_summary.rds", tag)))
  }
  invisible(file.path(dir, c(sprintf("bayes_summary_%s.txt", tag), file.path("tables", sprintf(
    c("bayes_sucra_%s.csv", "bayes_or_vs_ref_%s.csv", "bayes_league_%s.csv"), tag)))))
}
