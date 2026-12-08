# Figure review, round 3

Project: tdxd-neoadjuvant-bc. Reviewer: independent figure editor (BMJ house style) who did not make the figures. Date: 2026-12-08.

Inputs: the 10 PNGs in `07_manuscript/figures/`, each viewed at full size; captions in `07_manuscript/figures.qmd`; `07_manuscript/03_results.qmd`; `06_analysis/tables/` (bayes_or_vs_ref_*, bayes_sucra_main, sensitivity_summary, bayes_nodesplit_main.txt), `06_analysis/nmakit/tables/` (league_table.csv, ranking.csv); `05_extraction/nma_input.csv`; `05_extraction/rob_and_tdxd/rob2.csv`; `06_analysis/prisma_spec.yaml`; `09_qa/figure_qc_round03.json`; `09_qa/figure_review_round01.md` and `figure_review_round02.md`. Each figure was compared side by side with the exemplars of the same type in `bench2/`.

How text size was measured: I measured the ink height of digits or capitals in pixels and converted it to font size (cap or digit height is about 0.72 em). The legibility floor is 6 pt with the figure printed at 7.1 in, or at its native width if that is smaller.

Verdict rule: FAIL means a journal editor or reader would object. Items marked "optional" are suggestions only. Unmarked findings under a PASS should be fixed but would not block acceptance.

---

## Status of round 2 FAIL items

| Round 2 FAIL | Status |
|---|---|
| Fig 1 PRISMA: 40 reports vs reasons summing to 30 | **Fixed.** The box now reads "Studies excluded (n = 30; 40 reports)", and the reasons sum to 30 studies. |
| S1 league: cell text about 5.2 pt | **Fixed for the cells** (now about 7.0 pt). **New FAIL:** the diagonal regimen labels are now the smallest text in the figure (see S1). |
| S2 rankogram: clipped "HP (chemotherapy-free)" title | **Fixed.** Titles are now on two lines ("HP (chemotherapy-free)" / "SUCRA 2%"). |
| S4 funnel: caption gave no orientation | **Fixed in the caption.** The caption now states the orientation and explains the points at an odds ratio of 1. The image itself was not regenerated (time stamp 17:06), so the round 2 tick size item remains. |

Other round 2 items now fixed: the PRISMA caption defines pCR and T-DXd; Fig 3 uses lower case "anthracycline-THP" in its favours label, and its null line now starts at the first row; P-score is defined in the S1 caption, and the in-figure footnote is gone; the S3 caption says which regimen an odds ratio above 1 favours; the RoB row "WSG-ADAPT HER2+/HR−" matches the analysis name, and the RoB legend uses the true minus.

---

## Fig 1, PRISMA flow (prisma_flow.png): **PASS**

Exemplars: prisma__raudasoja2025_bmjmed_fig1.jpg, prisma__karlsson2024_bmj_fig1.jpg

1. Optional: the exclusion reasons are run-in text with the count at the end, so "Biosimilar, or intravenous vs subcutaneous route (n = 8)" wraps with a hanging indent, and the counts do not line up. Raudasoja puts the counts in a right-aligned bold column in front of the reasons ("8  Biosimilar, or intravenous vs subcutaneous route"). **Fix:** use a leading, right-aligned count column.
2. Optional (carried over): the other-methods column still goes straight from identification to the Included box, and the column is empty from the "Records excluded" row down to "Included" apart from the connector. **Fix:** add "Reports assessed for eligibility (n = 1); included (n = 1)" to the box, or narrow the column by about 20%.
3. Optional: the figure says "Regulatory label" and the caption says "the pertuzumab label". Use one wording.

Spot-checks (prisma_spec.yaml, 03_results.qmd): 229 + 461 = 690 ✓; 690 − 198 = 492 ✓; 492 − 415 = 77 ✓; 45 − 30 = 15 studies (14 NMA + I-SPY2.2), plus TALENT = 16 ✓; 77 − 40 = 37 reports (35 NMA + 2 I-SPY2.2), plus 1 registry record = 38 ✓; 8 + 8 + 5 + 4 + 4 + 1 = 30 ✓; 5471 patients and 31 arms match nma_input.csv ✓. The text, "Of 77 reports on 45 trials ... 14 randomised trials (35 reports)", matches ✓. Text is about 8.5 pt at 7.1 in ✓.

