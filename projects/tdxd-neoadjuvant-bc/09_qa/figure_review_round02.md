# Figure review, round 2

Project: tdxd-neoadjuvant-bc. Reviewer: independent figure editor (BMJ house style) who did not make the figures. Date: 2026-12-08.

Inputs: the 10 PNGs in `07_manuscript/figures/`, each viewed at full size; captions in `07_manuscript/figures.qmd`; `07_manuscript/03_results.qmd`; `06_analysis/tables/`, `06_analysis/nmakit/tables/` and `nmakit/summary.json`; `05_extraction/nma_input.csv` and `05_extraction/rob_and_tdxd/rob2.csv`; `06_analysis/prisma_spec.yaml`; `09_qa/figure_qc_round02.json`; `09_qa/figure_review_round01.md`. Each figure was compared side by side with the exemplars of the same type in `bench2/`.

How text size was measured: I measured digit or capital ink height in pixels and converted it to font size (digit height is about 0.72 em). The legibility floor is 6 pt with the figure printed at 7.1 in or at its native width if smaller. Note: the draft Typst PDF uses A4 with 1 in margins, so the text width is 6.27 in. At `width=95%`, a 7.1 in figure is therefore shrunk by about 16%, and the rankogram, node-split and trace tick labels fall to about 5.5 to 5.8 pt **in the draft PDF only**. That is not a figure defect, but the draft PDF should not be used to judge legibility (or the figures should be placed at 100% width).

Verdict rule: FAIL means a journal editor or reader would object. "Optional" items are suggestions only.

---

## Status of round 1 cross-figure issues

- **X1, regimen names: fixed.** "HP (chemotherapy-free)" and "Anthracycline-THP" are now used in every figure: network, forest, league, rankogram, node split, trace and RoB. The RoB rows now read "vs anthracycline-THP", and "Anth" and "ddAC-THP" are gone from the figures. The text uses "ddAC-THP" only in the safety paragraph of 03_results.qmd. That is outside the figures, but it should be defined or aligned there.
- **X2, caption abbreviations: mostly fixed.** The network caption defines every node. Remaining gaps: the PRISMA caption leaves pCR and T-DXd undefined, and the S1 caption leaves P-score undefined (see below).
- **X3, number style: fixed.** S1 now uses "0.80 (0.40 to 1.60)", S5 uses "10 000" with a thin space, and the true minus (U+2212) is used on the trace ticks.

---

## Fig 1, PRISMA flow (prisma_flow.png): **FAIL**

Exemplars: prisma__raudasoja2025_bmjmed_fig1.jpg, prisma__karlsson2024_bmj_fig1.jpg

Round 1 items fixed: the "Reports sought for retrieval (n = 77)" and "Reports not retrieved (n = 0)" boxes are present, the band is retitled "Identification of studies via databases", report-level exclusions (n = 40) are on the trunk, the other-methods box now has a count and names TALENT, and the included box separates trials from reports.

1. **FAIL. The exclusion reasons do not add up to the box count (right-hand box beside "Reports assessed for eligibility").** The header reads "Reports excluded (n = 40), from 30 studies:", but the six reasons (8 + 8 + 5 + 4 + 4 + 1) sum to 30. The reasons count studies while the header counts reports, and the reason lines do not say so. An editor checking the arithmetic will find 40 ≠ 30. PRISMA 2020 item 16a and both exemplars give reasons in the same unit as the box total (Raudasoja: 175 + 752 + 6 + 24 + 112 + 2 + 80 = 1151, matching "Reports excluded"). **Fix:** do one of the following. (a) Retitle the box "Studies excluded (n = 30; 40 reports)" and keep the study-level reasons. This matches 03_results.qmd, which lists the exclusions as trials. (b) Give report-level counts for each reason so that they sum to 40. Use Raudasoja's right-aligned bold number column ("8  Biosimilar, or intravenous vs subcutaneous route"). That also removes the hanging indent on "route (n = 8)".
2. **The other-methods column stops after identification (right column).** It goes straight from "Records identified from: ClinicalTrials.gov (n = 1)" to the Included box, with no "Reports assessed for eligibility (n = 1)" step. That is acceptable, because Karlsson also condenses this column, but PRISMA 2020 shows assessment for both columns. **Fix (recommended):** add one line to the box, "Reports assessed for eligibility (n = 1); included (n = 1)".
3. **The caption does not define pCR or T-DXd, although both appear in the figure** ("No observed pCR counts (I-SPY2)", "Narrative synthesis of T-DXd"). **Fix:** append "pCR=pathological complete response; T-DXd=trastuzumab deruxtecan." to the caption.
4. Optional: the right column is empty from y ≈ 560 to 1530 apart from the elbow connector. Narrow the right column by about 20%, or move the other-methods box down so that it sits level with "Reports assessed".

