#!/usr/bin/env bash
# Stage 06 of this project, start to finish, with the pipeline's current templates.
# Run from anywhere: bash projects/tdxd-neoadjuvant-bc/06_analysis/run_all.sh
# About 1 h on 4 cores (the two meta-regressions take most of it). Every model is seeded.
set -euo pipefail
cd "$(dirname "$0")"
T=../../../ma-network-meta-analysis/assets/r
S=../../../ma-network-meta-analysis/scripts
D=../05_extraction
export NMA_REF_TREAT=A_HP NMA_SMALL_VALUES=undesirable NMA_OUTCOME=pCR NMA_LABELS=nma_labels.csv NMA_SEED=20261208

# 1. Primary model: random effects, sd ~ U(0, 2), ITT counts; node splitting
Rscript nma_01_bayes.R "$D/nma_input.csv" main
# 2. Sensitivity models: fixed effect, half-normal prior, one per $D/nma_input_sens_<tag>.csv
bash run_sensitivity.sh
# 3. Prediction intervals, rank intervals, absolute effects, GRADE categories, UME, Turner priors
NMA_PAIRS="TDXd_THP:THP,TDXd_THP:TCbHP,TDXd:TDXd_THP" Rscript "$T/nma_16_bayes_robustness.R" "$D/nma_input.csv" main
# 4. Key contrasts under every model, and their summary figure
Rscript nma_06_key_contrasts.R
Rscript nma_02_sensitivity_summary.R
# 5. Frequentist NMA (sensitivity analysis, league table, network figure) and the evidence profile
Rscript -e 'l <- read.csv("nma_labels.csv"); d <- read.csv("../05_extraction/nma_input.csv");
            d$treatment <- l$label[match(d$treatment, l$treatment)]; stopifnot(!anyNA(d$treatment));
            write.csv(d[, c("study", "treatment", "event", "n")], "nma_prepared_data.csv", row.names = FALSE)'
NMA_SM=OR NMA_REF_TREAT="Anthracycline-THP" Rscript "$T/nma_14_publication_figures.R"
uv run --project ../../../tooling/python "$S/evidence_profile.py" --nmakit nmakit
# 6. Exchangeability (transitivity) checks
Rscript "$T/nma_17_exchangeability.R" "$D/nma_input.csv" "$D/exchangeability_modifiers.csv"
# 7. Exploratory network meta-regression
bash run_meta_regression.sh
# 8. Confidence in the estimates (CINeMA domains), PRISMA flow, risk-of-bias figure
Rscript nma_05_cinema_bayes.R
Rscript nma_07_indirectness.R
Rscript nma_03_prisma.R
Rscript nma_04_rob_figure.R
