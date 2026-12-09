# Run the MCMC chains of a gemtc model in parallel. Port of
# ma-network-meta-analysis/assets/r/nma_parallel_chains.R (same seeds, same draws as mtc.run()).
# Each chain is a forked process with the initial values and JAGS seed it would get serially;
# JAGS chains do not interact, so the draws equal a serial run. Falls back to gemtc::mtc.run()
# on Windows, with parallel = FALSE or NMA_PARALLEL=no, on one core, or if anything fails.

.mtc_run_orig <- function() {
  if (is.null(.mp_env$mtc_run)) .mp_env$mtc_run <- get("mtc.run", envir = asNamespace("gemtc"))
  .mp_env$mtc_run
}

#' Drop-in for gemtc::mtc.run() that runs the chains in parallel
mtc_run_par <- function(model, n.adapt = 5000, n.iter = 20000, thin = 1, n.burnin = 0, sampler = NA,
                        parallel = TRUE) {
  orig <- .mtc_run_orig()
  serial <- function() {
    args <- list(model = model, n.adapt = n.adapt, n.iter = n.iter, thin = thin)
    if (!is.na(sampler)) args$sampler <- sampler
    if ("n.burnin" %in% names(formals(orig))) {
      args$n.burnin <- n.burnin
    } else if (n.burnin != 0) {
      stop("Installed gemtc::mtc.run() does not accept a separate n.burnin.")
    }
    do.call(orig, args)
  }
  nc <- model[["n.chain"]]
  cores <- parallel::detectCores()
  if (!isTRUE(parallel) || .Platform$OS.type != "unix" || tolower(Sys.getenv("NMA_PARALLEL", "yes")) == "no" ||
      nc < 2 || is.na(cores) || cores < 2 || !is.na(sampler)) return(serial())
  rng <- if (exists(".Random.seed", envir = globalenv())) get(".Random.seed", envir = globalenv())
  out <- tryCatch({
    ns <- asNamespace("gemtc")
    syntax <- ns$mtc.build.syntaxModel(model)
    vars <- syntax[["vars"]]
    if (model$dic) vars <- unique(c(vars, ns$deviance_monitors(model)))
    inits <- lapply(seq_len(nc), function(i) {
      x <- syntax[["inits"]][[i]]
      if (is.null(x[[".RNG.seed"]])) {
        x[[".RNG.name"]] <- "base::Mersenne-Twister"
        x[[".RNG.seed"]] <- sample.int(.Machine$integer.max, 1)
      }
      x
    })
    file.model <- tempfile(fileext = ".jags")
    cat(paste(syntax[["model"]], "\n", collapse = ""), file = file.model)
    on.exit(unlink(file.model), add = TRUE)
    one_chain <- function(i) {
      j <- rjags::jags.model(file.model, data = syntax[["data"]], inits = inits[i], n.chains = 1,
                             n.adapt = n.adapt, quiet = TRUE)
      if (n.burnin > 0) stats::update(j, n.iter = n.burnin, progress.bar = "none")
      rjags::coda.samples(j, variable.names = vars, n.iter = n.iter, thin = thin, progress.bar = "none")[[1]]
    }
    chains <- parallel::mclapply(seq_len(nc), one_chain, mc.cores = min(nc, cores),
                                 mc.set.seed = FALSE)
    bad <- vapply(chains, function(x) inherits(x, "try-error") || is.null(x), logical(1))
    if (any(bad)) stop("chain(s) failed: ", paste(which(bad), collapse = ", "))
    samples <- coda::mcmc.list(chains)
    deviance.stats <- if (model$dic)
      apply(as.matrix(samples[, ns$deviance_monitors(model), drop = FALSE]), 2, mean)
    samples <- samples[, syntax[["vars"]], drop = FALSE]
    res <- list(samples = samples, deviance = ns$computeDeviance(model, deviance.stats), model = model)
    class(res) <- "mtc.result"
    res
  }, error = function(e) {
    message("parallel chains unavailable (", conditionMessage(e), "); running chains serially")
    if (!is.null(rng)) assign(".Random.seed", rng, envir = globalenv())
    NULL
  })
  if (is.null(out)) serial() else out
}

#' Evaluate expr with gemtc's mtc.run() replaced by mtc_run_par(), so functions that fit several
#' models internally (mtc.nodesplit, mtc.anohe) run their chains in parallel too. Restored on exit.
with_parallel_chains <- function(expr, parallel = TRUE) {
  orig <- .mtc_run_orig()
  # gemtc splits model and run arguments by the names of mtc.run()'s formals: keep them explicit
  par_run <- function(model, n.adapt = 5000, n.iter = 20000, thin = 1, n.burnin = 0, sampler = NA)
    mtc_run_par(model, n.adapt = n.adapt, n.iter = n.iter, thin = thin, n.burnin = n.burnin,
                sampler = sampler, parallel = parallel)
  utils::assignInNamespace("mtc.run", par_run, ns = "gemtc")
  on.exit(utils::assignInNamespace("mtc.run", orig, ns = "gemtc"), add = TRUE)
  expr
}