## Fig 2, network graph (fig1_network.png): **PASS**

Exemplars: network__karlsson2024_bmj_fig2.jpg, network__cipriani2018_lancet_fig2.jpg

1. Optional (carried over, figure_qc WARN): 18% of the canvas is blank on the right and 9% at the top, so the network sits left of centre. **Fix:** crop to the ink with a 0.1 in pad.
2. Optional (carried over): the HP–TP edge crosses the TH–THP edge. **Fix:** swap the TH and TP positions on the ring.
3. Optional: the node labels are about 13 pt at native width, the largest text of any figure. At the same placement the other figures use 7 to 9 pt. **Fix:** 9 to 10 pt, which also frees the space for item 1.

Spot-checks (nma_input.csv): HP–THP has 3 trials (NeoSphere, WSG-ADAPT HER2+/HR−, WSG-TP-II) and is the thickest edge ✓. TCbHP–Anthracycline-THP (TRAIN-2, TRYPHAENA), TCbHP–T-DM1+P (KRISTINE, Neo-peaks), TCbHP–THP (HELEN-006, neoCARHP) and TH–THP (NeoSphere, PEONY) have 2 trials each and are drawn thicker than the 1-trial edges ✓. The NeoSphere four-arm edges (TH–TP, HP–TP, THP–TP, HP–TH) are all present ✓. Node sizes: TCbHP has 1462 patients and is the largest node, then THP with 1308 ✓; SHR-A1811 (87), TP (96) and T-DM1 (99) are the smallest ✓. The T-DXd nodes connect only to each other and to Anthracycline-THP, as the caption says ✓. The encoding uses one hue with size and width, so it works in greyscale ✓.

## Fig 3, forest vs anthracycline-THP (bayes_forest_main.png): **PASS**

Exemplars: nmaforest__yao2024_bmj_fig3.jpg, nmaforest__cipriani2018_lancet_fig3.jpg

1. The favours labels still sit inside the data area (carried over from rounds 1 and 2). They are between the HP row and the axis line, and the null line runs between them. Yao puts them below the tick labels. **Fix:** move "Favours anthracycline-THP" and "Favours regimen" below the tick labels, above the axis title, at 7 pt.
2. The log axis ticks are uneven: 0.1, 0.25, 0.5, 1, 2, 4. The step from 0.1 to 0.25 is ×2.5 and every other step is ×2, so the gaps look irregular on a log axis. **Fix:** use 0.125, 0.25, 0.5, 1, 2, 4, or 0.1, 0.2, 0.5, 1, 2, 5.
3. Optional (carried over): the bottom 11% of the canvas is empty below the axis title. Trim it.
4. Optional (carried over): the axis title "Odds ratio for pCR (log scale)" differs from the "Odds ratio (log scale)" used in Fig 4 and S3. Use one wording.
5. Optional (all CrI figures): in this sans-serif font the capital I in "95% CrI" looks like a lower-case l ("Crl"). Use a font with a serifed capital I for the column headers, or check the glyph at proof.

Spot-checks (bayes_or_vs_ref_main.csv, bayes_sucra_main.csv): T-DXd-THP 1.5988 (0.7155 to 3.5155) → 1.60 (0.72 to 3.52), SUCRA 86 ✓; TCbHP 1.135 (0.632 to 2.116) → 1.14 (0.63 to 2.12), SUCRA 68 ✓; TP 0.425 (0.138 to 1.352) → 0.43 (0.14 to 1.35), SUCRA 18 ✓; HP 0.23 (0.10 to 0.54), SUCRA 2 ✓; reference SUCRA 58 ✓. The rank order matches the text (T-DXd-THP first, T-DXd eighth) ✓. The figure has a log axis, a "95% CrI" header, a diamond for the reference and a null line from the first row, all as the caption says ✓. Row labels are about 8.7 pt and ticks about 7 pt ✓.

## Fig 4, sensitivity forest (sensitivity_forest.png): **PASS**

Exemplars: sensitivity__raudasoja2025_bmjmed_fig3.jpg, sensitivity__xiang2022_jamanetwopen_fig4.jpg

