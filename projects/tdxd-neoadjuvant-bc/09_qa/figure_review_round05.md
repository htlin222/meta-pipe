# Figure review, round 5

Project: tdxd-neoadjuvant-bc. Reviewer: independent figure editor (BMJ house style) who did not make the figures. Date: 2026-12-08.

Inputs: the 10 PNGs in `07_manuscript/figures/`, each viewed at full size, with crops for zoom; captions in `07_manuscript/figures.qmd`; `07_manuscript/03_results.qmd` and `02_methods.qmd`; `06_analysis/tables/` (bayes_or_vs_ref_main, bayes_sucra_main, sensitivity_summary, bayes_nodesplit_main.txt); `06_analysis/nmakit/tables/` (league_table.csv, effects_vs_reference.csv, ranking.csv) and `nmakit/report.md`; `06_analysis/prisma_spec.yaml`; `05_extraction/nma_input.csv`; `05_extraction/rob_and_tdxd/rob2.csv`; `09_qa/figure_qc_round05.json`; and the round 1 to 4 reviews. Each figure was compared side by side with the exemplars of its type in `bench2/`.

How sizes were measured: text size is the ink height of capitals or digits in pixels, converted to font size (cap or digit height is about 0.72 em), at the file's own dpi. The floor is 6 pt with the figure printed at 7.1 in, or at its native width if that is smaller. In the network graph, node size was measured by segmenting the node fill (pixel area and equivalent diameter) and edge width by twice the maximum of the distance transform of the stroke mask, sampled at 13 points along the middle third of each edge.

Verdict rule: FAIL means a journal editor or reader would object. Items marked "optional" are suggestions only. Unmarked findings under a PASS should be fixed but would not block acceptance.

Raster QC (figure_qc_round05.json): all 10 files pass; the only warning is fig1_network.png, "excess blank margin: right 18%". The four Bayesian forest and trace figures are 2130 px wide at 300 dpi (7.1 in); the network, league and funnel are 600 dpi.

---

## Status of round 4 items

| Round 4 item | Status |
|---|---|
| **Fig 2 network: caption says proportional, drawing was square-root with offset (FAIL)** | **Fixed (redrawn, option a).** Node area now tracks patients: area/patients is 38.4 (TCbHP, 1462) to 44.1 (SHR-A1811, 87) px² per patient; TCbHP/SHR-A1811 area ratio 14.6 for a patient ratio of 16.8. A fit of diameter on √n gives d = 6.82·√n + 6.4 px, an offset of 6.4 px (0.27 mm at 600 dpi), which is anti-aliasing scale and negligible. Edge widths are 12.6 px for every 1-trial edge (10 of 10), 25.2 px for every 2-trial edge (4 of 4) and 37.7 px for the 3-trial HP–THP edge: exactly 1 : 2 : 3. The caption is now true. |
| Fig 3: favours labels above the axis; null line stops short | **Not fixed** (carried, Fig 3 item 1). |
| Fig 4: favours labels differ from Fig 3 | **Not fixed** (carried, Fig 4 item 1). |
| S1: "Anthracy-" / "cline-THP" break | **Not fixed** (carried, S1 item 1). |
| S1 optional 3: "unrounded lower bound just below 1" | **Round 4 was wrong on the fact.** The unrounded bound is just *above* 1 (see S1 item 2). |
| S3: null line through header; no left header | **Fixed.** A "Comparison and source" header now shares the row with "Odds ratio (95% CrI)", and the null line starts below that header row (y = 136 px, header at about 98 px). |
| S5: caption did not define log OR, SD, chains, iterations | **Fixed.** The caption now gives four chains of 50 000 iterations after 5000 adaptation, thinning by 10, and defines log OR and SD; this matches 02_methods.qmd and the 5000 to 55 000 x axis. |

---

## Fig 1, PRISMA flow (prisma_flow.png): **PASS**

Exemplars: prisma__raudasoja2025_bmjmed_fig1.jpg, prisma__karlsson2024_bmj_fig1.jpg

