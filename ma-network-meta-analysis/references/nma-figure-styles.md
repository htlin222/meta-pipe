# Journal figure styles (`style = "lancet" | "bmj" | "heat"`)

The presets copy the visual conventions of open-access NMAs in high-impact journals, as
inspected in their published figures (PMC full text). Use the preset of the target journal.
Use `lancet` for most clinical journals (JAMA, NEJM Evidence, Lancet family) and `bmj` for BMJ or
BMJ-family journals. `heat` is nmakit's continuous-colour exploratory look.

| Reference | What it set |
|---|---|
| Cipriani et al. *Lancet* 2018;391:1357–66 (21 antidepressants), PMC5889788 | network, forest, league conventions (`lancet`) |
| Huhn et al. *Lancet* 2019;394:939–51 (32 antipsychotics), PMC6891890 | same house style, larger networks |
| Karlsson et al. *BMJ* 2024;386:e080107 (acute migraine), PMC11409395 | network panels, two-tint league table (`bmj`) |
| Yao et al. *BMJ* 2024;384:e076410 (GLP-1RA), PMC10823535 | forest with certainty colours, boxed panel (`bmj`) |
| Chiang et al. *BMC Med Res Methodol* 2024;24:233, PMC11462909 | beading plot design (all styles) |

## Network graph
- Treatments evenly spaced on a circle in **alphabetical order** (both journals), labels outside.
- One solid node colour (Lancet green, BMJ purple/blue). Node area ∝ participants randomised.
- Plain dark edges, width ∝ number of trials; **no** edge numbers, **no** multi-arm shading
  (counts go in the legend or supplement).

## League table
- Diagonal = solid dark-blue cells with **white bold** treatment names, abbreviated when the network
  is large (Lancet: 4-letter "Agom"; BMJ: 3-letter caps "ASA"). Abbreviations are spelled out in the caption.
- Each triangle gets one **flat pale tint** (Lancet lavender/pink; BMJ light blue/salmon). It is not a heat map.
- Two lines per cell: estimate, then CI. **Bold** marks a CI that excludes the null.
- Lancet decimals use the mid-line point (1·37) and an en dash in CIs (1·16–1·63). BMJ uses "to"
  (0·54 to 1·00 → printed as 0.54 to 1.00).
- Swatch legend under the table names what each tint holds.

## Forest plot vs common comparator
- Header row in bold between two horizontal rules. Treatment column on the left, effect (95% CI) on the right.
- Lancet colours markers by **significance**: teal = significantly favours treatment, grey = non-significant,
  red = significantly favours comparator; arrows under the axis, "Favours placebo / Favours active drug".
- BMJ colours markers by **certainty of evidence** (High purple, Moderate teal, Low red) with a legend
  below, uses a boxed panel and bold "Favours X" labels under the axis. nmakit colours by certainty
  only when every plotted comparison has a confidence rating. Its automated CINeMA-style pre-assessment
  gives none (reporting bias and indirectness are not assessed), so a BMJ-style forest from nmakit is
  coloured by significance and the run says so; colour by certainty from the reviewed CINeMA assessment.
- Rows ordered by effect/ranking, never alphabetically.

## Beading plot (Chiang 2024)
- One thin grey string per ranking metric (or per outcome), 0 to 1, with axis "Worse ← metric → Better".
- One solid bead per treatment in a bright categorical colour, with the legend on the right ("Treatment").
- The metric value is printed small and rotated 45° under each bead.
- nmakit adds two things: numbers inside the beads when there are more than 8 treatments, and lane-stacking
  for tied values so beads never hide one another.

## Shared typography and layout
- Sans-serif (Arial/Helvetica), 7–9 pt body text, bold only for headers and significant values.
- Column widths: single 3.5 in (89 mm), 1.5-column 5.5 in, double 7.2 in (183 mm).
- No chart titles inside the figure (the journal sets the caption). Panel letters A/B are added when
  figures are combined.