1. The null line runs from the top edge of the canvas through the "Analysis … Odds ratio (95% CrI)" header row (x ≈ 1078 display, y = 20 to 110). This was fixed in Fig 3 but not here, so the two forest plots now differ. **Fix:** start the line at the first data row ("Main analysis" T-DXd-THP), as in Fig 3.
2. The favours labels still sit inside the data area (carried over from rounds 1 and 2). They are between the Turner 2012 T-DXd row and the axis line, set in two lines, and their wording ("Favours T-DXd regimen") and layout differ from Fig 3's ("Favours regimen", one line). **Fix:** use the same treatment as Fig 3, item 1: below the ticks at 7 pt, on one line each.
3. Optional (carried over): the plot panel occupies only about 35% of the width, between the long group headers and the estimate column. **Fix:** shorten the headers, for example "Half-normal (0, 0.5) τ prior", and widen the panel. Also add a space in "Half-normal(0, 0.5)".
4. Optional (carried over): add a "SUCRA, %" column from sensitivity_summary.csv, as Xiang does with P scores and as Fig 3 does.

Spot-checks (sensitivity_summary.csv, bayes_or_vs_ref_*.csv): fixed effect T-DXd 0.59 (0.42 to 0.81) ✓; half-normal T-DXd-THP 1.602 (0.822 to 3.108) → 1.60 (0.82 to 3.11) ✓; evaluable-patient T-DXd 0.59 (0.28 to 1.25) ✓; excluding derived counts T-DXd-THP 1.60 (0.72 to 3.62) ✓; Turner 2015 T-DXd-THP 1.598 (0.835 to 3.052) → 1.60 (0.84 to 3.05) ✓. The figure shows the main analysis plus 9 sensitivity analyses (the T-DXd row is correctly absent where the monotherapy arm is excluded), matching the caption and the text's "all ten analyses" ✓. Filled and open squares read in greyscale ✓.

## Fig 5, RoB 2 traffic light (rob2_traffic_light.png): **PASS**

Exemplars: rob2traffic__cheung2025_bmjopen_fig2.jpg, rob2traffic__skains2025_jamanetwopen_fig2.jpg

1. Optional: the legend is now a text line ("Judgement: + low risk of bias; − some concerns."). It is legible and consistent with the caption, but Cheung and robvis draw the legend as the grid symbols themselves. **Fix:** draw two small circle swatches, identical to the grid symbols, in front of the two labels.
2. Optional (carried over): the three-line domain key at the bottom duplicates the caption. Removing it saves about 8% of the height. Adding the year to each label ("NeoSphere 2012") and sorting by year, as Cheung does, would also help.

Spot-checks (rob2.csv): DESTINY-Breast11 T-DXd alone SC/L/L/L/SC → SC ✓; DESTINY-Breast11 T-DXd-THP all Low ✓; PREDIX HER2 SC/L/L/SC/L → SC ✓; SHR-A1811 (Li 2025) SC/L/SC/SC/SC → SC ✓; WSG-ADAPT HER2+/HR− SC/L/L/SC/SC → SC ✓; Neo-peaks and PEONY all Low ✓. There are 15 rows (14 network trials, with DESTINY-Breast11 split into its two comparisons), and I-SPY2 and WSG-ADAPT-TP are correctly absent. This matches the text: low risk in Neo-peaks, PEONY and the T-DXd-THP comparison, and some concerns in the other 11 trials and the T-DXd comparison ✓. Symbol plus tone works in greyscale ✓.

## S1, league table, frequentist (fig2_league.png): **FAIL**

Exemplars: league__karlsson2024_bmj_fig4.jpg, league__cipriani2018_lancet_fig4.jpg

1. **FAIL. The diagonal regimen labels are below the legibility floor and are now the smallest text in the figure (all 11 diagonal cells).** The cell text was enlarged to about 7.0 pt (digit height 42 px at 600 dpi), but the white bold regimen names on the blue diagonal were not. The cap height of "THP" is 31 px (about 5.2 pt font), and "HP (chemotherapy-free)" is 29 px per line (about 4.9 pt) over three lines. These labels are the row and column keys: a reader cannot use the table without them. In Karlsson the diagonal labels are the largest, boldest text in the figure, and the cell values are smaller. **Fix:** set the diagonal labels to at least 7.5 pt bold, at or above the cell value size. Break "Anthracycline-THP" as "Anthracycline-" / "THP" and "HP (chemotherapy-free)" as "HP" / "(chemotherapy-free)", each on two lines.
2. Optional: the CI line now nearly fills the cell. Bold "(1.47 to 3.72)" and "(0.23 to 0.91)" leave about 0.02 in on each side, so in print the text almost touches the cell borders. **Fix:** reduce the CI line by 0.5 pt, or add 2 to 3% to the canvas width by removing the outer margin.
3. Optional (carried over): the lower-triangle (lavender) and upper-triangle (pink) fills differ by only about 6% in greyscale luminance (229 vs 215). Position and the legend identify them, but white versus 15% grey would read better in print.