1. Optional (carried): "Biosimilar, or intravenous vs subcutaneous route (n = 8)" wraps with a hanging indent and the counts are run-in at the line end. Raudasoja uses a right-aligned count column. **Fix:** "Biosimilar or route comparison (n = 8)" on one line, or a count column.
2. Optional (carried): figure "Regulatory label" vs caption "the pertuzumab label". **Fix:** "Pertuzumab label" in the figure.
3. Optional (carried): "No observed pCR counts (I-SPY2)" in the exclusion box and "I-SPY2.2" in Included are different trials with near-identical names. **Fix:** "(I-SPY2, Clark 2021)".
4. Optional (carried): the other-methods column has no "reports sought / assessed" boxes (PRISMA 2020 template has them); the connector runs straight to Included. Acceptable because it is one registry record.
5. Optional: prisma_spec.yaml still carries `included_reports: 37` and `included_studies: 15`, while the drawn box says 16 studies and 38 reports and records. The drawing is right (15 database studies + TALENT; 37 reports + 1 record); update or remove the stale keys so a future rebuild cannot regress.

Spot-checks: 229 + 461 = 690; 690 − 198 = 492 ✓; 492 − 415 = 77 ✓; reasons 8 + 8 + 5 + 4 + 4 + 1 = 30 studies ✓; 45 − 30 = 15 studies + TALENT = 16 ✓; 77 − 40 = 37 reports + 1 record = 38 ✓; 14 trials, 31 arms, 5471 patients match nma_input.csv (31 rows, n sum 5471) ✓; text "690 records ... 492 ... 198 duplicates" ✓. Box text about 8.5 pt at 7.1 in ✓. Colour fills are header decoration only; greyscale is fine.

## Fig 2, network graph (fig1_network.png): **PASS**

Exemplars: network__karlsson2024_bmj_fig2.jpg, network__cipriani2018_lancet_fig2.jpg

The round 4 FAIL is resolved: node area ∝ patients and line width ∝ trials, as the caption says (measurements in the status table).

1. Optional: the caption says "Node size is proportional". Since the drawing is area-proportional, "Node area" removes any ambiguity (some readers take "size" as diameter). Cipriani uses "size", so this is optional.
2. Optional (carried, QC WARN): 18% of the canvas is blank on the right and 9% at the top. Placed at 90% of a 6.27 in text width, the graph itself occupies only about 4.2 in. **Fix:** crop to the ink with a 0.1 in pad.
3. Optional (carried): the HP–TP edge crosses the thick TH–THP edge just above TH (crop checked). **Fix:** swap the TH and TP ring positions, or bend HP–TP outside the ring.
4. Optional (carried): node labels are 11.5 pt at the native 6.5 in (measured cap height 69 px at 600 dpi), the largest text in the set (others 7 to 9 pt). **Fix:** 9 pt, which also frees the space in item 2.

Spot-checks (nma_input.csv): patient totals TCbHP 1462, THP 1308, Anthracycline-THP 687, HP 584, T-DM1+P 324, T-DXd-THP 321, T-DXd 286, TH 217, T-DM1 99, TP 96, SHR-A1811 87, and the node areas are in the same order ✓; all 15 edges present, none extra ✓; HP–THP (NeoSphere, WSG-ADAPT HER2+/HR−, WSG-TP-II) = 3 trials, thickest ✓; Anthracycline-THP–TCbHP (TRAIN-2, TRYPHAENA), TCbHP–THP (HELEN-006, neoCARHP), TCbHP–T-DM1+P (KRISTINE, Neo-peaks), TH–THP (NeoSphere, PEONY) = 2 ✓; T-DXd nodes connect only to each other and Anthracycline-THP ✓. One hue for nodes, black edges: greyscale-safe ✓.

## Fig 3, forest vs anthracycline-THP (bayes_forest_main.png): **PASS**

Exemplars: nmaforest__yao2024_bmj_fig3.jpg, nmaforest__cipriani2018_lancet_fig3.jpg

1. (Carried from rounds 3 and 4.) The favours labels sit between the last row and the axis, and the null line stops about 0.2 in above the axis line. Yao puts the favours labels under the tick labels and runs the null line to the axis. **Fix:** move "Favours anthracycline-THP" | "Favours regimen" below the tick labels and extend the null line to the axis.
2. Optional (carried): bottom 11% of the canvas is blank. **Fix:** trim.
3. Optional (carried): axis title "Odds ratio for pCR (log scale)" vs "Odds ratio (log scale)" in Fig 4 and S3. **Fix:** one wording.
4. Optional (carried; also Fig 4 and S3): in this bold sans the capital I and lower-case l are the same glyph, so the header reads "Crl" (zoomed crop confirms). **Fix:** use a typeface with a serifed I, or check at proof.

