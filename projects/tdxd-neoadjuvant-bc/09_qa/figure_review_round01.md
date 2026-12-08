# Independent figure review, round 01 (BMJ house style)

Project: tdxd-neoadjuvant-bc. Reviewer: an independent figure editor who did not make the figures. Date: 2026-12-08.
Standard: published exemplars in `bench2/` (manifest.yaml). Exemplars are web-sized, so they were used for layout and proportion only.
Inputs reviewed: 10 PNGs in `07_manuscript/figures/`, captions in `07_manuscript/figures.qmd`, `07_manuscript/03_results.qmd`, source tables in `06_analysis/tables/` and `06_analysis/nmakit/tables/`, `05_extraction/rob_and_tdxd/rob2.csv`, `05_extraction/nma_input.csv`, `06_analysis/prisma_spec.yaml`, and `09_qa/figure_qc_round01.json`.

**Verdicts.** FAIL means a journal editor or reader would object. Findings marked (cosmetic) are suggestions only and do not by themselves cause a FAIL.

---

## Issues that affect more than one figure (fix once)

X1. **Regimen names differ between figures.** The same nodes appear under different names:
- "HP" (network, S1 league), "HP (chemo-free)" (forest, S2, S3, S5) and "chemotherapy-free HP" (03_results.qmd).
- "Anthracycline-THP" (most figures), "Anth" (S1 diagonal) and "ddAC-THP" (RoB figure rows). Fig 3 caption says "anthracycline based chemotherapy followed by THP".

The exemplars (Cipriani 2018, Karlsson 2024) use one label per node in every figure. **Fix:** choose one label per node and use it in every figure, caption and the text. For example, use "HP (no chemotherapy)" or "HP" everywhere and define it once. For DESTINY-Breast11, use "Anthracycline-THP (ddAC-THP)" in the RoB rows.

X2. **Captions do not define the regimen abbreviations.** No caption defines THP, TCbHP, TH, TP, HP, T-DM1, T-DM1+P, T-DXd or SHR-A1811, and most do not define pCR. Fig 1 also leaves RCT, IV, SC and FDA undefined, and Fig 5 leaves ddAC undefined. BMJ figure legends must stand alone. **Fix:** add a standard abbreviation sentence to every caption. Example: "T-DXd=trastuzumab deruxtecan; THP=taxane+trastuzumab+pertuzumab; TCbHP=docetaxel+carboplatin+trastuzumab+pertuzumab; TH=taxane+trastuzumab; TP=taxane+pertuzumab; HP=trastuzumab+pertuzumab; T-DM1=trastuzumab emtansine; +P=plus pertuzumab; pCR=pathological complete response."

X3. **Number style varies between figures.** Most figures use BMJ interval notation, "1.60 (0.72 to 3.52)", but S1 uses Lancet style, "1·60 (1·00–2·55)". Fig 1 prints "5,471" while the text prints "5471", and S5 prints "10,000"; BMJ uses no separator for 4 digits and a thin space for 5 or more. All figures use a hyphen instead of a true minus on negative ticks (S5). **Fix:** use full stop decimals, "to" intervals, 5471 / 10 000, and U+2212 minus throughout.

---

## Fig 1 - PRISMA flow (prisma_flow.png): **FAIL**

Exemplars: prisma__raudasoja2025_bmjmed_fig1.jpg, prisma__karlsson2024_bmj_fig1.jpg

