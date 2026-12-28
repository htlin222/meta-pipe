#!/usr/bin/env bash
# Meta-regression of pCR (covariates: 01_protocol/pico.yaml; values: 05_extraction/study_covariates.csv).
# With 5 trials every covariate is recorded as too_few_studies; the run documents that.
set -euo pipefail
cd "$(dirname "$0")"
MA_MEASURE=RR Rscript ../../../ma-meta-analysis/assets/r/12_meta_regression.R ../05_extraction/pairwise_input.csv pcr