Spot-checks: 229 + 461 = 690 ✓; 690 − 198 = 492 ✓; 492 − 415 = 77 ✓; 77 − 40 = 37 database reports = 35 (NMA) + 2 (I-SPY2.2) ✓; 37 + 1 registry record = 38 ✓; 45 − 30 = 15 studies + TALENT = 16 ✓; 5471 patients and 31 arms match summary.json and nma_input.csv ✓. The figure matches the text ("Of 77 reports on 45 trials", "14 randomised trials (35 reports)") ✓.

## Fig 2, network graph (fig1_network.png): **PASS**

Exemplars: network__karlsson2024_bmj_fig2.jpg, network__cipriani2018_lancet_fig2.jpg

1. Optional: about 18% of the canvas is blank on the right and 9% at the top (figure_qc WARN), so the graph sits left of centre. **Fix:** crop to the ink bounding box with a 0.1 in pad, or shift the layout right. The labels (about 11 pt) can lose 1 to 2 pt to make room, and are already larger than the exemplars' labels.
2. Optional (carried over): the HP–TP edge still crosses the TH–THP edge (lower right). **Fix:** swap the TH and TP positions on the ring.
3. Optional: Karlsson and Cipriani also leave the node and edge scales to the caption, so that is acceptable here. Giving the node patient totals in table S6, or in the caption, would let readers check node sizes.

Spot-checks against nma_input.csv: HP–THP has 3 trials and is the thickest edge ✓. Anthracycline-THP–TCbHP, TCbHP–T-DM1+P, TCbHP–THP and TH–THP have 2 trials each and are visibly thicker than the 1-trial edges (for example TCbHP–SHR-A1811) ✓. TCbHP (1462 patients) is the largest node, then THP (1308) ✓. SHR-A1811 (87), TP (96) and T-DM1 (99) are the smallest nodes ✓. The T-DXd nodes connect only to each other and to Anthracycline-THP ✓. Single hue with size and width encoding works in greyscale ✓.

## Fig 3, forest vs anthracycline-THP (bayes_forest_main.png): **PASS**

Exemplars: nmaforest__yao2024_bmj_fig3.jpg, nmaforest__cipriani2018_lancet_fig3.jpg

1. **Not fixed from round 1: the favours labels sit inside the data area** (y ≈ 745, between the HP row and the axis). Their capitalisation, "Favours Anthracycline-THP", still differs from Fig 4's "Favours anthracycline-THP". Yao places the favours labels below the tick labels. **Fix:** move both labels below the axis title, or between the tick labels and the axis title, at 7 pt, and use lower case "anthracycline-THP" as in Fig 4.
2. **Not fixed: the null line runs from the top edge of the canvas through the header row** (x ≈ 1053, y = 30 to 80). **Fix:** start it at the first data row.
3. Optional: the bottom 11% of the canvas is empty below the axis title (figure_qc bottom margin 0.109). Trim it.
4. Optional: the axis title "Odds ratio for pCR (log scale)" differs from Fig 4's "Odds ratio (log scale)". Use one wording in both figures.

Spot-checks (bayes_or_vs_ref_main.csv, bayes_sucra_main.csv, text): T-DXd-THP 1.60 (0.72 to 3.52), SUCRA 86 ✓; T-DM1 1.30 (0.41 to 4.37), SUCRA 74 ✓; T-DXd 0.58 (0.26 to 1.30), SUCRA 29 ✓; HP 0.23 (0.10 to 0.54), SUCRA 2 ✓; reference SUCRA 58 (A_HP) ✓. The rank order matches the text (T-DXd ranked eighth) ✓. The log axis, the "95% CrI" header and the diamond for the reference all match the caption ✓.

## Fig 4, sensitivity forest (sensitivity_forest.png): **PASS**