1. **Required PRISMA 2020 boxes are missing (main trunk, between "Records screened" and "Reports assessed").** There is no "Reports sought for retrieval (n=77)" box and no "Reports not retrieved (n=0)" box. Both exemplars (Raudasoja) and the PRISMA 2020 template include them, and readers and editors check for them. **Fix:** insert both boxes on the trunk, with the not-retrieved box indented to the right like the other exclusion boxes.
2. **The counts cannot be reconciled because the units change (screening row 3 and the Included box).** The trunk counts reports ("Reports assessed ... (n = 77)") but the exclusion box counts trials ("Trials excluded (n = 30)"), and the included box mixes trials and reports. 45 − 30 = 15 trials remain, but the included box lists 14 RCTs + I-SPY2.2 + TALENT = 16. The 77 − 37 = 40 excluded reports are not shown anywhere. **Fix:** either (a) give report-level exclusions on the trunk ("Reports excluded (n = 40)") with the trial-level reasons below them, or (b) add a "Studies (trials)" line to each lower box. Then state where TALENT entered: if it came from the registry or other-methods arm, say so in the other-methods box ("Studies included: TALENT (registry record)").
3. **The other-methods column has no counts (right-hand box).** It says "Records identified from: ClinicalTrials.gov results / Regulatory label (FDA) / Meeting reports" with no n values, yet its arrow feeds the Included box. PRISMA 2020 requires a count for every source. **Fix:** add "(n = x)" to each source and add the "Reports assessed / excluded" pair for that column, or remove the arrow if these sources only supplied data for trials already included (and say so in the box).
4. **The header says "Identification of studies via databases and registers" (top yellow band), but no register was searched in this arm.** ClinicalTrials.gov sits under other methods. **Fix:** retitle the band "Identification of studies via databases".
5. **Exclusion reasons use the "reason (n = 8)" layout (right exclusion box).** BMJ redraws (Raudasoja) use a right-aligned bold number column followed by the reason. One reason is indented 2 px less than the others ("All arms in the same node"). **Fix:** use a number column such as "8  Biosimilar or IV vs SC route", and align all reason lines. (cosmetic)
6. **Unbalanced whitespace (right column below the other-methods box).** Most of the right column is empty except for the elbow connector. **Fix:** narrow the right column, or use Raudasoja's single-trunk portrait layout. (cosmetic)

Spot-checks against prisma_spec.yaml and the text: 229 + 461 = 690 ✓, 690 − 198 = 492 ✓, 492 − 415 = 77 ✓, 8 + 8 + 5 + 4 + 4 + 1 = 30 ✓.

## Fig 2 - Network graph (fig1_network.png): **PASS**

Exemplars: network__cipriani2018_lancet_fig2.jpg, network__karlsson2024_bmj_fig2.jpg

1. **16% blank margin on the right (figure_qc WARN) and a large empty centre.** The ring is offset to the left. **Fix:** recentre the layout, or trim the canvas to the ink bounding box with a 0.1 in pad. (cosmetic)
2. **The node and edge scales cannot be read off the figure (caption only).** That is acceptable, because the exemplars do the same. Edge widths for 1, 2 and 3 trials are barely distinguishable: TCbHP-THP (2 trials) and TCbHP-SHR-A1811 (1 trial) look almost the same. **Fix:** widen the width range (for example 0.6, 1.8 and 3.0 pt), or print the number of trials on the edges with ≥2 trials. Also give the node patient totals in the caption or table S6.
3. **Edges cross (lower right).** HP-TP crosses TH-THP. **Fix:** swap the TH and TP positions on the ring. (cosmetic)
4. **Node labels use the shortened names (see X1, X2).** "HP" here differs from "HP (chemo-free)" in Fig 3.

Spot-checks against nma_input.csv: HP-THP has 3 trials and is the thickest edge ✓; Anthracycline-THP-TCbHP has 2 trials (TRAIN-2, TRYPHAENA) ✓; TCbHP (1462 patients) is the largest node, then THP (1308) ✓; T-DXd and T-DXd-THP connect only to each other and to Anthracycline-THP ✓.

## Fig 3 - Forest vs anthracycline-THP (bayes_forest_main.png): **PASS**

Exemplars: nmaforest__yao2024_bmj_fig3.jpg, nmaforest__cipriani2018_lancet_fig3.jpg

1. **The favours labels sit inside the data area (directly above the axis, under the HP row).** "Favours Anthracycline-THP" uses a capital A, while Fig 4 uses lowercase ("Favours anthracycline-THP"). Yao and Cipriani put the favours labels below the axis. **Fix:** move the labels below the tick labels in 7 pt, and use the same case in Figs 3 and 4.
2. **The vertical null line runs up through the header row to the top edge of the canvas (top centre).** **Fix:** stop the reference line at the first data row.
3. **About 10% of the canvas below the axis title is empty (bottom).** **Fix:** trim it. (cosmetic)
4. **Certainty of evidence is not encoded.** Yao uses marker shape for CINeMA certainty, and CINeMA pre-assessment ratings already exist (cinema_preassessment.csv). **Fix:** optionally add a "Confidence" column. (cosmetic)
5. **The reference row shows "1 (reference)".** That is acceptable. Its SUCRA value (58) comes from bayes_sucra_main.csv because A_HP is absent from bayes_or_vs_ref_main.csv ✓.

