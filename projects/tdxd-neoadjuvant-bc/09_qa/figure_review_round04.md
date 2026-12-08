# Figure review, round 4

Project: tdxd-neoadjuvant-bc. Reviewer: independent figure editor (BMJ house style) who did not make the figures. Date: 2026-12-08.

Inputs: the 10 PNGs in `07_manuscript/figures/`, each viewed at full size, with crops for zoom; captions in `07_manuscript/figures.qmd`; `07_manuscript/03_results.qmd`; `06_analysis/tables/` (bayes_or_vs_ref_main, bayes_sucra_main, sensitivity_summary, bayes_nodesplit_main.txt); `06_analysis/nmakit/tables/` (league_table.csv, ranking.csv); `06_analysis/prisma_spec.yaml`; `05_extraction/nma_input.csv`; `05_extraction/rob_and_tdxd/rob2.csv`; `09_qa/figure_qc_round04.json`; and the round 1 to 3 reviews. Each figure was compared side by side with the exemplars of its type in `bench2/`.

How sizes were measured: text size comes from the ink height of capitals or digits in pixels, converted to font size (cap or digit height is about 0.72 em). The floor is 6 pt with the figure printed at 7.1 in, or at its native width if that is smaller. Node and line sizes in the network graph were measured by segmenting the node fill and the edge strokes.

Verdict rule: FAIL means a journal editor or reader would object. Items marked "optional" are suggestions only. Unmarked findings under a PASS should be fixed but would not block acceptance.

Draft PDF note: the Typst draft is A4 with 1 in margins, so the text width is 6.27 in. Figures placed at `width=95%` print at about 5.96 in, which is 0.84 of their 7.1 in native size. The smallest text in Fig 3, Fig 4 and S3 (ticks and favours labels, about 6.7 pt at 7.1 in) is about 5.6 pt in the draft PDF. This does not affect the journal proof, which will place the figures at column or page width, but do not judge legibility from the draft PDF.

---

## Status of round 3 items

| Round 3 item | Status |
|---|---|
| **S1 league: diagonal labels about 5 pt (FAIL)** | **Fixed.** The diagonal cap height is now 43 px at 600 dpi, about 7.1 pt bold, the same as the cell values (42 px, 7.0 pt). Long names are broken across two lines. See S1, item 1, for the break in "Anthracycline". |
| Fig 3: uneven log ticks | **Fixed.** The ticks are now 0.1, 0.2, 0.5, 1, 2, 5. |
| Fig 3: favours labels inside the data area | **Partly fixed.** The labels now sit below the last row and the null line stops above them, but they are still above the axis rather than below the tick labels (see Fig 3, item 1). |
| Fig 4: null line through the header row | **Fixed.** The line now starts below the column headers. |
| Fig 4: favours labels differ from Fig 3 | **Not fixed** (see Fig 4, item 1). |
| S2: missing x baselines | **Fixed.** Every panel now has a baseline at 0. |
| S3: comparison order in the text reversed | **Fixed.** 03_results.qmd now reads "TCbHP versus HP, TH versus HP, THP versus HP and THP versus TCbHP", the same as the figure. |
| S4: tick labels at the floor | **Fixed.** The image was regenerated (17:30) and the caption placement is now `width=80%` (about 5.0 in). The digit height is 37 px at 600 dpi: 6.2 pt at the native 4.5 in and 6.9 pt as placed. |

---

## Fig 1, PRISMA flow (prisma_flow.png): **PASS**

Exemplars: prisma__raudasoja2025_bmjmed_fig1.jpg, prisma__karlsson2024_bmj_fig1.jpg

1. Optional (carried over): the exclusion reasons are run-in text with the count at the end. "Biosimilar, or intravenous vs subcutaneous route (n = 8)" wraps with a hanging indent, and the counts do not line up. Raudasoja puts the counts in a leading, right-aligned column. **Fix:** use a leading count column, or shorten the reason to "Biosimilar or route comparison (n = 8)" so that it fits on one line.
2. Optional (carried over): the figure says "Regulatory label" and the caption says "the pertuzumab label". **Fix:** use one wording, for example "Pertuzumab label" in the figure.
3. Optional: "No observed pCR counts (I-SPY2)" in the exclusion box and "I-SPY2.2" in the Included box are different trials with almost identical names. A reader scanning the diagram may think the same trial is both excluded and included. **Fix:** write "(I-SPY2, Clark 2021)" in the exclusion box.
4. Optional (carried over): the other-methods column is empty from the "Records excluded" row down to the Included row, apart from the connector.