Exemplars: sensitivity__raudasoja2025_bmjmed_fig3.jpg, sensitivity__xiang2022_jamanetwopen_fig4.jpg

1. **Not fixed from round 1: the favours labels sit inside the data area** (y ≈ 1820 to 1850). They are between the last T-DXd row (Turner 2012) and the axis, and the left label starts under the 0.19 whisker region. **Fix:** move them below the tick labels at 7 pt, as in Fig 3, finding 1.
2. Optional (carried over): the plot panel occupies only x ≈ 745 to 1400 of 1875 display px (about 35% of the width). **Fix:** shorten the group headers, for example "Half-normal (0, 0.5) τ prior", and widen the panel.
3. Optional: add a "SUCRA, %" column from sensitivity_summary.csv, as Xiang does with P scores and as Fig 3 does.

Spot-checks (sensitivity_summary.csv, bayes_or_vs_ref_turner*.csv): fixed effect T-DXd-THP 1.60 (1.16 to 2.20) ✓; half-normal T-DXd 0.59 (0.30 to 1.16) ✓; China-only T-DXd-THP 1.61 (0.54 to 4.88) ✓; Turner 2012 T-DXd-THP 1.60 (0.90 to 2.84) ✓ and T-DXd 0.59 (0.33 to 1.04) ✓. The figure shows the main analysis plus 9 sensitivity analyses, matching the caption ("nine sensitivity analyses") and the text ("all ten analyses") ✓. Filled and open squares read in greyscale ✓.

## Fig 5, RoB 2 traffic light (rob2_traffic_light.png): **PASS**

Exemplars: rob2traffic__cheung2025_bmjopen_fig2.jpg, rob2traffic__skains2025_jamanetwopen_fig2.jpg

Round 1 items fixed: "SHR-A1811 (Li 2025)" replaces the database key, sorting is case-insensitive, the DESTINY-Breast11 rows say "anthracycline-THP", and the text now matches the figure (the risk of bias statement for DESTINY-Breast11 in 03_results.qmd).

1. **The legend still does not match the grid (bottom).** The swatches are plain circles with "+" and "-" set as separate text, the "-" is a hyphen while the caption uses "−", and the title "Judgement" (about 11 pt, bold) is the largest text in the figure. Cheung draws legend swatches identical to the grid symbols. **Fix:** draw each swatch with its symbol inside, as in the grid, set the legend text at the row-label size (about 8 pt), and use U+2212.
2. **A row label differs from the analysis name: "WSG-ADAPT-HER2+/HR-"** (row 14) has an extra hyphen and an ASCII hyphen-minus, while nma_input.csv and table 1 use "WSG-ADAPT HER2+/HR−". **Fix:** relabel the row "WSG-ADAPT HER2+/HR−".
3. Optional: add the year to each label (for example "NeoSphere 2012") and sort by year, as Cheung and robvis do. The in-figure domain key duplicates the caption and could be removed to save about 8% of the height.

Spot-checks (rob2.csv): DESTINY-Breast11 T-DXd alone SC/L/L/L/SC → SC ✓; HELEN-006 L/L/L/SC/L → SC ✓; TRYPHAENA SC/L/L/SC/SC → SC ✓; WSG-TP-II SC/L/SC/SC/L → SC ✓; Neo-peaks and PEONY all Low ✓. The rows are the 14 network trials, with DESTINY-Breast11 split into its two comparisons; I-SPY2 and WSG-ADAPT-TP are correctly absent ✓. Symbol plus tone works in greyscale ✓.

## S1, league table, frequentist (fig2_league.png): **FAIL**

Exemplars: league__karlsson2024_bmj_fig4.jpg, league__cipriani2018_lancet_fig4.jpg

Round 1 items fixed: BMJ notation "0.80 (0.40 to 1.60)", the bolding rule applied to rounded bounds (1.60 (1.00 to 2.55) and 0.63 (0.39 to 1.00) are no longer bold), uniform node names, and the text now cites table S7 for the Bayesian values.

