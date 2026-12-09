# =============================================================================
# nma_parallel_chains.R — run the MCMC chains of a gemtc model in parallel
# =============================================================================
# Sourced by nma_15_bayes_armlevel.R and nma_16_bayes_robustness.R.
#
#   res <- mtc_run_par(model, n.adapt = 5000, n.iter = 50000, thin = 10)
#   ns  <- with_parallel_chains(mtc.nodesplit(network, ...))   # models gemtc fits internally
#
# Drop-in for gemtc::mtc.run(): same arguments, same mtc.result object. gemtc runs all chains in
# one JAGS process, one after another; here each chain is a forked process (Unix), so a 4-chain
# fit takes about the time of one chain. Each chain gets the same initial values and the same JAGS
# seed it would get in mtc.run() (seeds drawn from R's RNG in chain order), and JAGS chains do not
# interact, so the draws are the same as a serial run (checked: identical tables).
# Falls back to gemtc::mtc.run() on Windows, with NMA_PARALLEL=no, when there are fewer than two
# cores, or if anything in the parallel path fails (it uses gemtc internals).
# =============================================================================

.mtc_run_orig <- gemtc::mtc.run   # captured before with_parallel_chains() swaps it

seed_gemtc_model <- function(model) {
  model$inits <- lapply(seq_len(model$n.chain), function(i) {
    values <- model$inits[[i]]
    if (is.null(values[[".RNG.seed"]])) {
      values[[".RNG.name"]] <- "base::Mersenne-Twister"
      values[[".RNG.seed"]] <- sample.int(.Machine$integer.max, 1)
    }
    values
  })
  model
}

mtc_run_par <- function(model, n.adapt = 5000, n.iter = 20000, thin = 1, n.burnin = 0, sampler = NA) {
  serial <- function() {
    args <- list(model = model, n.adapt = n.adapt, n.iter = n.iter, thin = thin)
    if (!is.na(sampler)) args$sampler <- sampler
    if ("n.burnin" %in% names(formals(.mtc_run_orig))) {
      args$n.burnin <- n.burnin
    } else if (n.burnin != 0) {
      stop("Installed gemtc::mtc.run() does not accept a separate n.burnin.")
    }
    do.call(.mtc_run_orig, args)
  }
  model <- seed_gemtc_model(model)
  nc <- model[["n.chain"]]
  cores <- parallel::detectCores()
  if (.Platform$OS.type != "unix" || tolower(Sys.getenv("NMA_PARALLEL", "yes")) == "no" ||
      nc < 2 || is.na(cores) || cores < 2 || !is.na(sampler)) return(serial())
  rng <- if (exists(".Random.seed", envir = globalenv())) get(".Random.seed", envir = globalenv())
  out <- tryCatch({
    ns <- asNamespace("gemtc")
    syntax <- ns$mtc.build.syntaxModel(model)
    vars <- syntax[["vars"]]
    if (model$dic) vars <- unique(c(vars, ns$deviance_monitors(model)))
    inits <- syntax[["inits"]]
    file.model <- tempfile(fileext = ".jags")
    cat(paste(syntax[["model"]], "\n", collapse = ""), file = file.model)
    on.exit(unlink(file.model), add = TRUE)
    one_chain <- function(i) {
      j <- rjags::jags.model(file.model, data = syntax[["data"]], inits = inits[i], n.chains = 1,
                             n.adapt = n.adapt, quiet = TRUE)
      if (n.burnin > 0) update(j, n.iter = n.burnin, progress.bar = "none")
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
    if (!is.null(rng)) assign(".Random.seed", rng, envir = globalenv())  # serial run sees the same RNG state
    NULL
  })
  if (is.null(out)) serial() else out
}

# Evaluate expr with gemtc's own mtc.run() replaced by mtc_run_par(), so functions that fit
# several models internally (mtc.nodesplit, mtc.anohe) also run their chains in parallel.
# The original is restored afterwards, even on error.
with_parallel_chains <- function(expr) {
  ns <- asNamespace("gemtc")
  utils::assignInNamespace("mtc.run", mtc_run_par, ns = "gemtc")
  on.exit(utils::assignInNamespace("mtc.run", .mtc_run_orig, ns = "gemtc"), add = TRUE)
  expr
}
