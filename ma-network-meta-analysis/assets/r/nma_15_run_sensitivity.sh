#!/usr/bin/env bash
# Standard Bayesian sensitivity set for nma_15_bayes_armlevel.R (run from 06_analysis/).
#   1. fixed-effect model
#   2. half-normal(0, 0.5) heterogeneity prior
#   3. one run per ../05_extraction/nma_input_sens_<tag>.csv (data restrictions
#      you prepared: evaluable denominators, low-RoB only, no derived counts, ...)
# Runs up to $JOBS models in parallel (default: number of CPU cores). Logs: log_s_<tag>.txt
set -euo pipefail
D=${NMA_DATA_DIR:-../05_extraction}
JOBS=${JOBS:-$( (nproc || sysctl -n hw.ncpu || echo 3) 2>/dev/null | head -1)}
# Scenarios already fill the cores, so each runs its chains serially (same results either way)
export NMA_PARALLEL=${NMA_PARALLEL:-no}
R="Rscript nma_15_bayes_armlevel.R"
run() { local tag=$1; shift; $R "$@" > "log_s_${tag}.txt" 2>&1 && echo "ok   $tag" || echo "FAIL $tag (see log_s_${tag}.txt)"; }
throttle() { while [ "$(jobs -rp | wc -l)" -ge "$JOBS" ]; do sleep 2; done; }
run fixed "$D/nma_input.csv" fixed fixed &
throttle; run hn05 "$D/nma_input.csv" hn05 random hn05 &
for f in "$D"/nma_input_sens_*.csv; do
  [ -e "$f" ] || continue
  tag=$(basename "$f" .csv); tag=${tag#nma_input_sens_}
  throttle; run "$tag" "$f" "$tag" &
done
wait
echo "Sensitivity runs finished. Compare tables/bayes_or_vs_ref_<tag>.csv against _main."