Orientation check: row THP / column T-DXd-THP 0.80 (0.40 to 1.60) is THP vs T-DXd-THP, as the caption says ✓. The upper triangle row T-DXd-THP / column T-DXd 2.73 (1.70 to 4.38) is a direct estimate (DESTINY-Breast11) ✓.
Spot-checks (nmakit/tables/league_table.csv): THP / TP direct 3.00 (1.44 to 6.27) ✓; TCbHP / T-DM1+P direct 1.36 (0.89 to 2.07) ✓; T-DXd / TCbHP network 0.52 (0.28 to 0.97), bold ✓; Anthracycline-THP / T-DXd-THP 0.63 (0.39 to 1.00), not bold, which follows the rounded-bound rule ✓. The order matches the P-scores in ranking.csv (0.90, 0.81, 0.75 … 0.008) ✓. Every direct cell present matches an edge in Fig 2 ✓.

## S2, rankograms (bayes_rankogram_main.png): **PASS**

Exemplars: rankogram__xu2018_bmj_fig3.jpg, rankogram__barton2019_bmjopen_fig3.jpg

1. The x baseline is still drawn inconsistently (carried over from round 2). Rows 1 and 2, columns 1 to 3, have no x axis line, so the bars float, and their columns 2 to 4 have no y axis line either. The T-DXd panel and row 3 have an axis line. Xu frames every panel. **Fix:** draw a 0.5 pt baseline at 0 in every panel, keeping tick labels on the outer panels only.
2. Optional: a two-item key ("Rank probability" bar, "Cumulative probability" line) in the empty bottom-right cell would let the figure stand alone. The caption already explains the bars and line without referring to colour.

Spot-checks (bayes_or_vs_ref_main.csv P_best, bayes_sucra_main.csv): the rank 1 bars are about 0.48 for T-DXd-THP (0.482) ✓, about 0.25 for T-DM1 (0.246) ✓ and about 0.12 for SHR-A1811 (0.119) ✓. The SUCRA titles 86/79/74/68/63/58/47/29/27/18/2 all match and are all visible ✓. Ticks are about 7.0 pt and titles about 7 pt bold ✓. The panel order follows SUCRA, as the caption says ✓.

## S3, node splitting (bayes_nodesplit_main.png): **PASS**

Exemplars: nodesplit__handel2023_bmj_fig5.jpg, nodesplit__xu2018_bmj_fig4.jpg