1. **FAIL. Cell text is below the legibility floor (all 110 off-diagonal cells). This was not fixed from round 1.** The digits in "0.80" are 31 px tall at 600 dpi, which is 3.7 pt digit height, or about 5.2 pt font on the 7.15 in canvas (5.2 pt at 7.1 in). That is smaller than the in-figure footnote (about 6.3 pt). The cells are 0.64 in wide, and the widest string, "(0.07 to 0.33)", fills only about 70% of a cell. **Fix:** set the canvas to 7.1 in wide and the cell text to 6.5 pt (value line bold where significant, CI line regular), as in Karlsson. At 6.5 pt the widest CI string fills about 90% of the cell. Remove the in-figure footnote to recover the height.
2. **P-score is not defined in the caption, and the caption duplicates the in-figure footnote.** The caption says "Regimens are ordered by P-score" but never defines it. **Fix:** add "P-score=frequentist analogue of SUCRA" to the caption and delete the footnote "Data are OR (95% CI) … ordered by P-score" from the image.
3. Optional (carried over): the lavender and pink triangle fills are almost identical in greyscale. Position and the legend identify the triangles, but white versus 12% grey would be clearer.
4. Optional: the diagonal "HP (chemotherapy-free)" wraps onto three lines, "HP / (chemotherapy- / free)". Break it as "HP (chemo-" / "therapy-free)", or allow 2 lines at 6.5 pt.

Orientation check (row vs column, as stated in the caption and legend): row THP / column T-DXd-THP 0.80 is THP vs T-DXd-THP ✓; upper triangle row T-DXd-THP / column T-DXd 2.73 (1.70 to 4.38) is direct ✓.
Spot-checks (nmakit/tables/league_table.csv): T-DXd / Anthracycline-THP 0.59 (0.37 to 0.94) ✓; TH / T-DM1 0.43 (0.19 to 0.95) ✓; HP / TP 0.57 (0.28 to 1.19) ✓; TCbHP / HP direct 4.34 (2.24 to 8.39) ✓. The order matches ranking.csv P-scores ✓.

## S2, rankograms (bayes_rankogram_main.png): **FAIL**

Exemplars: rankogram__xu2018_bmj_fig3.jpg (model), rankogram__barton2019_bmjopen_fig3.jpg

1. **FAIL. A panel title is clipped (row 3, panel 3).** The title reads "HP (chemotherapy-free) (SUCRA " and is cut at the panel edge (x ≈ 1510), so the SUCRA value (2%) is missing. This is the only panel where the reader cannot see the value. **Fix:** shorten all titles to "HP (chemotherapy-free): SUCRA 2%" (this also removes the stacked parentheses), or put SUCRA on a second title line in every panel. Turn off clipping of the title to the panel.
2. **The x baseline is drawn inconsistently.** Row 1 (all four panels) and row 2 (columns 1 to 3) have no x axis line, so the bars float, while the T-DXd panel and row 3 have one. Xu frames every panel. **Fix:** draw a thin baseline (0.5 pt) in every panel and keep tick labels on the bottom panels only.
3. Optional: the caption explains the bars versus line encoding, which is acceptable. A two-item key ("Rank probability", "Cumulative") would let the figure stand alone.

Spot-checks (bayes_or_vs_ref_main.csv P_best, bayes_sucra_main.csv): rank 1 bar for T-DXd-THP is about 0.48 = 0.482 ✓; T-DM1 is about 0.25 = 0.246 ✓; SHR-A1811 is about 0.12 = 0.119 ✓; THP is about 0.11 = 0.112 ✓. The SUCRA titles 86/79/74/68/63/58/47/29/27/18 match ✓, and 2 is not visible (finding 1).

## S3, node splitting (bayes_nodesplit_main.png): **PASS**

Exemplars: nodesplit__handel2023_bmj_fig5.jpg, nodesplit__xu2018_bmj_fig4.jpg

1. **Not fixed from round 1: no statement of direction.** All comparisons are now written "X vs Y", but neither the figure nor the caption says that an OR above 1 favours the first-named regimen. **Fix:** add to the caption: "An odds ratio above 1 favours the first-named regimen."
2. Optional (carried over): the P value is embedded in each bold comparison header. Handel uses a right-hand "P value" column aligned on the Indirect row. The "Odds ratio (95% CrI)" header floats one row above the first group, with no left-hand "Comparison" header. The null line runs through the header area to the top edge, and the bottom 8% is empty. **Fix:** put the headers on one row, start the null line at the first group, and trim the bottom.