Spot-checks (bayes_or_vs_ref_main.csv / bayes_sucra_main.csv): T-DXd-THP 1.60 (0.72 to 3.52), SUCRA 86 ✓; TCbHP 1.14 (0.63 to 2.12) ✓; TH 0.55 (0.22 to 1.49), SUCRA 27 ✓; HP 0.23 (0.10 to 0.54), SUCRA 2 ✓. These also match the text.

## Fig 4 - Sensitivity forest (sensitivity_forest.png): **PASS**

Exemplars: sensitivity__raudasoja2025_bmjmed_fig3.jpg, sensitivity__xiang2022_jamanetwopen_fig4.jpg

1. **The favours labels sit inside the data area (bottom of the plot).** The left label starts beside the 0.19 whisker of the last T-DXd row. **Fix:** move both labels below the axis in 7 pt (see Fig 3, finding 1).
2. **The plot panel takes only about 35% of the width (x = 795-1495 of 2000 px).** There is a wide gap between the bold group headers and the plot. **Fix:** shorten the group headers (for example "Half-normal (0, 0.5) τ prior") and widen the plot. (cosmetic)
3. **The SUCRA column is missing.** sensitivity_summary.csv has SUCRA, and Xiang shows a P score column. **Fix:** optionally add a "SUCRA, %" column, as in Fig 3. (cosmetic)
4. **Encoding is good:** filled versus open squares together with row labels read well in greyscale ✓.

Spot-checks (sensitivity_summary.csv): fixed effect T-DXd-THP 1.60 (1.16 to 2.20) ✓; fixed effect T-DXd 0.59 (0.42 to 0.81) ✓; excluding China-only T-DXd-THP 1.61 (0.54 to 4.88) ✓; excluding response-adapted T-DXd 0.58 (0.20 to 1.80) ✓. The text's statement that the main analysis and seven sensitivity analyses give an OR of 1.60 or 1.61 is consistent ✓.

## Fig 5 - RoB 2 traffic light (rob2_traffic_light.png): **FAIL**

Exemplars: rob2traffic__cheung2025_bmjopen_fig2.jpg, rob2traffic__skains2025_jamanetwopen_fig2.jpg

1. **One row label is an internal database key (row 5, "LiJJ2025 (SHR-A1811)").** The analysis input uses "Li 2025 (SHR-A1811)". A reader or editor would query a label like "LiJJ2025". **Fix:** relabel the row "Li 2025 (SHR-A1811)". Match the other names to table 1 / nma_input as well (for example "WSG-ADAPT HER2+/HR−" without the extra hyphen, and a true minus).
2. **Rows are sorted case-sensitively (bottom row).** "neoCARHP" is placed after "WSG-TP-II" because of ASCII ordering. **Fix:** sort case-insensitively, or sort by year as robvis and Cheung do, and add years to the labels.
3. **The DESTINY-Breast11 rows use "ddAC-THP" (rows 1-2).** No other figure uses this name and the caption does not define it (X1, X2). **Fix:** use "vs anthracycline-THP", or define ddAC in the caption.
4. **The legend does not match the plot (bottom).** The legend shows plain circles with the "+" and "-" as separate text, the title "Judgement" is set larger than any other text, and the legend uses a hyphen where the caption uses a minus. **Fix:** draw the legend swatches with the symbol inside, exactly as in the grid, at the same size as the row labels. (cosmetic)
5. **The text and the figure tell slightly different stories (03_results.qmd).** The text says risk of bias was "low in three trials (DESTINY-Breast11, ...)", but the figure shows DESTINY-Breast11 as some concerns for its T-DXd-alone comparison. **Fix:** in the text, write "low in three trials (for DESTINY-Breast11, the T-DXd-THP comparison only)".

Spot-checks (rob2.csv): DESTINY-Breast11 T-DXd alone SC/L/L/L/SC → SC ✓; LiJJ2025 SC/L/SC/SC/SC → SC ✓; WSG-TP-II SC/L/SC/SC/L → SC ✓; NeoSphere L/L/L/SC/SC → SC ✓. The 15 rows cover the 14 network trials, and I-SPY2 (High) and WSG-ADAPT-TP are correctly excluded ✓.

## S1 - League table, frequentist (fig2_league.png): **FAIL**

Exemplars: league__karlsson2024_bmj_fig4.jpg, league__cipriani2018_lancet_fig4.jpg