Spot-checks (prisma_spec.yaml, 03_results.qmd): 229 + 461 = 690, and 690 − 198 = 492 ✓; 492 − 415 = 77 ✓; reasons 8 + 8 + 5 + 4 + 4 + 1 = 30 studies, matching "n = 30; 40 reports" ✓; 77 − 40 = 37 reports (35 network + 2 I-SPY2.2), plus 1 registry record = 38 ✓; 14 trials, 31 arms and 5471 patients match nma_input.csv (31 rows, n summing to 5471) ✓. The text's "Of 77 reports on 45 trials ... 14 randomised trials (35 reports)" matches ✓. Box text is 8.3 pt at 7.1 in ✓.

## Fig 2, network graph (fig1_network.png): **FAIL**

Exemplars: network__karlsson2024_bmj_fig2.jpg, network__cipriani2018_lancet_fig2.jpg

1. **FAIL. The caption misstates the encoding. Node size is not proportional to the number of patients, and line width is not proportional to the number of trials.** Measured node diameters (px at 600 dpi) are TCbHP (1462 patients) 266, THP (1308) 254, Anthracycline-THP (687) 193, HP (584) 180, T-DM1+P (324) 142, T-DXd-THP (321) 142, T-DXd (286) 136, TH (217) 122, T-DM1 (99) 94, TP (96) 93 and SHR-A1811 (87) 89. These fit diameter ≈ 32 + 6.1·√n, a square-root scale with a fixed offset. TCbHP has 16.8 times as many patients as SHR-A1811 but only 8.9 times the area and 3.0 times the diameter. Edge widths are about 21 px for one trial, 30 px for two and 37 px for three, a 1 : 1.4 : 1.75 ratio, which is √(trials) and not a 1 : 2 : 3 ratio. A reader who takes the caption at its word ("proportional") will underestimate the differences in sample size about twofold and misread the three-trial HP–THP edge as fewer than two trials' worth. Cipriani's caption says "proportional", and his figure is drawn that way. **Fix (either):** (a) redraw with node area ∝ patients (diameter ∝ √n, no offset, with a minimum only if stated) and line width ∝ trials; or (b) keep the drawing and change the caption to "Node area increases with the number of randomised patients and line width with the number of trials (both on a square root scale)". Option (a) matches the exemplars.
2. Optional (carried over, figure_qc WARN): 18% of the canvas is blank on the right and 9% at the top. **Fix:** crop to the ink with a 0.1 in pad.
3. Optional (carried over): the HP–TP edge still crosses the TH–THP edge near TH. **Fix:** swap the TH and TP positions on the ring.
4. Optional (carried over): the node labels are about 11.5 pt at the native 6.5 in, the largest text in any figure (the other figures use 7 to 9 pt). **Fix:** 9 pt, which also frees the space for item 2.

Spot-checks (nma_input.csv): all 15 edges are present and no extra edges are drawn ✓. HP–THP (3 trials) is the thickest edge, and the 2-trial edges (Anthracycline-THP–TCbHP, TCbHP–T-DM1+P, TCbHP–THP, TH–THP) are thicker than the 1-trial edges ✓. The node size order matches the patient totals ✓. The T-DXd nodes connect only to each other and to Anthracycline-THP, as the caption says ✓. The figure uses one hue and works in greyscale ✓.

## Fig 3, forest vs anthracycline-THP (bayes_forest_main.png): **PASS**

Exemplars: nmaforest__yao2024_bmj_fig3.jpg, nmaforest__cipriani2018_lancet_fig3.jpg

1. The favours labels are better placed than in round 3, but they still sit between the last data row and the axis, and the null line stops short of the axis, leaving a 0.2 in gap above the axis line at 1. In Yao the favours labels are under the tick labels and the null line runs to the axis. **Fix:** move "Favours anthracycline-THP" and "Favours regimen" below the tick labels, and extend the null line from the first row to the axis.
2. Optional (carried over): the bottom 11% of the canvas is blank below the axis title. **Fix:** trim it.
3. Optional (carried over): the axis title "Odds ratio for pCR (log scale)" differs from the "Odds ratio (log scale)" in Fig 4 and S3. **Fix:** use one wording.
4. Optional (all CrI figures): in this typeface the capital I of "CrI" has the same height and shape as a lower-case l (measured: the cap height and ascender height are both 25 px), so the header reads "Crl". **Fix:** use the typeface's disambiguation alternate (the serifed I), or check the glyph at proof.

