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


Audit of 2026-12-29 (round 5): the AI-use disclosure (RAISE). Tests: `tooling/python/tests/test_round5_qa_docs.py`.

| Decision | Where | Source | What the audit found and changed |
|---|---|---|---|
| The AI-use log counts the records the model gave a usable answer for; records it failed on are counted apart (`n_failed`), and a task with 0 usable records is not named as a use of AI in the Methods paragraph | `tooling/python/llm_backend.py` (`record_use`), `assess_rob2.py`, `extract_arms_llm.py`, `ai_screen.py`, `ai_disclosure.py` | — | Each script logged the number of output rows before it checked for failures. With a model that answered nothing usable for 3 of 3 trials, both scripts exited 1 and the log still said 3 records each; the disclosure listed "risk-of-bias assessment (RoB 2): 3 records" and the Methods paragraph said the model was used for both tasks. The extraction count was arm rows, not reports (3 reports with 2 arms: "6 records"); a trial with no full text (no model call) was counted too. The table now has a "Records with no usable AI output" column. |
| A line of `ai_use_log.jsonl` that is not a JSON object stops `ai_disclosure.py` | `tooling/python/ai_disclosure.py` | — | Such a line was skipped without a word, so the run it recorded was left out of the disclosure. |
| Kappa between two reviewer columns that the AI-use log shows were both filled by the model is reported as agreement between two AI runs | `tooling/python/ai_disclosure.py` | — | With the default `--oversight human` the Methods paragraph said "Agreement between the AI and human reviewers was measured (title/abstract (round-01) kappa 0.50)" although `ai_screen.py --reviewer 1` and `--reviewer 2` had filled both columns. The sentence and a note under the table now say the comparison is between two AI runs and does not validate the AI against a person. Whether a person verified the final decisions is still the author's statement (`--oversight`). |