1. **Cell text is below the legibility floor (all cells).** Measured at 600 dpi, the digits are about 35 px tall, an em of about 48 px, which is about 5.8 pt. The canvas is 7.25 in wide (figure_qc WARN), so placing it at 7.1 in shrinks the text to about 5.7 pt. Meanwhile the cells are mostly empty space. **Fix:** set the canvas to exactly 7.1 in and the cell text to 7 pt, with the CI line at 6.5 pt as in Karlsson. The cells can take it.
2. **The interval notation is wrong for BMJ (all cells).** Cells use Lancet mid-dot decimals and en dash ranges, "0·80 (0·40–1·60)". Every other figure uses "0.80 (0.40 to 1.60)", and Karlsson (BMJ) uses "to". **Fix:** use full stop decimals and "to".
3. **Some intervals look like they contain 1 but are bolded as excluding it (row T-DXd-THP / column Anth, and row Anth / column T-DXd-THP).** The cells read "**1·60 (1·00–2·55)**" and "**0·63 (0·39–1·00)**". The true bound is 1.002, so the interval does exclude 1 at full precision. However, the printed "1.00" bound in bold contradicts the text, which says the CI "reached 1". **Fix:** apply the bolding rule to the rounded values, or print 3 decimals for bounds that round to 1.00 and footnote it.
4. **The manuscript cites S1 for numbers that are not in S1 (03_results.qmd, paragraph 2).** The text says "1.22 (95% credible interval 0.37 to 3.56) against THP ... 6.84 (2.12 to 22.16) against chemotherapy-free HP (supplementary figure S1)". Those are Bayesian league values (bayes_league_main.csv, table S7). S1 is frequentist and shows 0.80 (0.40 to 1.60), that is 1.25 (0.63 to 2.50), for THP versus T-DXd-THP. **Fix:** cite table S7 in the text, or switch S1 to the Bayesian league and relabel its intervals "CrI".
5. **"Anth" on the diagonal is a fourth name for this node (X1).** The figure footnote defines it, but the caption does not. The figure footnote ("Data are OR (95% CI) ... ordered by P-score") also duplicates the caption, and the caption never says how the treatments are ordered. **Fix:** use "A-THP" (or the full name on two lines) and define it in the caption. Move the ordering statement into the caption and delete the in-figure footnote.
6. **The two triangle tints are near-identical in greyscale (lavender versus pink).** Position and the caption identify the triangles, so this is acceptable. A slightly stronger contrast, for example white versus 12% grey, would help. (cosmetic)

Orientation check (row versus column, as the caption states): row THP / column T-DXd-THP = 0.80 is THP versus T-DXd-THP ✓; upper triangle row THP / column HP 5.44 (3.38 to 8.74) direct ✓.
Spot-checks (nmakit/tables/league_table.csv): T-DXd / Anth 0.59 (0.37, 0.94) ✓; TH / T-DM1 0.43 (0.19, 0.95) ✓; HP / TP 0.57 (0.28, 1.19) ✓; TCbHP / HP 4.34 (2.24, 8.39) ✓.

## S2 - Rankograms (bayes_rankogram_main.png): **PASS**

Exemplars: rankogram__xu2018_bmj_fig3.jpg (model), rankogram__barton2019_bmjopen_fig3.jpg (counter-example, avoided)

1. **The layout follows the Xu small-multiple grid** with shared axes, outer-only axis titles and the x axis repeated under the T-DXd panel, which has no panel below it ✓. The bar-plus-line encoding survives greyscale ✓.
2. **The title "HP (chemo-free) (SUCRA 2%)" has stacked parentheses (row 3, panel 3) and differs from Fig 2 (X1).** **Fix:** use "HP: SUCRA 2%", or put SUCRA on a second line. (cosmetic)
3. **The second-row panels have no x baseline, so the bars float (row 2, columns 1-3).** **Fix:** draw a thin baseline in every panel, as in Xu's framed panels. (cosmetic)
4. **There is no in-figure key for bars versus line.** The caption explains them, which is acceptable.

Spot-checks: T-DXd-THP P(rank 1) is about 0.48 = P_best 0.482 ✓; T-DM1 rank 1 is about 0.25 = 0.246 ✓; SHR-A1811 rank 1 is about 0.12 = 0.119 ✓; the SUCRA labels 86/79/74/68/63/58/47/29/27/18/2 match bayes_sucra_main.csv ✓.

## S3 - Node splitting (bayes_nodesplit_main.png): **PASS**

Exemplars: nodesplit__handel2023_bmj_fig5.jpg, nodesplit__zhang2026_frontmed_fig5.jpg (counter-example: its faults are avoided here)