Spot-checks (bayes_or_vs_ref_main.csv, bayes_sucra_main.csv): THP 1.316 (0.634 to 3.011) → 1.32 (0.63 to 3.01), SUCRA 79 ✓; SHR-A1811 1.080 (0.359 to 3.402) → 1.08 (0.36 to 3.40), SUCRA 63 ✓; T-DM1+P 0.841 (0.372 to 2.139) → 0.84 (0.37 to 2.14), SUCRA 47 ✓; T-DXd 0.58 (0.26 to 1.30), SUCRA 29, matching the text ✓; reference SUCRA 58 ✓. Row labels are 8.7 pt, ticks about 6.7 pt and favours labels about 6.7 pt ✓. The log axis, the "95% CrI" header, the diamond reference and the null line all match the caption ✓.

## Fig 4, sensitivity forest (sensitivity_forest.png): **PASS**

Exemplars: sensitivity__raudasoja2025_bmjmed_fig3.jpg, sensitivity__xiang2022_jamanetwopen_fig4.jpg

1. The favours labels still differ from Fig 3 (carried over from round 3). Here they are set on two lines, "Favours / anthracycline-THP" and "Favours / T-DXd regimen"; Fig 3 uses one line each and "Favours regimen". Two forest plots of the same contrast against the same reference should look the same. **Fix:** use Fig 3's treatment ("Favours anthracycline-THP" | "Favours T-DXd regimen", one line each, below the ticks once Fig 3, item 1, is done).
2. Optional (carried over): the plot panel is only about 35% of the width. **Fix:** shorten the group headers, for example "Half-normal (0, 0.5) τ prior", and widen the panel. Also add the space in "Half-normal(0, 0.5)".
3. Optional (carried over): add a "SUCRA, %" column from sensitivity_summary.csv, as in Fig 3.
4. Optional: the tick set (0.25, 0.5, 1, 2, 4) differs from Fig 3 (0.1, 0.2, 0.5, 1, 2, 5). This is defensible because the ranges differ, but 0.2, 0.5, 1, 2, 5 would cover these data and match Fig 3.

Spot-checks (sensitivity_summary.csv): fixed effect T-DXd-THP 1.60 (1.16 to 2.20) ✓; excluding China-only trials T-DXd-THP 1.61 (0.54 to 4.88) ✓; Turner 2012 T-DXd 0.59 (0.33 to 1.04) ✓; excluding response-adapted trials T-DXd 0.58 (0.20 to 1.80) ✓; the T-DXd row is correctly absent when the monotherapy arm is excluded ✓. The text's "1.60 or 1.61 in all ten analyses" and "upper limits of about 4.9" (4.81 and 4.88) match ✓. Filled and open squares read in greyscale ✓. Text is 7 to 8.7 pt ✓.

## Fig 5, RoB 2 traffic light (rob2_traffic_light.png): **PASS**

Exemplars: rob2traffic__cheung2025_bmjopen_fig2.jpg, rob2traffic__skains2025_jamanetwopen_fig2.jpg

1. Optional (carried over): the legend is a text line. Cheung and robvis draw the legend with the grid symbols themselves. **Fix:** put a small circle, identical to the grid symbol, in front of each judgement label.
2. Optional (carried over): the three-line domain key at the bottom duplicates the caption. **Fix:** drop it (it is about 8% of the height). Adding the year to each label and sorting by year, as Cheung does, would also help.

Spot-checks (rob2.csv): TRYPHAENA SC/L/L/SC/SC → SC ✓; WSG-TP-II SC/L/SC/SC/L → SC ✓; HELEN-006 L/L/L/SC/L → SC ✓; DESTINY-Breast11 T-DXd alone SC/L/L/L/SC → SC ✓; DESTINY-Breast11 T-DXd-THP, Neo-peaks and PEONY all Low ✓. There are 15 rows, and I-SPY2 and WSG-ADAPT-TP are correctly absent. This matches the text ✓. Labels are 7.0 pt, symbol plus tone works in greyscale, and the caption uses no colour words ✓.

## S1, league table, frequentist (fig2_league.png): **PASS**

Exemplars: league__karlsson2024_bmj_fig4.jpg, league__cipriani2018_lancet_fig4.jpg

The round 3 FAIL is resolved. The diagonal labels are now 7.1 pt bold, the same size as the cell values, and white on dark blue, so they read as the row and column keys, as in Karlsson.

