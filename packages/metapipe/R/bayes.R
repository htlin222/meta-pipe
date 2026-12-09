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

#' Bayesian arm-level network meta-analysis of a binary outcome
#'
#' Binomial likelihood, logit link, 4 chains run in parallel (identical draws to a serial run).
#' @param data CSV path or data frame with columns study, treatment, event, n.
#' @param reference reference node (default: most connected node).
#' @param small_values "undesirable" (higher event rate is better, e.g. pCR) or "desirable".
#' @param model "random" or "fixed". @param prior heterogeneity prior: "unif2" (sd ~ U(0, 2)) or "hn05" (half-normal(0, 0.5)).
#' @param labels named vector c(id = "display name") or a CSV with columns treatment,label.
#' @param nodesplit run node-splitting (random-effects only). @param parallel run chains in parallel.
#' @return an object of class mp_bayes: or_vs_ref, sucra, league, nodesplit, summary_text, fit, network.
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
    dat <- data.frame(study = d$study, treatment = d$treatment, responders = d$event, sampleSize = d$n)
    net <- gemtc::mtc.network(data.ab = dat)
    trts <- as.character(net$treatments$id)
    ref <- reference %||% names(sort(table(dat$treatment), decreasing = TRUE))[1]
    if (!ref %in% trts) stop("reference '", ref, "' is not a treatment in the network", call. = FALSE)
    lab <- .read_labels(labels, trts)
    dirn <- if (small_values == "desirable") -1 else 1
    hy <- if (prior == "hn05") gemtc::mtc.hy.prior("std.dev", "dhnorm", 0, 4) else
      gemtc::mtc.hy.prior("std.dev", "dunif", 0, 2)
    mod <- if (model == "fixed") {
      gemtc::mtc.model(net, likelihood = "binom", link = "logit", linearModel = "fixed", n.chain = n_chain)
    } else {
      gemtc::mtc.model(net, likelihood = "binom", link = "logit", linearModel = "random",
                       n.chain = n_chain, hy.prior = hy)
    }
    res <- mtc_run_par(mod, n.adapt = n_adapt, n.iter = n_iter, thin = thin, parallel = parallel)

    summary_text <- utils::capture.output({
      cat("Model:", model, " Heterogeneity prior:", if (model == "fixed") "none" else prior, "\n")
      cat("Data:", data_label, "\nStudies:", length(unique(dat$study)), " Arms:", nrow(dat),
          " Patients:", sum(dat$sampleSize), "\nReference:", ref, "\n\n")
      print(summary(res))
      cat("\nGelman-Rubin PSRF (multivariate):", coda::gelman.diag(res$samples)$mpsrf, "\n")
      print(coda::gelman.diag(res$samples))
      cat("\nEffective sample sizes:\n"); print(coda::effectiveSize(res$samples))
      cat("\nResidual deviance (compare Dbar with the number of arms):\n")
      print(res$deviance[c("Dbar", "pD", "DIC")])
    })

    s <- summary(gemtc::relative.effect(res, t1 = ref, preserve.extra = FALSE))$summaries$quantiles
    fx <- data.frame(param = rownames(s), lo = s[, "2.5%"], md = s[, "50%"], hi = s[, "97.5%"])
    fx <- fx[grepl("^d\\.", fx$param), ]
    fx$treatment <- sub(paste0("^d\\.", ref, "\\."), "", fx$param)
    fx$OR <- exp(fx$md); fx$OR_lo <- exp(fx$lo); fx$OR_hi <- exp(fx$hi)

    rp <- gemtc::rank.probability(res, preferredDirection = dirn)
    sucra <- apply(rp, 1, function(p) { k <- length(p); sum(cumsum(p)[-k]) / (k - 1) })
    rk <- data.frame(treatment = rownames(rp), SUCRA = round(sucra, 3), P_best = round(rp[, 1], 3))
    rk <- rk[order(rk$SUCRA, decreasing = TRUE), ]; rownames(rk) <- NULL
    fx <- cbind(fx, rk[match(fx$treatment, rk$treatment), c("SUCRA", "P_best")])
    fx <- fx[order(fx$OR, decreasing = TRUE), c("treatment", "OR", "OR_lo", "OR_hi", "SUCRA", "P_best")]
    rownames(fx) <- NULL

    M <- matrix("", length(trts), length(trts), dimnames = list(lab[trts], lab[trts]))
    for (i in trts) for (j in trts) {
      M[lab[i], lab[j]] <- if (i == j) lab[i] else {
        q <- stats::quantile(exp(as.matrix(gemtc::relative.effect(res, t1 = j, t2 = i)$samples)[, 1]), c(.5, .025, .975))
        sprintf("%.2f (%.2f to %.2f)", q[1], q[2], q[3])
      }
    }

    nss <- NULL
    if (nodesplit && model == "random") {
      set.seed(as.integer(seed) + 1L)   # its own seed: node-splitting does not depend on what ran before
      nss <- tryCatch(summary(with_parallel_chains(
        gemtc::mtc.nodesplit(net, likelihood = "binom", link = "logit", linearModel = "random",
                             n.adapt = n_adapt, n.iter = nodesplit_iter, thin = thin, hy.prior = hy),
        parallel = parallel)), error = function(e) NULL)
    }
  })
  structure(list(or_vs_ref = fx, sucra = rk, league = M, nodesplit = nss, summary_text = summary_text,
                 fit = res, network = net, reference = ref, labels = lab,
                 settings = list(model = model, prior = prior, small_values = small_values, outcome = outcome,
                                 seed = seed, n_adapt = n_adapt, n_iter = n_iter, thin = thin, data = data_label)),
            class = "mp_bayes")
}

#' @export
print.mp_bayes <- function(x, ...) {
  s <- x$settings
  cat(sprintf("Bayesian arm-level NMA (%s effects, prior %s): %d treatments, reference %s\n",
              s$model, if (s$model == "fixed") "none" else s$prior, nrow(x$sucra), x$reference))
  psrf <- coda::gelman.diag(x$fit$samples)$mpsrf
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
  readr::write_csv(x$sucra, file.path(dir, "tables", sprintf("bayes_sucra_%s.csv", tag)))
  readr::write_csv(x$or_vs_ref, file.path(dir, "tables", sprintf("bayes_or_vs_ref_%s.csv", tag)))
  utils::write.csv(x$league, file.path(dir, "tables", sprintf("bayes_league_%s.csv", tag)))
  if (!is.null(x$nodesplit)) {
    writeLines(utils::capture.output(print(x$nodesplit)), file.path(dir, "tables", sprintf("bayes_nodesplit_%s.txt", tag)))
    saveRDS(x$nodesplit, file.path(dir, sprintf("bayes_nodesplit_%s_summary.rds", tag)))
  }
  saveRDS(list(res = x$fit, net = x$network), file.path(dir, sprintf("bayes_fit_%s.rds", tag)))
  invisible(file.path(dir, c(sprintf("bayes_summary_%s.txt", tag), file.path("tables", sprintf(
    c("bayes_sucra_%s.csv", "bayes_or_vs_ref_%s.csv", "bayes_league_%s.csv"), tag)))))
}