1. **There are no favours labels and no stated direction (axis).** A reader cannot tell which treatment an OR above 1 favours. **Fix:** add "OR >1 favours the first-named regimen" to the caption, or add favours labels below the axis.
2. **The P value is embedded in each bold comparison header instead of a P column (left headers).** Handel uses a right-hand "P value" column. **Fix:** move P to its own column, aligned on the Indirect row. (cosmetic)
3. **The "Odds ratio (95% CrI)" header floats one row above the first group (top right), and there is no "Comparison" header on the left.** The plot uses about 30% of the width, and the bottom 10% of the canvas is empty. **Fix:** align the headers on one row and trim the canvas. (cosmetic)
4. **"HP (chemo-free)" naming (X1).**

Spot-checks (bayes_nodesplit_main.txt, log OR → OR): THP versus TCbHP direct 0.12 → 1.13 ✓; indirect 0.31 → 1.36 ✓; THP versus HP indirect lower limit 0.081 → 1.08 ✓; TH versus HP network 0.86 → 2.36 ✓; P 0.745/0.846/0.742/0.744 → 0.75/0.85/0.74/0.74 ✓. The text's "all P>0.73" is consistent ✓.

## S4 - Comparison-adjusted funnel (figS3_funnel.png): **PASS**

Exemplars: funnel__deng2023_bmjopen_fig5.jpg, funnel__guo2023_frontcardiovascmed_fig9.jpg

1. **The caption does not give the treatment ordering.** A comparison-adjusted funnel and its Egger test only make sense when each comparison is oriented consistently, for example newer versus older or active versus less intensive. **Fix:** state the ordering in the caption.
2. **About 10 points sit exactly on OR = 1 (centre line).** These are single-trial comparisons, which are centred at zero by construction and carry no asymmetry information. **Fix:** say so in the caption, or mark these points with an open symbol.
3. **Comparisons are not distinguished.** Deng uses marker shape. With 21 points a shape legend is optional. (cosmetic)
4. **The file name "figS3_funnel.png" does not match its label, supplementary figure S4.** **Fix:** rename it to avoid mix-ups at submission. (cosmetic)

Spot-check: Egger P = 0.57 matches the text ✓. The dashed pseudo-95% region and the null line at 1 are present ✓. The log axis is used ✓.

## S5 - MCMC trace (bayes_trace_main.png): **PASS**

Exemplars: trace__guo2023_frontcardiovascmed_fig7.jpg, trace__he2025_frontmed_fig5.jpg

1. **The figure improves on both exemplars:** panels are taller, names are readable rather than d.X.Y codes, and R-hat is shown per panel. All 10 basic parameters and the heterogeneity SD are shown ✓.
2. **Chains are distinguished by colour only (legend at bottom).** For mixing, the overlapped band is the message, so this is acceptable. Still, the legend's chain identity is lost in greyscale. (cosmetic)
3. **Y-axis decimals are inconsistent between panels** ("2.5 / 0.0 / −2.5 / −5.0" versus "2 / 0 / −2"), tick labels use a hyphen-minus, and the x axis uses "10,000" (X3). **Fix:** use integer ticks where the range allows, U+2212 minus, and "10 000".
4. **The legend is centred under the grid while the bottom-right cell is empty.** **Fix:** move the legend into the empty cell. Optionally add posterior density panels as in Guo. (cosmetic)

Spot-check: R-hat is 1.00 in all panels, consistent with the text's "multivariate potential scale reduction factor 1.00" ✓.

---

## Summary

| Figure | Verdict | Findings |
|---|---|---|
| Fig 1 PRISMA flow (prisma_flow.png) | FAIL | 6 |
| Fig 2 Network (fig1_network.png) | PASS | 4 |
| Fig 3 Forest vs anthracycline-THP (bayes_forest_main.png) | PASS | 5 |
| Fig 4 Sensitivity forest (sensitivity_forest.png) | PASS | 4 |
| Fig 5 RoB 2 traffic light (rob2_traffic_light.png) | FAIL | 5 |
| S1 League table (fig2_league.png) | FAIL | 6 |
| S2 Rankograms (bayes_rankogram_main.png) | PASS | 4 |
| S3 Node splitting (bayes_nodesplit_main.png) | PASS | 4 |
| S4 Funnel (figS3_funnel.png) | PASS | 4 |
| S5 MCMC trace (bayes_trace_main.png) | PASS | 4 |
| Issues affecting several figures (names, caption abbreviations, number style) | FAIL | 3 |