1. The anthracycline label is broken mid-word, as "Anthracy-" / "cline-THP". In a regimen name that already contains a hyphen, the added hyphen reads as part of the name. Round 3 asked for "Anthracycline-" / "THP". The other breaks ("T-DXd-" / "THP", "SHR-" / "A1811") are at the real hyphens and are fine. **Fix:** break after "Anthracycline-". If that does not fit at 7 pt, reduce this label alone to 6.5 pt or use "Anthra-cycline-THP" with no hyphen added at the break.
2. Optional (carried over): the lower-triangle and upper-triangle fills differ by only 6% in greyscale luminance (229 vs 215). **Fix:** use white versus 15% grey.
3. Optional: the direct estimate T-DXd-THP versus Anthracycline-THP, 1.60 (1.00 to 2.55), is not bold because its unrounded lower bound is just below 1. The text explains this, but a reader of the figure alone will see an interval printed from 1.00 and not in bold. **Fix:** add "bold is assigned before rounding" to the caption, or print three decimals for that bound.
4. Optional (carried over): the CI line almost fills the cell in bold cells, for example "(1.47 to 3.72)".

Orientation check: both triangles read row versus column, as the legend says. Row THP / column T-DXd-THP 0.80 is THP versus T-DXd-THP ✓; upper row T-DXd-THP / column T-DXd 2.73 (1.70 to 4.38) is the direct DESTINY-Breast11 estimate ✓.
Spot-checks (nmakit/tables/league_table.csv): TH / THP network 0.43 (0.27 to 0.67), bold ✓; TCbHP / HP direct 4.34 (2.24 to 8.39), bold ✓; TP / Anthracycline-THP 0.43 (0.18 to 0.98), bold ✓; TH / HP direct 2.17 (0.95 to 4.97), not bold ✓. The regimen order matches the P-scores in ranking.csv (0.901, 0.805, 0.755 … 0.008) ✓. The upper-triangle cells match the 15 edges in Fig 2 ✓.

## S2, rankograms (bayes_rankogram_main.png): **PASS**

Exemplars: rankogram__xu2018_bmj_fig3.jpg, rankogram__barton2019_bmjopen_fig3.jpg

The round 3 baseline item is resolved.

1. Optional (carried over): a two-item key ("Rank probability" bar, "Cumulative probability" line) in the empty bottom-right cell would let the figure stand alone. The caption explains the bars and the line without referring to colour.
2. Optional: the inner panels draw the baseline as a thin grey line, and the outer panels as a black axis with ticks. This is the usual facet convention, but one weight throughout would look tidier.