Spot-checks (bayes_or_vs_ref_main.csv, bayes_sucra_main.csv): T-DXd-THP 1.599 (0.715 to 3.515) → 1.60 (0.72 to 3.52), SUCRA 86 ✓; T-DM1 1.300 (0.412 to 4.375) → 1.30 (0.41 to 4.37), SUCRA 74 ✓; TH 0.546 (0.215 to 1.489) → 0.55 (0.22 to 1.49), SUCRA 27 ✓; HP 0.233 (0.100 to 0.537) → 0.23 (0.10 to 0.54), SUCRA 2 ✓; reference SUCRA 58 ✓. Text "1.60 (95% credible interval 0.72 to 3.52)", "0.58, 0.26 to 1.30", "0.23 ... 0.10 to 0.54" ✓. Row labels 8.7 pt, tick digits 21 px at 300 dpi = 7.0 pt, favours labels about 7 pt ✓.

## Fig 4, sensitivity forest (sensitivity_forest.png): **PASS**

Exemplars: sensitivity__raudasoja2025_bmjmed_fig3.jpg, sensitivity__xiang2022_jamanetwopen_fig4.jpg

1. (Carried from rounds 3 and 4.) Favours labels differ from Fig 3: two lines each, "Favours / anthracycline-THP" and "Favours / T-DXd regimen", vs one line and "Favours regimen" in Fig 3. Two forests of the same contrast against the same reference should match. **Fix:** one-line labels, placed below the ticks, with the same wording as Fig 3 (with "T-DXd regimen" on the right is fine if Fig 3 uses "regimen").
2. Optional (carried): the plot panel is about 35% of the width. **Fix:** shorter group headers and a wider panel; add the space in "Half-normal(0, 0.5)".
3. Optional (carried): add a SUCRA column (sensitivity_summary.csv has it).
4. Optional (carried): ticks 0.25, 0.5, 1, 2, 4 vs Fig 3's 0.1, 0.2, 0.5, 1, 2, 5.

Spot-checks (sensitivity_summary.csv): evaluable denominators T-DXd-THP 1.60 (0.76 to 3.45) ✓; excluding counts derived from percentages T-DXd 0.59 (0.26 to 1.35) ✓; Turner 2015 T-DXd-THP 1.60 (0.84 to 3.05) ✓; fixed effect T-DXd 0.59 (0.42 to 0.81) ✓; T-DXd row correctly absent when the monotherapy arm is excluded ✓; nine sensitivity groups plus the main analysis = ten, as the caption and text say ✓. Filled vs open squares read in greyscale ✓. Text 7 to 8.7 pt ✓.

## Fig 5, RoB 2 traffic light (rob2_traffic_light.png): **PASS**

Exemplars: rob2traffic__cheung2025_bmjopen_fig2.jpg, rob2traffic__skains2025_jamanetwopen_fig2.jpg

1. Optional (carried): the legend is a text line; Cheung and robvis repeat the grid symbols in the legend. **Fix:** draw a small symbol before each judgement.
2. Optional (carried): the three-line domain key duplicates the caption (about 8% of the height). **Fix:** drop it, or keep only the legend line.
3. Optional: the legend uses an en dash ("– some concerns") while the caption and the grid use a minus sign (−). **Fix:** use the same character as the symbol.

Spot-checks (rob2.csv): KRISTINE L/L/L/SC/L → SC ✓; PREDIX HER2 SC/L/L/SC/L → SC ✓; SHR-A1811 (Li 2025) SC/L/SC/SC/SC → SC ✓; WSG-ADAPT HER2+/HR− SC/L/L/SC/SC → SC ✓; DESTINY-Breast11 T-DXd alone SC/L/L/L/SC → SC, T-DXd-THP all Low ✓; 15 rows; I-SPY2 and WSG-ADAPT-TP correctly absent; "low risk in three trials" pattern (Neo-peaks, PEONY, DB-11 T-DXd-THP) matches the text ✓. Symbol plus tone works in greyscale; no colour words in the caption ✓.

## S1, league table, frequentist (fig2_league.png): **PASS**

Exemplars: league__karlsson2024_bmj_fig4.jpg, league__cipriani2018_lancet_fig4.jpg

