# Node definition: lump or split before you build the network

Every later NMA diagnostic (transitivity table, exchangeability, node-splitting, meta-regression, CINeMA)
runs on the network you define here. If two different regimens are merged into one node, the difference
between them is hidden inside that node: it shows up later only as heterogeneity or inconsistency, with no
label saying where it came from. Decide node membership **before extraction**, write it down, and test the
lumping decisions that could change the answer.

Where it sits: [Building the network](../SKILL.md#building-the-network-comparator-search-round) step 4 and
Workflow Step 3a. Output: `04_fulltext/nma_eligibility.md` (node table) and, where a decision is uncertain,
`05_extraction/nma_input_sens_split_<node>.csv`.

## The question for each candidate merge

> Would a clinician expect these regimens to have the **same relative effect** against the other nodes in
> the network?

"Same drug" is not enough, and "different brand" is not a reason to split. Decide on the expected effect.

## Lumping decision table

For each candidate merge (regimen X into node B), score each row. One **Split** row is enough to split,
unless there is too little evidence to keep the node connected; then keep the merge, and test it as a
sensitivity analysis (below).

| Dimension | Lump when | Split when | Typical examples |
|---|---|---|---|
| Agent / class | Same agent, or same class with an established class effect | Different mechanism, or class effect disputed | Two PD-1 antibodies: lump (class effect usually accepted); PD-1 vs CTLA-4: split |
| Dose / intensity | Doses within the licensed range, no dose-response expected | Dose-response is established, or one dose is outside the licensed range | Low- vs standard-dose anticoagulant: split |
| Schedule / duration | Differences unlikely to change exposure meaningfully | Fixed-duration vs until-progression; number of cycles changes exposure | 6 vs 12 months of adjuvant therapy: split |
| Route / formulation | Bioequivalent (e.g. SC vs IV with PK bridging data) | No bridging data, or different exposure | SC vs IV trastuzumab: lump |
| Background / backbone therapy | Same backbone in every trial, or the backbone is part of the node name | Backbone differs and plausibly modifies the effect | Drug + anthracycline-taxane vs drug + taxane only: split, or use CNMA |
| Line / setting | Same line and setting | Different line, disease stage or prior exposure | First line vs after progression: split (different populations) |
| Comparator "standard of care" | Standard of care was the same regimen across trials | Standard of care changed over the accrual period, or by region | Placebo vs best supportive care: lump only if co-interventions match |
| Placebo vs no treatment | Outcome is objective (mortality, lab value) | Outcome is subjective, or blinding matters | Pain, quality of life: split |

Record every decision, including the merges you accepted:

```markdown
| Node | Regimens included | Excluded / mapped elsewhere | Rationale | Uncertain? |
|---|---|---|---|---|
| ICI+chemo | pembrolizumab+chemo; atezolizumab+nab-paclitaxel | durvalumab (no OS data, different schedule) | PD-(L)1 class effect accepted (ref) | yes: atezolizumab vs pembrolizumab |
| Chemo | anthracycline-taxane; taxane-platinum | | backbone differs; checked in sensitivity `split_chemo` | yes |
```

Each row marked "Uncertain? yes" needs a split sensitivity analysis.

## Alternatives to lump vs split

- **Class model** (hierarchical treatment effects within a class): treatments in a class share a mean
  effect but keep their own estimates. Use it when a class effect is plausible but not certain and the
  network has enough trials per agent. Needs a package that fits class models (check your installed
  version; e.g. recent `multinma`); report as a sensitivity analysis unless prespecified.
- **Component NMA**: when nodes differ by an added component (drug + backbone), model the components
  (`nma_11_cnma.R`, `cnma-guide.md`). Sensitivity only, as with any CNMA.
- **Dose-response NMA** (`MBNMAdose`): when dose is the reason to split and there are ≥3 dose levels.

## Split sensitivity run

For each uncertain merge, build a split copy of the analysis data and rerun the primary model.

**Arm-level binary (`nma_15`)**: write the split version as
`05_extraction/nma_input_sens_split_<node>.csv` (same columns as the primary input, with the merged node
relabelled into its parts). `nma_15_run_sensitivity.sh` already runs one model per
`nma_input_sens_<tag>.csv`, so no new script is needed.

**Contrast-level (`nma_04`/`nma_09`, nmakit)**: rerun with the relabelled `treat1`/`treat2` columns and save
outputs under a `split_<node>` tag.

Compare and report:

| Check | Where | Concern if |
|---|---|---|
| Effect of the merged node vs reference | forest / league table, primary vs split | point estimate moves past the MID, or the CrI changes side of the null |
| Split parts vs each other | league table of the split model | CrI excludes no difference (the merge hid a real difference) |
| Ranking of the top treatments | SUCRA / median rank, primary vs split | first place changes |
| Heterogeneity | τ, primary vs split | τ drops clearly after splitting (the merge caused heterogeneity) |
| Inconsistency | node-split, primary vs split | inconsistency disappears after splitting |

Report the comparison in the supplement. If the split changes the conclusion, either make the split model
primary (and say it was decided after seeing the data) or downgrade the affected comparisons for
intransitivity in CINeMA, giving the node and the size of the shift.

## Checklist

- [ ] Node table in `04_fulltext/nma_eligibility.md` written **before** extraction, with a rationale for each
      merge and a source for any class-effect claim
- [ ] Every decision scored against the lumping table above
- [ ] Each uncertain merge has a split sensitivity run, and the comparison table is in the supplement
- [ ] Node definitions are stated in Methods and in the network graph legend
- [ ] If a node changed after protocol registration, the change is reported as a protocol deviation