1. The order of the comparisons in the text differs from the figure. 03_results.qmd lists "HP versus TCbHP, HP versus TH, HP versus THP and TCbHP versus THP", while the figure (and the caption's "first-named regimen" rule) uses "TCbHP vs HP", "TH vs HP", "THP vs HP" and "THP vs TCbHP". A reader checking direction against the text gets the reverse. **Fix:** change the text to the figure's order, which is also the orientation with odds ratios above 1.
2. Optional (carried over): the P value is embedded in each bold header, which makes the headers wrap-prone and pushes the panel right. Handel puts the P values in a right-hand "P value" column aligned on the Indirect row. The "Odds ratio (95% CrI)" header floats one row above the first group, with no left-hand "Comparison" header. The null line still runs from the top edge through the header area, and the bottom 8% is empty. **Fix:** put both headers on one row, move P to its own column, start the null line at the first group and trim the bottom.

Spot-checks (bayes_nodesplit_main.txt, log OR → OR): TCbHP vs HP direct 1.5 (0.45 to 2.5) → 4.48 (1.57 to 12.2), shown as 4.40 (1.56 to 12.08), which agrees within the text file's rounding ✓; THP vs HP indirect lower limit 0.081 → 1.08 ✓; THP vs TCbHP network 0.15 → 1.16 ✓. P values 0.745/0.846/0.742/0.744 → 0.75/0.85/0.74/0.74 ✓, and the text's "all P>0.73" agrees ✓. The network estimates agree with Fig 3: THP vs HP 1.316/0.2335 = 5.64 (figure 5.67) ✓; TH vs HP 0.546/0.2335 = 2.34 (figure 2.36) ✓.

## S4, comparison-adjusted funnel (figS3_funnel.png): **PASS**

Exemplars: funnel__deng2023_bmjopen_fig5.jpg, funnel__guo2023_frontcardiovascmed_fig9.jpg

The round 2 FAIL (orientation not stated) is resolved by the caption, which now also explains the points at an odds ratio of 1.

1. The tick labels are still at the floor (carried over from round 2; the image was not regenerated). The digit height of the "1" tick is 36 px at 600 dpi, about 6.0 pt on the 4.5 in canvas. At the `width=65%` placement in the draft PDF (about 4.1 in) that is about 5.4 pt. **Fix:** set the ticks to 7 pt and the axis titles and the Egger label to 8 pt, or place the figure at its native 4.5 in.
2. Optional (carried over): draw the single-trial comparisons (on the line OR = 1) with an open symbol and the multi-trial ones filled, and give the count in the caption, as Deng separates point types by marker. The caption explanation is adequate without it.
3. Optional (carried over): the file is named "figS3_funnel.png" but is supplementary figure S4. Rename it before submission.

Spot-checks: Egger P = 0.57 matches the text ✓. The x axis is on a log scale with the reference line at 1 ✓. The dashed pseudo 95% region is present ✓. About 20 points are visible (with overlaps), and the single-trial column sits at 1 as the caption says ✓.

## S5, MCMC trace (bayes_trace_main.png): **PASS**

Exemplars: trace__guo2023_frontcardiovascmed_fig7.jpg, trace__he2025_frontmed_fig5.jpg

1. Optional (carried over): the tick steps are irregular across panels. The T-DXd panel uses 2.5 / 0 / −2.5 / −5 and the heterogeneity SD uses 0.5 steps, while the others use integers. **Fix:** use integer breaks on the log OR panels.
2. Optional (carried over): the chain legend is centred under the grid while the bottom-right cell is empty. Move the legend into that cell. Chains are identified by colour only, which is acceptable here because the overlapping band is the message.
3. Optional: the caption does not define "log OR" or "SD", and it does not give the number of chains, the burn-in or the iterations shown (5000 to 55 000). **Fix:** add "Four chains; iterations after a burn-in of 5000. OR=odds ratio; SD=standard deviation."

Spot-checks: all 10 basic parameters and the heterogeneity SD are present, each with R-hat 1.00 ✓. Anthracycline-THP vs TCbHP is centred near −0.13 = ln(1/1.135) ✓; HP vs TCbHP near −1.6 = ln(0.2335/1.135) ✓; T-DXd vs Anthracycline-THP near −0.54 = ln 0.58 ✓; T-DXd-THP near 0.47 = ln 1.60 ✓. Regimen names match the other figures ✓.

---

## Summary

| Figure | Verdict | Findings |
|---|---|---|
| Fig 1 PRISMA flow (prisma_flow.png) | PASS | 3 (all optional) |
| Fig 2 Network (fig1_network.png) | PASS | 3 (all optional) |
| Fig 3 Forest vs anthracycline-THP (bayes_forest_main.png) | PASS | 5 (2 to fix, 3 optional) |
| Fig 4 Sensitivity forest (sensitivity_forest.png) | PASS | 4 (2 to fix, 2 optional) |
| Fig 5 RoB 2 traffic light (rob2_traffic_light.png) | PASS | 2 (all optional) |
| S1 League table (fig2_league.png) | **FAIL** | 3 (1 FAIL, 2 optional) |
| S2 Rankograms (bayes_rankogram_main.png) | PASS | 2 (1 to fix, 1 optional) |
| S3 Node splitting (bayes_nodesplit_main.png) | PASS | 2 (1 to fix, 1 optional) |
| S4 Funnel (figS3_funnel.png) | PASS | 3 (1 to fix, 2 optional) |
| S5 MCMC trace (bayes_trace_main.png) | PASS | 3 (all optional) |

Main blocker for round 4: S1 diagonal labels. The highest-value non-blocking fixes are moving the favours labels and starting the null line at the first row in Fig 4, so that it matches Fig 3; drawing the rankogram baselines; enlarging the funnel ticks; and changing the order of the node-split comparisons in the text to match the figure.
