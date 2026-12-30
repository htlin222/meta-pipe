# Bayesian random-effects NMA of pCR (arm-level binomial, logit link): PRIMARY analysis.
# This project runs the pipeline template unchanged; the settings are in run_all.sh
# (reference A_HP, higher pCR is better, seed 20261208). Until 2026-12-30 this file was a
# copy of an older template without the convergence gate and the run record.
#   Rscript nma_01_bayes.R [infile] [tag] [random|fixed] [unif2|hn05]
script <- sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)[1])
template <- file.path(dirname(normalizePath(script)), "..", "..", "..",
                      "ma-network-meta-analysis", "assets", "r", "nma_15_bayes_armlevel.R")
quit(status = system2("Rscript", c(shQuote(template), shQuote(commandArgs(trailingOnly = TRUE)))))
