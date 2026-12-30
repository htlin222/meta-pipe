# Methods audit: GRADE suggestions (Stage 08)

Every methods choice below cites a key in [`methods.bib`](methods.bib), in this folder. Entries are fetched from
PubMed by PMID with `uv run tooling/python/methods_bib.py add`, never typed, and
`uv run tooling/python/methods_bib.py check` compares each one with PubMed again. A test
(`tooling/python/tests/test_silent_failures.py`) fails when code cites a PMID or a key that the bib does not hold.

Audit of 2026-12-29 of `scripts/auto_grade_suggestion.py`. It prints a first suggestion; a reviewer decides. Core GRADE [@guyatt2025core1] is the pipeline default.

| Decision | Source | What the audit found and changed |
|---|---|---|
| Randomised trials start High, non-randomised studies Low | [@balshem2011; @schunemann2019] | "Non-randomised" contains "random": such studies started High. |
| "Not serious" is not a downgrade | [@balshem2011] | "Not serious" contains "serious": in the text-parsing mode each such domain took off a level. |
| Inconsistency: judged from point estimates and interval overlap; I² is a screening number | [@guyatt2011inconsistency; @guyatt2025core3; @higgins2003; @inthout2016] | I² > 75% was a two-level downgrade cited to a Handbook section that gives no such rule. Now one level, two when the prediction interval also includes the null. The null was 1 for every measure; it is 0 for MD and SMD. |
| Imprecision: confidence interval against the threshold, then optimal information size | [@guyatt2011imprecision; @guyatt2025core2; @zeng2021; @schunemann2022] | A CI excluding the null with no event count was reported as "adequate events". The 100-event rule is labelled as this pipeline's heuristic. |
| Publication bias: no asymmetry test below 10 studies | [@sterne2011; @guyatt2011pubbias; @guyatt2025core4] | A significant Egger test with 5 studies downgraded. Now "not assessed by test". |
| Risk of bias from RoB 2 | [@sterne2019; @guyatt2011rob] | Unchanged. |
| Indirectness is a human judgment | [@guyatt2011indirectness; @guyatt2025core5] | Unchanged; cited PMID corrected. |
| No statistics for an outcome means not assessed | — | Such an outcome was printed with its starting level ("High" for trials). A missing `--stats` file silently switched to text parsing. An outcome was matched to any analysis sharing a word ("survival"). |
| PMIDs | [@guyatt2011imprecision; @sterne2011; @guyatt2011indirectness] | 21208780 (a nutrition trial) and 21952616 (neuroscience) were cited for GRADE and for funnel plots; 21208779 is GRADE guidelines 3, not the imprecision paper. |
| NMA certainty | [@brignardello2018] | Unchanged; reference recorded. |

Audit of 2026-12-29 (round 3) of `scripts/collect_analysis_stats.py`, which writes the statistics the suggestions read.

| Decision | Source | What the audit found and changed |
|---|---|---|
| Result tables are read from `06_analysis/tables/`; a table value replaces one scraped from prose | — | Only the flat `tables_*_results.csv` name was read. With the tables in `tables/`, the primary outcome of the example project had no study count, events or interval, so a 5-trial Egger P value was reported as "no asymmetry detected" (the 10-study rule [@sterne2011] needs the count) and imprecision as "no confidence interval". |
| No outcome found, or an unreadable risk-of-bias table, stops the run | — | An empty `{"outcomes": {}}` was written with exit 0. A missing `--rob-csv` was skipped. A table whose judgment column was not recognised, or blank, gave "0 high, 0 some concerns, 0 low", which the suggestion read as low risk. |
| A P value is read with its exponent, and belongs to the test named in the same sentence | — | `p = 1.2e-03` was read as 1.2, so a significant Egger test in 12 trials became "no asymmetry detected (p=1.200)"; `p-value = 2.9e-04` and `p < 0.001` were not read. Cochran's Q took the next `p=` on the line, in the example project Egger's (0.713 for 0.707). `p < x` is kept as x; `p > x` is not a value. |

Audit of 2026-12-29 (round 4) of `scripts/auto_grade_suggestion.py`. For the three GRADE sources cited here only the PubMed abstract was read (none is in PMC; [@sterne2011] has no abstract, and its 10-study rule is the one recorded in the first audit above).

| Decision | Source | What the audit found and changed |
|---|---|---|
| A domain that was not assessed is labelled "Not assessed", and the suggested level is then an upper bound | — | Indirectness (never computed), publication bias below 10 studies, a missing interval or risk-of-bias table were all written to the sheet as "Not serious", and the suggested level counted them as clean. |
| Risk of bias: "some concerns" is not "low"; the 25% and 50% shares of high-risk studies are pipeline heuristics counted by study, not by weight | [@guyatt2011rob; @guyatt2025core4] | With 0 of 5 studies at low risk and 5 with some concerns the rationale read "Majority of studies at low risk of bias". Now "Not assessed" with the counts, unless more than half the studies are at low risk and none at high risk. The abstracts support: rate down when most of the relevant evidence comes from studies at high risk, without averaging across studies [@guyatt2011rob]; classify each study as low or high risk and decide from the weights of the two groups and whether their results differ [@guyatt2025core4]. The cut-offs were cited to RoB 2 [@sterne2019], which gives none. |
| Publication bias: an asymmetry P value is read only when the number of studies is known to be 10 or more | [@sterne2011; @guyatt2011pubbias] | An Egger P value with no study count was read as if 10 or more studies were present: p = 0.01 downgraded, p = 0.71 was "no asymmetry detected". Now "Not assessed by test" until the count is in the statistics. |