Spot-checks (bayes_nodesplit_main.txt, log OR → OR): THP vs TCbHP direct 0.12 → 1.13 ✓, with orientation matching d.TCbHP.THP; THP vs HP indirect lower limit 0.081 → 1.08 ✓; TH vs HP network 0.86 → 2.36 ✓; P values 0.745/0.846/0.742/0.744 → 0.75/0.85/0.74/0.74 ✓. The text's "all P>0.73" is consistent ✓. The network OR for THP vs TCbHP, 1.16, agrees with Fig 3 (1.32/1.14) ✓.

## S4, comparison-adjusted funnel (figS3_funnel.png): **FAIL**

Exemplars: funnel__deng2023_bmjopen_fig5.jpg, funnel__guo2023_frontcardiovascmed_fig9.jpg

1. **FAIL. The caption still does not say how comparisons were oriented (not fixed from round 1).** A comparison-adjusted funnel plot and its Egger test can only be read for asymmetry if every comparison is oriented the same way. The nmakit report states that comparisons were "oriented by ranking", but the caption does not say so, and a methods reviewer will ask. **Fix:** add to the caption: "Comparisons are oriented so that the higher-ranked regimen (by P-score) is the first treatment."
2. **About 11 of 22 points lie exactly on OR = 1 (the central column), and nothing explains them.** These are comparisons informed by a single trial, which are centred at zero by construction and carry no information about asymmetry. A reader will think the plot is suspiciously symmetric. **Fix:** add to the caption: "Points on the null line are comparisons informed by a single trial." Better, also draw these points with an open symbol and state how many there are. (Deng distinguishes points by marker shape.)
3. **The tick labels are at the floor.** The digits are 38 px tall at 600 dpi, or about 6.3 pt font on the 4.5 in canvas. The figure is placed at 65% width (4.1 in in the draft PDF), which shrinks them to about 5.7 pt. **Fix:** set the ticks to 7 pt, and the Egger label and axis titles to 8 pt.
4. Optional (carried over): the file name "figS3_funnel.png" is labelled supplementary figure S4. Rename the file to avoid mix-ups at submission.

Spot-checks: Egger P = 0.57 matches the text ✓. The axis is log scale and the reference line is at 1 ✓. The dashed pseudo 95% region is present ✓.

## S5, MCMC trace (bayes_trace_main.png): **PASS**

Exemplars: trace__guo2023_frontcardiovascmed_fig7.jpg, trace__he2025_frontmed_fig5.jpg

Round 1 items fixed: "10 000" with a thin space, and the true minus on ticks.

1. Optional (carried over): the y tick spacing varies between panels ("2.5 / 0 / −2.5 / −5" for T-DXd and "1.5 / 1 / 0.5" for the heterogeneity SD, against integers elsewhere). **Fix:** use integer breaks on the log OR panels where the range allows.
2. Optional (carried over): the chain legend is centred under the grid while the bottom-right cell is empty. Move the legend into that cell. Chains are identified by colour only, which is acceptable because the overlapping band is the message.
3. Optional: "log OR" in the panel titles is not defined in the caption. Add "OR=odds ratio".

Spot-checks: the 10 basic parameters and the heterogeneity SD are all present ✓. Every panel shows R-hat 1.00, consistent with the text ✓. The T-DXd vs Anthracycline-THP trace is centred near −0.54 = ln 0.58 ✓, T-DXd-THP near 0.47 = ln 1.60 ✓, and TH vs HP near 0.86 (node split) ✓.

---

## Summary

| Figure | Verdict | Findings |
|---|---|---|
| Fig 1 PRISMA flow (prisma_flow.png) | FAIL | 4 (1 FAIL) |
| Fig 2 Network (fig1_network.png) | PASS | 3 (all optional) |
| Fig 3 Forest vs anthracycline-THP (bayes_forest_main.png) | PASS | 4 |
| Fig 4 Sensitivity forest (sensitivity_forest.png) | PASS | 3 |
| Fig 5 RoB 2 traffic light (rob2_traffic_light.png) | PASS | 3 |
| S1 League table (fig2_league.png) | FAIL | 4 (1 FAIL) |
| S2 Rankograms (bayes_rankogram_main.png) | FAIL | 3 (1 FAIL) |
| S3 Node splitting (bayes_nodesplit_main.png) | PASS | 2 |
| S4 Funnel (figS3_funnel.png) | FAIL | 4 (1 FAIL) |
| S5 MCMC trace (bayes_trace_main.png) | PASS | 3 (all optional) |
