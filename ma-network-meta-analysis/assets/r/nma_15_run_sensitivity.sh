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
# Each batch has a bounded number of children. Wait for every PID individually
# so a later success cannot hide an earlier failed fit.
pids=()
tags=()
failed=0
wait_batch() {
  for i in "${!pids[@]}"; do
    tag=${tags[$i]}
    if wait "${pids[$i]}"; then
      echo "ok   $tag"
    else
      echo "FAIL $tag (see log_s_${tag}.txt)" >&2
      failed=1
    fi
  done
  pids=()
  tags=()
}
run() {
  local tag=$1
  shift
  Rscript "${NMA_MODEL_SCRIPT:-nma_15_bayes_armlevel.R}" "$@" > "log_s_${tag}.txt" 2>&1 &
  pids+=("$!")
  tags+=("$tag")
  if [ "${#pids[@]}" -ge "$JOBS" ]; then wait_batch; fi
}
if ! [[ "$JOBS" =~ ^[1-9][0-9]*$ ]]; then
  echo "JOBS must be a positive integer." >&2
  exit 2
fi
run fixed "$D/nma_input.csv" fixed fixed
run hn05 "$D/nma_input.csv" hn05 random hn05
for f in "$D"/nma_input_sens_*.csv; do
  [ -e "$f" ] || continue
  tag=$(basename "$f" .csv)
  tag=${tag#nma_input_sens_}
  if [ "$tag" = fixed ] || [ "$tag" = hn05 ] || [ "$tag" = main ]; then
    echo "Reserved sensitivity tag: $tag" >&2
    failed=1
    continue
  fi
  run "$tag" "$f" "$tag"
done
if [ "${#pids[@]}" -gt 0 ]; then wait_batch; fi
if [ "$failed" -ne 0 ]; then exit 1; fi
echo "Sensitivity runs finished. Compare tables/bayes_or_vs_ref_<tag>.csv against _main."
