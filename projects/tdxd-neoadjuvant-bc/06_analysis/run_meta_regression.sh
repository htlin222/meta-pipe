#!/usr/bin/env bash
# Exploratory network meta-regression (covariates: 01_protocol/pico.yaml; values: 05_extraction/study_covariates.csv).
#   main  reference = anthracycline-THP, the reference of the review
#   hub   reference = TCbHP, the hub of the network: more trials inform the coefficients
set -euo pipefail
cd "$(dirname "$0")"
R=../../../ma-network-meta-analysis/assets/r/nma_12_meta_regression.R
export MR_ITER="${MR_ITER:-200000}"   # the default 20000 left some coefficients with an effective sample size near 200
NMA_REF_TREAT=A_HP  Rscript "$R" ../05_extraction/nma_input.csv main
NMA_REF_TREAT=TCbHP Rscript "$R" ../05_extraction/nma_input.csv hub
