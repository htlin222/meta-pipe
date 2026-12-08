#!/usr/bin/env bash
# Sensitivity analyses (Bayesian). Main analysis: Rscript nma_01_bayes.R ../05_extraction/nma_input.csv main
set -e
D=../05_extraction
Rscript nma_01_bayes.R $D/nma_input.csv              fixed      fixed  > log_s_fixed.txt 2>&1 &
Rscript nma_01_bayes.R $D/nma_input.csv              hn05       random hn05 > log_s_hn05.txt 2>&1 &
Rscript nma_01_bayes.R $D/nma_input_sens_evaluable.csv   evaluable  > log_s_eval.txt 2>&1 &
Rscript nma_01_bayes.R $D/nma_input_sens_noTDXdmono.csv  noTDXdmono > log_s_mono.txt 2>&1 &
wait
Rscript nma_01_bayes.R $D/nma_input_sens_noadaptive.csv  noadaptive > log_s_adapt.txt 2>&1 &
Rscript nma_01_bayes.R $D/nma_input_sens_noderived.csv   noderived  > log_s_deriv.txt 2>&1 &
Rscript nma_01_bayes.R $D/nma_input_sens_noChina.csv     noChina    > log_s_china.txt 2>&1 &
wait
echo all-done
