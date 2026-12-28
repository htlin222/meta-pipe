#!/usr/bin/env bash
# Network meta-regression of PFS (covariates: 01_protocol/pico.yaml; values: 05_extraction/study_covariates.csv).
# With 7 trials every covariate is recorded as too_few_studies; the run documents that.
# 05_extraction/meta_regression_input.csv holds the log HRs of nma_prepared_data.csv in arm format.
set -euo pipefail
cd "$(dirname "$0")"
NMA_REF_TREAT=RCHOP NMA_MEASURE=HR Rscript ../../../ma-network-meta-analysis/assets/r/nma_12_meta_regression.R \
  ../05_extraction/meta_regression_input.csv pfs
