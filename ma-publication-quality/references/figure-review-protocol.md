# Figure review loop: rasterise, review independently, fix, repeat

Every manuscript figure goes through this loop before the manuscript is rendered for submission.
A figure is done only when **both** gates pass in the same round:

1. **Raster QC gate** (deterministic): `figure_qc.py` reports no FAIL.
2. **Independent reviewer gate** (visual): a fresh reviewer agent, which did not draw the figure, compares
   the rasterised PNG with real published figures of the same type and returns `PASS`.

Why a separate reviewer: the agent that drew a figure tends to see what it intended, not what is on the
page. A reviewer with only the PNG, the caption, the source numbers and published exemplars sees
clipping, crowding and convention breaks that the author misses.

## Loop

```
round = 1
repeat:
  1. Render every figure from SAVED results (tables / rds). Never refit a model just to redraw.
  2. Copy PNGs to 07_manuscript/figures/.
  3. uv run ma-publication-quality/scripts/figure_qc.py \
         --figures projects/<p>/07_manuscript/figures --captions projects/<p>/07_manuscript/figures.qmd \
         --json projects/<p>/09_qa/figure_qc_round<round>.json
  4. Spawn ONE fresh reviewer agent per round with the prompt below: a subagent if your agent has them
     (e.g. the Agent tool in Claude Code), otherwise a new session of an image-capable agent. It must not
     share this session's context.
     Give it: the PNG paths, captions, source tables, and the benchmark gallery. Do not give it
     your own opinion of the figures.
  5. Save its report to projects/<p>/09_qa/figure_review_round<round>.md (keep every round).
  6. For every FAIL item: fix the GENERATING SCRIPT (not the PNG), re-render, view the PNG yourself.
  7. round += 1; stop when every figure is PASS in both gates, or after 5 rounds
     (then list the unresolved items for the user rather than looping further).
```

Use a new reviewer each round so it is not anchored on its own earlier verdict.

## Benchmark gallery (real published figures)

The reviewer judges against published figures, not against taste. Fetch the gallery once per machine:

```bash
uv run ma-publication-quality/scripts/fetch_figure_benchmarks.py --out ~/.cache/meta-pipe/figure-benchmarks
```

`references/figure-benchmarks.yaml` lists the sources (open-access BMJ / Lancet / JAMA network
meta-analyses and systematic reviews), one or more exemplars per figure type, with the conventions each
shows. Images are fetched from Europe PMC / PMC at run time and are not committed to the repository.
If the fetch fails (offline), the reviewer uses the written conventions in the YAML alone and says so.

## Reviewer prompt (copy, fill the paths)

> You are an independent figure editor at a general medical journal (BMJ house style) reviewing the
> figures of a submitted network meta-analysis. You did not make these figures. Be strict: the
> standard is the published exemplars, not "acceptable".
>
> Inputs:
> - Figures (PNG, 300+ dpi): `<list of paths>`; view each with the Read tool at full size.
> - Captions: `<figures.qmd path>`.
> - Source numbers: `<tables dir>`; spot-check at least 3 numbers per data figure against them.
> - Published exemplars: `<benchmark dir>` with `manifest.yaml`; for each figure, open the exemplar(s)
>   of the same `type` and compare side by side.
> - Raster QC report: `<figure_qc json>`.
>
> For each figure, check:
> 1. Legibility at print size (7.1 in maximum width): smallest text at least 6 pt effective;
>    no label overlap; nothing clipped at the canvas or panel edges.
> 2. Layout against the exemplar: estimate column aligned with rows, header placement, favours labels,
>    axis ticks on log scale for ratios, consistent decimal places, balanced whitespace (no dead
>    quadrant or crowded corner), legend placed outside the data.
> 3. Encoding: readable in greyscale (shape/symbol, not colour alone); one meaning per visual channel;
>    reference line at the null.
> 4. Conventions: interval written as `1.60 (0.72 to 3.52)`; "95% CrI" for Bayesian and "95% CI" for
>    frequentist; British spelling; abbreviations defined in the caption; caption does not refer to colours.
> 5. Fidelity: plotted values and labels match the source tables and the manuscript text; treatment
>    names are the same in every figure.
> 6. Fitness for type: the figure contains what readers of that figure type expect (e.g. PRISMA 2020
>    boxes and reasons with counts; network node size/edge width explained; league table orientation stated).
> 7. Encoding claims are literally true: if the caption says "proportional", measure it (node area vs
>    patients, line width vs trials); if bold marks intervals that exclude the null, check bounds near the
>    null at full precision and say whether bolding uses the printed (rounded) interval.
> 8. Key labels (league-table diagonal, panel titles, row labels) are never smaller than the values they index.
> 9. Multi-panel & dual-series forest plots: stacked panels share one vertical column grid; each panel's x-axis spine and centered title span strictly the effect-size plot region (never extending beneath side text columns); directional favours labels (e.g. `← Safer` / `More toxic →`) use uniform neutral ink rather than reusing a data-series colour; legend item order matches plotted row/column order; colour names (`red`, `navy`) never appear in axis titles or labels.
> 10. Rendered PDF page-fit check (**required**: a round is not complete while this is unchecked): after compiling the manuscript PDF (`quarto render --to typst`), rasterise every page with a figure and verify the figure **and its whole caption** fit on the page, captions never collide with page numbers/footers or stop mid-sentence (scale with `height=` or `width=78%`–`85%`, or shorten the caption), and section headings are never orphaned beneath a full-page figure (`{{< pagebreak >}}` before `## Supplementary Figures`). Before rendering, `lint_qmd.py` rule L019 flags a figure whose height plus caption exceeds the text height; after rendering, `pdf_layout_audit.py` flags text past the footer. A PNG that passes raster QC can still fail here. If you only reviewed PNGs this round, mark item 10 `NOT CHECKED` and the round `INCOMPLETE`, not `PASS`.
>
> Output, per figure: `PASS` or `FAIL`, then numbered findings, each with the location in the image,
> what is wrong, the exemplar it departs from (file name), and a concrete fix (e.g. "move favours labels
> below the axis, 7 pt"). Do not list cosmetic preferences as FAIL; a FAIL must be something a journal
> editor or reader would object to. End with a table: figure | verdict | number of findings.

## What the author does with the report

- Items marked "to fix" under a PASS are carried to the next round's prompt; fix them unless you record why not.

- Fix the generating script and re-render; never patch the PNG.
- If you disagree with a finding, write why in the round file; the next reviewer sees the disagreement.
- Generic fixes go into the shared generator (nmakit, `nma_15_bayes_figures.R`, `nma_18_decision_threshold.R`, `prisma2020_flow.R`),
  so the next project inherits them.