1. (Carried from round 4.) The diagonal label is still broken mid-word as "Anthracy-" / "cline-THP". In a name that already contains a hyphen, the added hyphen reads as part of the name. The other breaks ("T-DXd-" / "THP", "SHR-" / "A1811") are at real hyphens. **Fix:** break as "Anthracycline-" / "THP"; if it does not fit at 7 pt, set this one label at 6.5 pt.
2. The bold rule is applied to the printed interval, not the estimate, and the caption does not say so. effects_vs_reference.csv gives T-DXd-THP versus Anthracycline-THP log OR 0.4700 (SE 0.2387), lower bound 0.00208, i.e. OR 1.60 (1.002 to 2.55), z = 1.97, P = 0.049. The interval therefore excludes 1, but both cells (upper 1.60 (1.00 to 2.55), lower 0.63 (0.39 to 1.00)) are plain, because nmakit bolds "as printed" (nmakit.R line 883). A reader who recomputes will find the caption ("Estimates in bold have intervals that exclude 1") broken for the headline comparison, and nmakit/report.md lists this comparison as statistically significant while 03_results.qmd says the interval "reached 1". Round 4 said the unrounded bound was just below 1; that was wrong. **Fix:** caption "Bold indicates that the interval, rounded to two decimals, excludes 1; the T-DXd-THP versus anthracycline-THP interval has a lower limit of 1.002 and is not bold", or print three decimals for that bound. Keep the results wording ("reached 1") consistent with whichever is chosen.
3. Optional (carried): the two triangle fills differ by about 6% in greyscale luminance. **Fix:** white vs 15% grey.
4. Optional (carried): the CI line almost fills the cell in bold cells, for example "(1.47 to 3.72)".

Orientation and spot-checks (nmakit/tables/league_table.csv): row THP / column T-DXd-THP 0.80 (0.40 to 1.60) ✓; upper T-DXd-THP / T-DXd 2.73 (1.70 to 4.38), bold ✓; THP / HP direct 5.44 (3.38 to 8.74), bold ✓; T-DXd / Anthracycline-THP network 0.59 (0.37 to 0.94), bold ✓; TP / HP direct 1.70 (0.72 to 4.05), plain ✓. Regimen order follows P-scores in ranking.csv (0.901 ... 0.008) ✓. Upper-triangle cells = the 15 edges of Fig 2 ✓. Diagonal labels 7.1 pt bold ✓.

## S2, rankograms (bayes_rankogram_main.png): **PASS**

Exemplars: rankogram__xu2018_bmj_fig3.jpg, rankogram__barton2019_bmjopen_fig3.jpg

1. Optional (carried): a two-item key (bar, line) in the empty bottom-right cell would let the figure stand alone.
2. Optional (carried): inner panels have a thin grey baseline and outer panels a black axis with ticks.

Spot-checks: rank 1 bars T-DXd-THP 0.48 (P_best 0.482; text "48%") ✓, T-DM1 0.25 (0.246) ✓, SHR-A1811 0.12 (0.119) ✓; SUCRA titles 86/79/74/68/63/58/47/29/27/18/2 match bayes_sucra_main.csv and the panel order ✓. Tick digits 20 px at 300 dpi = 6.7 pt ✓. Bars vs line read in greyscale ✓.

## S3, node splitting (bayes_nodesplit_main.png): **PASS**

Exemplars: nodesplit__handel2023_bmj_fig5.jpg, nodesplit__xu2018_bmj_fig4.jpg

Round 4 item 1 is resolved (left header added on the estimate-header row; null line starts below it).

1. Optional (carried): the P value is embedded in each group header, giving nested parentheses, "TCbHP vs HP (chemotherapy-free) (P for inconsistency = 0.75)". Handel uses a right-hand "P value" column aligned on the Indirect row. **Fix:** a P column, or "...; P=0.75".
2. Optional: the null line still stops about 0.17 in above the axis (50 px at 300 dpi), as in Fig 3. **Fix:** run it to the axis in all three forest-type figures.
3. Optional (carried): the bottom 7% is blank. **Fix:** trim.

Spot-checks (bayes_nodesplit_main.txt, log OR → OR): TCbHP vs HP direct 1.5 (0.45, 2.5) → 4.5 (1.6 to 12), shown 4.40 (1.56 to 12.08) ✓ within the text file's rounding; TH vs HP network 0.86 (0.16, 1.6) → 2.36 (1.17 to 5.0), shown 2.36 (1.17 to 5.11) ✓; THP vs TCbHP indirect 0.31 (−0.86, 1.6) → 1.36 (0.42 to 5.0), shown 1.36 (0.42 to 5.09) ✓; network THP vs TCbHP = 1.316/1.135 = 1.16, matching Fig 3 ✓. P 0.75/0.85/0.74/0.74 and the text's "all P>0.73" and comparison order ✓. Ticks 7.0 pt, rows 8.7 pt ✓. Filled/open squares and diamonds read in greyscale ✓.