Spot-checks (bayes_or_vs_ref_main.csv, bayes_sucra_main.csv): the rank 1 bars are 0.48 for T-DXd-THP (P_best 0.482, matching the text's "48% probability") ✓, 0.11 for THP (0.112) ✓ and 0.25 for T-DM1 (0.246) ✓. The cumulative line for T-DXd-THP at rank 2 is about 0.67 = 0.48 + 0.19 ✓. The SUCRA titles 86/79/74/68/63/58/47/29/27/18/2 match, and the panel order follows SUCRA ✓. Ticks and titles are 7.0 pt ✓. Bars against a line read in greyscale ✓.

## S3, node splitting (bayes_nodesplit_main.png): **PASS**

Exemplars: nodesplit__handel2023_bmj_fig5.jpg, nodesplit__xu2018_bmj_fig4.jpg

The text order now matches the figure (round 3, item 1).

1. The null line still runs from the top edge of the canvas through the header area (carried over), while Fig 3 and Fig 4 now start it at the first row. The "Odds ratio (95% CrI)" header floats one row above the first group header, and there is no left-hand header. **Fix:** put a "Comparison" header and the estimate header on one row, and start the null line at the first "Direct" row.
2. Optional (carried over): the P value is embedded in each group header, which gives nested parentheses: "TCbHP vs HP (chemotherapy-free) (P for inconsistency = 0.75)". Handel uses a right-hand "P value" column. **Fix:** move P to its own column, aligned on the Indirect row, or write "TCbHP vs HP (chemotherapy-free); P=0.75".
3. Optional: the bottom 9% and the top 7% are blank. **Fix:** trim them.

Spot-checks (bayes_nodesplit_main.txt, log OR → OR): THP vs HP direct 1.8 (1.1 to 2.7) → 6.05 (3.00 to 14.9), shown as 6.16 (3.02 to 14.61), which agrees within the text file's rounding ✓; TH vs HP direct 0.80 (−0.51 to 2.2) → 2.23 (0.60 to 9.0), shown as 2.22 (0.60 to 8.81) ✓; THP vs TCbHP direct 0.12 (−0.53 to 0.81) → 1.13 (0.59 to 2.25) ✓. The network estimates agree with Fig 3: THP vs HP 1.316/0.2335 = 5.64 (figure 5.67) ✓; TCbHP vs HP 1.135/0.2335 = 4.86 ✓. The P values 0.75/0.85/0.74/0.74 and the text's "all P>0.73" agree ✓. Ticks are about 7 pt and rows 8.7 pt ✓.

## S4, comparison-adjusted funnel (figS3_funnel.png): **PASS**

Exemplars: funnel__deng2023_bmjopen_fig5.jpg, funnel__guo2023_frontcardiovascmed_fig9.jpg

The round 3 tick-size item is resolved (6.2 pt native, 6.9 pt as placed).

1. Optional (carried over): draw the single-trial comparisons (on OR = 1) with an open symbol and the multi-trial comparisons filled, and give their number (10 of 21) in the caption, as Deng separates point types by marker.
2. Optional: the y axis title "Standard error" does not say of what. **Fix:** "Standard error of log odds ratio".
3. Optional (carried over): the file is named "figS3_funnel.png" but is supplementary figure S4. **Fix:** rename it before submission.

Spot-checks: there are 21 points, which matches the 21 trial-level pairwise comparisons in nma_input.csv (the edge-trial counts sum to 21) ✓; about 10 points lie on OR = 1, matching the 10 single-trial edges ✓; Egger P = 0.57 matches the text ✓; the log x axis, the reference line at 1 and the dashed pseudo 95% region are present ✓. The figure is greyscale ✓.

## S5, MCMC trace (bayes_trace_main.png): **PASS**

Exemplars: trace__guo2023_frontcardiovascmed_fig7.jpg, trace__he2025_frontmed_fig5.jpg

1. The caption does not define "log OR", "SD" or the regimen abbreviations, and it does not give the number of chains, the burn-in or the iterations shown (carried over as optional in round 3; raised here because every other caption defines its abbreviations). **Fix:** add "Four chains; iterations 5000 to 55 000 after burn-in. OR=odds ratio; SD=standard deviation; regimen abbreviations as in @fig-network."
2. Optional (carried over): the T-DXd vs Anthracycline-THP panel uses 2.5-unit ticks (2.5, 0, −2.5, −5), while the other log OR panels use integers. **Fix:** use integer breaks.
3. Optional (carried over): the chain legend is centred under the grid while the bottom-right cell is empty. **Fix:** move the legend into that cell. Chains are identified by colour only, which is acceptable for a trace plot.

Spot-checks: all 10 basic parameters and the heterogeneity SD are present, each with R-hat 1.00, matching the text's "potential scale reduction factor 1.00" ✓. T-DXd-THP vs Anthracycline-THP is centred near 0.47 = ln 1.60 ✓; HP vs TCbHP near −1.58 = ln(0.2335/1.135) ✓; the heterogeneity SD band is centred near 0.25, the median in the text ✓. Ticks are about 6.7 pt and titles 7 pt ✓. Regimen names match the other figures ✓.

---

## Summary

| Figure | Verdict | Findings |
|---|---|---|
| Fig 1 PRISMA flow (prisma_flow.png) | PASS | 4 (all optional) |
| Fig 2 Network (fig1_network.png) | **FAIL** | 4 (1 FAIL, 3 optional) |
| Fig 3 Forest vs anthracycline-THP (bayes_forest_main.png) | PASS | 4 (1 to fix, 3 optional) |
| Fig 4 Sensitivity forest (sensitivity_forest.png) | PASS | 4 (1 to fix, 3 optional) |
| Fig 5 RoB 2 traffic light (rob2_traffic_light.png) | PASS | 2 (all optional) |
| S1 League table (fig2_league.png) | PASS | 4 (1 to fix, 3 optional) |
| S2 Rankograms (bayes_rankogram_main.png) | PASS | 2 (all optional) |
| S3 Node splitting (bayes_nodesplit_main.png) | PASS | 3 (1 to fix, 2 optional) |
| S4 Funnel (figS3_funnel.png) | PASS | 3 (all optional) |
| S5 MCMC trace (bayes_trace_main.png) | PASS | 3 (1 to fix, 2 optional) |

Blocker for round 5: the network graph's size encoding does not match its caption (Fig 2, item 1). The fastest fix is the caption wording; redrawing with area ∝ patients and width ∝ trials is the better fix. The highest-value non-blocking fixes are to give Fig 3 and Fig 4 the same favours labels, placed below the ticks; break the S1 label as "Anthracycline-" / "THP"; start the S3 null line at the first row; and define the abbreviations in the S5 caption.
