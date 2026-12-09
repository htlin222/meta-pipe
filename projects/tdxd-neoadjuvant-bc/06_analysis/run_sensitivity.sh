#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export NMA_MODEL_SCRIPT=nma_01_bayes.R
exec bash ../../../ma-network-meta-analysis/assets/r/nma_15_run_sensitivity.sh
