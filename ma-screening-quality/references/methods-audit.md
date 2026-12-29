# Methods audit: screening quality (Stage 03)

Every methods choice below cites a key in [`methods.bib`](methods.bib), in this folder. Entries are fetched from
PubMed by PMID with `uv run tooling/python/methods_bib.py add`, never typed, and
`uv run tooling/python/methods_bib.py check` compares each one with PubMed again. A test
(`tooling/python/tests/test_silent_failures.py`) fails when code cites a PMID or a key that the bib does not hold.

| Decision | Where | Source | What the audit found and changed |
|---|---|---|---|
| Cohen's kappa = (po − pe) / (1 − pe); undefined when pe = 1 | `scripts/dual_review_agreement.py`, `tooling/python/ai_disclosure.py` | [@mchugh2012] | When both reviewers gave every record the same decision (pe = 1, kappa = 0/0) one script printed kappa 0.000 and the other 1.00. Both now say "undefined". |
| 95% CI for kappa: kappa ± 1.96 × SE, SE = √(po(1 − po) / (n(1 − pe)²)); a note below 30 pairs | `scripts/dual_review_agreement.py` | [@mchugh2012] | No interval was reported. The source's worked example (po 0.94, pe 0.57, n 222: SE 0.037) is a regression test. |
| Decision labels are compared without case | `scripts/dual_review_agreement.py` | — | "Include" and "include" were two categories: two reviewers in full agreement got agreement 0.000 and kappa 0.000. |
| Records with one reviewer's decision are counted and stop the run | `scripts/dual_review_agreement.py`, `ma-end-to-end/scripts/run_robustness_checks.py` | — | They were dropped without a count, so kappa on 3 of 43 doubly-assigned records read like kappa on all. The report now gives the counts; the script exits 1 unless `--allow-incomplete`. |
| Kappa ≥ 0.60 to proceed | `ma-end-to-end/scripts/stage_assertions.py` | [@mchugh2012] | Unchanged. A pipeline setting; the source reads kappa below 0.60 as inadequate agreement. |

Audit of 2026-12-29 (round 4). Tests: `tooling/python/tests/test_round4_extraction_retrieval.py`.

| Decision | Where | Source | What the audit found and changed |
|---|---|---|---|
| An AI title/abstract decision is one of include, exclude, maybe; an answer that names none, or an exclusion of a record with no abstract, becomes `maybe` marked `NEEDS HUMAN REVIEW` | `tooling/python/ai_screen.py` | — (pipeline setting) | In the one-record route the text after `DECISION:` was written to the decisions file as it came: "[exclude]" (the prompt's own format line shows brackets), "exclude - wrong design", "include.". Nothing downstream knows these labels (see the next row). A record with no abstract was excluded by the model on its title. Now one label is read out of the answer; an answer naming none or more than one is `maybe` with the answer quoted; an exclusion without an abstract is `maybe` with the model's reason kept; the summary counts these records. This is a pipeline setting, in line with rule 1 of `resolve_screening_conflicts.py`; no source is claimed for it. |
| The conflict resolver accepts include, exclude, maybe, unclear or blank, and stops on anything else | `tooling/python/resolve_screening_conflicts.py` | — | Labels were compared as text. Two reviewers who both wrote "included" (or "include.") "agreed", `Final_Decision` became "included", and the list of records advancing to full text holds only include, unclear and maybe: the record was left out of `included.bib`. "yes" against "exclude" ranked below exclude and resolved to exclude. Exit 0 both times. The script now lists such cells and stops before `decisions.csv` or `included.bib` is written. |
| `included.bib` holds exactly the records that advance; a record that advances with no entry in the round's corpus stops the resolver | `tooling/python/resolve_screening_conflicts.py` | — | (Round 5, test `tooling/python/tests/test_round5_search_retrieval.py`.) Three records advanced and one had no entry in `dedupe.bib`: `included.bib` was written with two, under one WARNING line and exit 0, and full-text retrieval never saw the third. The run now stops before `decisions.csv` or `included.bib` is written and names the records; an advancing key that appears twice in the corpus stops it too. |