## S4, comparison-adjusted funnel (figS3_funnel.png): **PASS**

Exemplars: funnel__deng2023_bmjopen_fig5.jpg, funnel__guo2023_frontcardiovascmed_fig9.jpg

1. Optional (carried): mark single-trial comparisons (on OR = 1) with an open symbol and give their number in the caption, as Deng separates point types.
2. Optional (carried): "Standard error" → "Standard error of log odds ratio".
3. Optional (carried): file name figS3_funnel.png for supplementary figure S4; rename before submission.
4. Optional: this figure, the network and the league table are set in Arial/Liberation Sans, the other seven in Inter. **Fix:** one typeface across the set.

Spot-checks: 21 trial-level comparisons in nma_input.csv (edge trial counts sum to 21) and about 20 distinct points visible, with two pairs overlapping on OR = 1 ✓; about 10 points on OR = 1, matching the 10 single-trial edges ✓; Egger P = 0.57 matches the text ✓; log x axis, reference line and dashed pseudo 95% region present ✓. Greyscale ✓. Tick text 6.2 pt native, 6.9 pt as placed (round 4; file unchanged).

## S5, MCMC trace (bayes_trace_main.png): **PASS**

Exemplars: trace__guo2023_frontcardiovascmed_fig7.jpg, trace__he2025_frontmed_fig5.jpg

Round 4 item 1 is resolved (caption now gives chains, iterations, thinning and defines log OR and SD).

1. Optional (carried): the T-DXd vs Anthracycline-THP panel uses 2.5-unit ticks (2.5, 0, −2.5, −5); the others use integers. **Fix:** integer breaks.
2. Optional (carried): the chain legend sits under the grid while the bottom-right cell is empty. **Fix:** move it into that cell. Chains are distinguished by colour only, which is acceptable for a trace plot.

Spot-checks: 10 basic parameters plus heterogeneity SD, each R-hat 1.00, matching the text ✓; T-DXd vs Anthracycline-THP centred near −0.54 = ln 0.58 ✓; TH vs HP near 0.86, as in the node-split network estimate ✓; SHR-A1811 vs TCbHP near −0.05 = ln(1.080/1.135) ✓; x axis 5000 to 55 000 matches 50 000 iterations after 5000 adaptation ✓. Tick digits 20 px at 300 dpi = 6.7 pt ✓.

---

## Summary

| Figure | Verdict | Findings |
|---|---|---|
| Fig 1 PRISMA flow (prisma_flow.png) | PASS | 5 (all optional) |
| Fig 2 Network (fig1_network.png) | PASS | 4 (all optional) |
| Fig 3 Forest vs anthracycline-THP (bayes_forest_main.png) | PASS | 4 (1 to fix, 3 optional) |
| Fig 4 Sensitivity forest (sensitivity_forest.png) | PASS | 4 (1 to fix, 3 optional) |
| Fig 5 RoB 2 traffic light (rob2_traffic_light.png) | PASS | 3 (all optional) |
| S1 League table (fig2_league.png) | PASS | 4 (2 to fix, 2 optional) |
| S2 Rankograms (bayes_rankogram_main.png) | PASS | 2 (all optional) |
| S3 Node splitting (bayes_nodesplit_main.png) | PASS | 3 (all optional) |
| S4 Funnel (figS3_funnel.png) | PASS | 4 (all optional) |
| S5 MCMC trace (bayes_trace_main.png) | PASS | 2 (all optional) |

No FAIL items this round. The round 4 blocker (network encoding vs caption) is resolved by a redraw that measures as node area ∝ patients and line width 1 : 2 : 3 ∝ trials.

Fixes recommended before submission, in order of value: (1) S1 caption, state that bold uses the rounded interval, because the headline T-DXd-THP versus anthracycline-THP frequentist interval is 1.002 to 2.55 (P = 0.049) and is not bold; (2) give Fig 3 and Fig 4 the same one-line favours labels, below the ticks, with the null line run to the axis (carried for three rounds); (3) break the S1 label as "Anthracycline-" / "THP" (carried for two rounds).
