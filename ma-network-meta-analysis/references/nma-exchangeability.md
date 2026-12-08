# Exchangeability in network meta-analysis: check it before you choose the model

NMA models do not differ only in their statistical technique. They differ in **what they assume is
exchangeable across trials**. So different models can give very different answers from the same data, and a
model that runs cleanly with plausible intervals has not shown that its assumption holds.

Script: `assets/r/nma_17_exchangeability.R`. Run it **before** fixing the primary model (Step 3b of the NMA
workflow) and cite its figures in the transitivity section.

## What each family assumes

| Model family | Exchangeable across trials | Estimates | Examples |
|---|---|---|---|
| Contrast-based (Lu & Ades) | Treatment **contrasts**; each trial keeps its own baseline (fixed study effects) | Within-trial relative effects, pooled | `netmeta`, `gemtc`, `multinma` (default), nma_04/nma_15 |
| Baseline model | Contrasts **and** baseline levels (random study baselines) | Adjusted contrasts (ANCOVA-like) | Tu & Hodges 2026 |
| Arm-based | Absolute **risks** (arm outcomes) | Population-averaged risks, then their ratios | `pcnetmeta::nma.ab.bin` |
| Causal meta-analysis | Absolute risks / potential outcomes across trial populations (CM-studies, CM-participants) | Causal contrasts of **average** risks in a target population | Berenfeld et al. 2025; Boughdiri et al. 2026 (preprints) |
| Causally interpretable meta-analysis | Conditional outcome models transportable to a target population | Effects transported to the target population | Dahabreh et al. (needs IPD) |

### Why the answers diverge

Trials differ much more from each other than arms differ within a trial: baseline risk, follow-up, population.
If one treatment was tested mostly in low-risk trials, an estimator that compares **average risks** (arm-based,
causal meta-analysis, naive pooling) partly measures *where* the treatment was tested. A contrast-based model
compares treatments only inside each trial, so its estimates usually stay close to the direct within-trial
evidence.

That does not make the contrast-based model automatically right. It assumes the **relative** effect is the
same across trials. If baseline risk or another factor modifies the relative effect, that assumption fails too.

Elliott & Meyer (Lancet 2007; incident diabetes, 22 trials, 6 antihypertensive classes; available as
`pcnetmeta::diabetes`) is the standard demonstration:
- The two causal meta-analysis estimators agree with each other for most classes, but differ markedly from
  the Lu-Ades model.
- Direct evidence agrees with Lu-Ades.
- `pcnetmeta`'s arm-based model falls in between.

`nma_17_exchangeability.R` reproduces the contrast-based, direct-only, arm-based and naive estimates for this
dataset.

## The graphical checks (Tu et al. 2024; Tu & Hodges 2026)

1. **Absolute outcome of every arm against each candidate effect modifier.** Arms of the same trial are joined
   by a line. Use follow-up, mean age, disease severity, year, and the trial's own risk level.
   - Parallel within-trial gaps across the x-axis: the **contrasts** are exchangeable, which is the
     contrast-based assumption.
   - Arm levels of each treatment overlapping across trials: the **risks** are exchangeable, which is the
     arm-based and causal assumption.
   - Gaps that change with the modifier: the modifier changes the **relative** effect. You then need
     meta-regression, a restricted network, or a CINeMA intransitivity downgrade.
2. **Trial risk level by treatment.** Shows whether treatments were tested in systematically different
   trials, which is the Elliott & Meyer problem.
3. **Log OR against comparator-arm risk** (L'Abbé type). Prompts a meta-regression on baseline risk. The slope
   is biased by regression to the mean, so use it as a pointer, not a test.
4. **Model comparison.** Plot contrast-based, direct-only, arm-based and naive pooled estimates side by side.
   A ratio of ORs outside 0.80–1.25 (`NMA_EXCH_MARGIN`) between the contrast-based and arm-based models flags
   doubtful exchangeability. Report this; do not pick the result you prefer.

## Decision rules for the pipeline

- **Primary analysis:** contrast-based NMA (nma_04 / nma_15). This is the default, and the defensible choice
  when figure 1 shows parallel within-trial gaps.
- **Always report:**
  - figures 1 and 2 in the supplement;
  - the exchangeability table in the transitivity paragraph of the Methods and Results;
  - the model-comparison figure whenever any treatment is flagged.
- **If contrast-based and arm-based models disagree:**
  - say so;
  - interpret the contrast-based results as within-trial comparisons;
  - downgrade for intransitivity (CINeMA) when the effect-modifier plot supports it;
  - discuss which population the results apply to.
- **Causal meta-analysis estimators:**
  - Use them only as a sensitivity analysis, and only when figure 1 supports exchangeable absolute risks.
  - With IPD, Dahabreh's causally interpretable meta-analysis or ML-NMR (`multinma`) is the principled route
    to a target-population estimate.
- **Design choice raised by Tu & Hodges (2026):**
  - Strict study selection makes exchangeability more plausible but narrows generalisability.
  - Broad selection lets you *explore* when the NMA result applies.
  - State which you chose and why in the protocol.

## References

- Tu YK, Lai PC, Huang YT, Hodges J. Visualizing the assumptions of network meta-analysis. *Res Synth Methods*
  2024;15:1175-82. doi:10.1002/jrsm.1760
- Tu YK, Hodges JS. The exchangeability assumption in network meta-analysis: its meaning and evaluation.
  *Value Health* 2026;29:1851-6. doi:10.1016/j.jval.2026.04.013
- Tu YK, Hodges JS. Lord's Paradox and two network meta-analysis models. *Res Synth Methods* 2026;17:111-22.
  doi:10.1017/rsm.2025.10036
- Tu YK, Farina R, Viola A, Tsai TY, Hodges JS. A practical guide to evidence synthesis: meta-analysis, network
  meta-analysis, meta-regressions and beyond. *J Periodontal Res* 2026;61:847-75. doi:10.1111/jre.70150
- Elliott WJ, Meyer PM. Incident diabetes in clinical trials of antihypertensive drugs: a network
  meta-analysis. *Lancet* 2007;369:201-7.
- Berenfeld C, Boughdiri A, Colnet B, et al. Causal meta-analysis: rethinking the foundations of
  evidence-based medicine. arXiv:2505.20168 (preprint, 2025).
- Boughdiri A, Andrade F, Berenfeld C, Josse J. Causal perspectives on network meta-analysis. arXiv:2607.09200
  (preprint, 2026).
- Dahabreh IJ, Petito LC, Robertson SE, Hernán MA, Steingrimsson JA. Toward causally interpretable
  meta-analysis: transporting inferences from multiple randomized trials to a new target population.
  *Epidemiology* 2020;31:334-44. doi:10.1097/EDE.0000000000001177 (needs IPD plus target-population covariates)
- Steingrimsson JA, Barker DH, Bie R, Dahabreh IJ. Systematically missing data in causally interpretable
  meta-analysis. *Biostatistics* 2024;25:289-305. doi:10.1093/biostatistics/kxad006
- Lin L, Zhang J, Hodges JS, Chu H. Performing arm-based network meta-analysis in R with the pcnetmeta
  package. *J Stat Softw* 2017;80(5).
