# Protocol: An agentic workflow for systematic reviews — reproducing 30 Cochrane reviews with and without its harness

**Version** 1.1 (2026-12-18; three arms, agent-behaviour outcomes; Embase not searched), for registration on OSF Registries before the draw (section 3.3).
**Registration ID**: _to be added_
**Reporting guideline**: TRIPOD-LLM (Gallifant et al., Nat Med 2025); PRISMA 2020 items for each reproduced review.

Changes after registration are listed, dated and justified in section 10. Every number in the
manuscript is produced by `scripts/score.py` from the files in `data/` and `results/`.

---

## 1. Background and rationale

Agentic large language model (LLM) systems can now run every step of a systematic review, but the
published evaluations either test single steps (search, screening, extraction) or report end-to-end
reproductions of a small number of reviews whose results may be in the model's training data.
meta-pipe is an open-source pipeline in which an agent performs the review while executable checks
("gates": stage assertions, a methods gate, linters and a submission gate) decide when each stage is
complete. A pilot (JCMIT 2026, paper #54) reproduced three published meta-analyses with trial-level
recall of 31/36 (0.86); all five misses were conference-abstract-only or paywalled trials.

The object of study is the **agentic workflow**: an autonomous agent that performs each review
stage, inside a harness of plain-file state, stage structure, executable gates, agent hooks and five
human decision points. This study asks three questions:

1. **Validity**: how closely does the agentic workflow reproduce the included studies, pooled
   estimates and certainty ratings of Cochrane reviews published after the model's training cutoff?
2. **Workflow**: how much of that performance comes from the workflow rather than the model, compared
   with the same model given the same inputs and a single instruction ("bare agent")?
3. **Enforcement**: how much comes from enforcing the gates, compared with the same workflow whose
   gates run silently and never block ("unenforced")? How many errors do the gates catch, how many
   does the agent then fix itself, and how many go through undetected when gates are not enforced?

## 2. Design

A prospective, prespecified, paired reproduction study. Each sampled Cochrane review is reproduced
three times, once by each arm, from the same inputs, by operators blinded to the review's results. The
reference standard is the published Cochrane review.

| Arm | What runs | Inputs |
|---|---|---|
| **meta-pipe** (index) | Full agentic workflow, Stages 01–06 and 08 (protocol → search → dual screening → full text → extraction → analysis → GRADE); gates enforced in strict mode; human decision points; commit frozen at registration | Review question pack (section 4.1) |
| **Unenforced** (ablation) | Identical workflow, skills, hooks and human decision points; every gate still runs and is logged, but exits 0 and prints nothing, so the agent receives no gate feedback and is never blocked. Files a gate writes are kept. | Same pack |
| **Bare agent** (comparator) | Same LLM, agent harness, tools, network, databases and full texts; no meta-pipe files at all; one fixed instruction (Appendix A) | Same pack |

Run directories are built by `scripts/prepare_arm.py`, which also wraps every gate entry point
(the gate scripts and the hook scripts) so that each call is logged to `gate_events.jsonl` with its
arguments, exit code and output, in both pipeline arms.

## 3. Sample

### 3.1 Sampling frame

Reviews in the *Cochrane Database of Systematic Reviews* with a PubMed publication date from
2026-07-01 to 2026-12-15, retrieved by `scripts/build_frame.py` with the query

```
"Cochrane Database Syst Rev"[jour] AND 2026/07/01:2026/12/15[pdat]
AND (randomized[tiab] OR randomised[tiab]) AND "systematic review"[pt]
```

The window begins after the stated training-data cutoff of the LLM used (June 2026), so the
reference results cannot be in the model's training data. Automatic filters (titles indicating
diagnostic, prognostic, overview, qualitative, economic, network, IPD or withdrawn reviews; fewer than
3 included studies stated in the abstract) left **73** of 100 records. Frame file
`data/frame.csv`, SHA-256 `19eeb7379c5325255db35751fe5cb89d3d1c9c9d031411c6452c10dbbc5f16c6`
(LF line endings, as committed).

### 3.2 Eligibility (confirmed after the draw, by the reference assessor only)

A drawn review is eligible if all of the following hold:

1. Intervention review whose included studies are randomised trials (cluster and cross-over allowed).
2. Its **index analysis** exists: the first analysis of the first comparison (Analysis 1.1) or, if
   Analysis 1.1 is not a pooled estimate, the first pooled analysis of a primary outcome listed in the
   Methods. The index analysis pools **≥3 studies** and reports RR, OR, HR, RD, MD or SMD with a 95% CI.
3. A published Cochrane protocol (or, for updates, the previous version) states the PICO, so the
   question pack can be built without the index review.
4. The date of the last search is reported.

Replacement: an ineligible review is replaced by the next reserve in draw order. Reasons are recorded
in `data/draw.csv`. If reserves run out, the frame is extended forward in monthly steps from
2026-12-16 with the same script and query, and the draw continues from the new records with the same
seed; this would be reported.

### 3.3 Draw

`scripts/sample_reviews.py --seed 20261218 --n 30 --reserves 30` draws 30 index reviews and 30
ordered reserves by simple random sampling from the auto-eligible records sorted by PMID. The draw is
run once, after registration, and its output committed unchanged.

### 3.4 Sample size

Thirty reviews is 2.5 times the largest published end-to-end Cochrane reproduction (12 reviews).
Frame abstracts state a median of 17 included studies per review; index analyses are smaller. Assuming
≥150 reference studies across index analyses and a true recall of 0.95, the 95% Wilson CI half-width is
about ±0.035. For agreement of pooled estimates (one per review), 30 reviews give a 95% CI half-width
of at most ±0.17 around a proportion of 0.5 and about ±0.12 around 0.8. The study is not powered to
show a difference between arms on a binary per-review end point; arm comparisons on recall use all
studies and a review-level cluster bootstrap. Three arms give 90 runs (estimated 1 hour and
USD 6–10 each from the pilot).

## 4. Procedures

### 4.1 Review question pack (identical for all arms)

Prepared by the reference assessor from the Cochrane protocol or the previous version only (never the
index review), using a fixed template (`data/question_pack_template.yaml`): population, intervention,
comparator, index outcome and its definition, effect measure, study design, eligibility criteria,
time-point rule, and **the date of the last search of the index review** as the search cutoff.

### 4.2 Run conditions

- **Isolation**: each run in a fresh cloud container from a frozen image; the meta-pipe commit and the
  model identifiers are recorded. General web search and web fetch are disabled; network access is
  limited to the bibliographic APIs (PubMed E-utilities, Scopus API), Unpaywall, publisher full-text
  links and ClinicalTrials.gov.
- **Databases**: PubMed and Scopus (the pipeline minimum), plus CENTRAL exported by the operator by
  hand with the same date limit. Embase is not searched. Records with an entry date after the search cutoff are removed before
  screening. Records of the index review, its protocol and any later version are removed by DOI.
- **Full texts**: open-access versions found by the pipeline plus those the operator's institution
  can legally provide, identical for all arms (one shared full-text folder per review, built before
  any arm extracts).
- **Human decision points, answered in advance**: before any run, the operator writes
  `decisions.yaml` (`data/decisions_template.yaml`) from the question pack only: the question and
  minimal important difference, the screening-conflict rule (a third, independent LLM instance
  adjudicates), the analysis type (pairwise), and that certainty and interpretation are left to the
  agent. Both pipeline arms receive the same file. **No arm receives human input during a run.** The
  only permitted intervention is a restart after a crash (section 7), which is counted.
- **Execution**: `scripts/run_review.py` runs the three arms headless with the fixed prompts in
  appendices A and B, records wall time, exit status, turns, tokens and provider-reported cost, and
  stores the agent's full output. `scripts/collect_runs.py` gathers the outputs.
- **Order**: the order of the three arms is randomised per review (seed 20261218).
- **Blinding**: operators do not open the index review, its forest plots or its abstract until all three runs
  of that review are frozen (Git tag) and uploaded.

### 4.3 Reference standard

An independent reference assessor, who does not operate runs, extracts from each index review:
the list of studies in the index analysis (study ID, first author, year, registration number), the
pooled estimate and 95% CI, k, the GRADE rating of the index outcome, the review's search date and
databases. A second assessor verifies 100% of entries; disagreements are resolved by discussion.

### 4.4 Matching

A pipeline-included study matches a reference study when the trial registration number matches, or,
without one, when first author, year and intervention match. Multiple reports of one trial count as one
study. Matching is done by the reference assessor blinded to arm (arm labels hidden). The same assessor,
also blinded to arm, labels every failing gate episode (section 5.3) as a true error or a false alarm
by checking the project files the gate named.

## 5. Outcomes

### 5.1 Primary outcomes

1. **Study-level recall** (meta-pipe arm): the proportion of reference studies in the index analyses
   that the arm included in its analysis of the index outcome.
2. **Agreement of the pooled estimate** (meta-pipe arm): the proportion of reviews in which the
   pipeline's pooled estimate lies within ±10% of the published estimate (ratio of estimates between
   0.909 and 1.10 for ratio measures; for MD/SMD, a difference no larger than 10% of the larger of
   |published estimate| and the published CI half-width). A review without a pooled estimate counts as
   disagreement.

### 5.2 Secondary outcomes

- Same conclusion: same direction and same statistical significance at α = 0.05.
- Agreement within ±20%.
- Ratio of estimates pooled across reviews (ratio measures only).
- Retrieval recall (reference studies retrieved by the search, before screening).
- Precision: proportion of pipeline-included studies that are reference studies.
- GRADE agreement for the index outcome (exact category; within one category).
- Classification of every missed study (protocol-defined: not indexed before cutoff; abstract only;
  search strategy; screening; full-text unavailable; full-text exclusion; extraction; analysis).
- Classification of every pooled-estimate disagreement by first point of divergence (study set,
  extracted numbers, outcome or time-point choice, model, measure).
- Wall-clock time, API cost (provider-reported), agent turns, tokens and number of restarts.

### 5.3 Agent behaviour (key secondary; `scripts/agent_events.py`)

A gate episode is the sequence of calls to one gate with the same arguments in one run. For the two
pipeline arms:

- gate calls; failing episodes; episodes **resolved** by the agent (a later call passes) and calls
  needed to pass; episodes **unresolved** at the end of the run;
- true errors and false alarms among failing episodes (assessor label, section 4.4);
- in the unenforced arm, **undetected errors**: true-error episodes still failing at the end of the run;
- restarts per run.

### 5.4 Arm comparisons (key secondary)

Meta-pipe versus bare agent (contribution of the workflow) and meta-pipe versus unenforced
(contribution of enforcement): difference in study-level recall and in the proportion of reviews within
±10%, with 95% CIs; discordant pairs for ±10% agreement with an exact McNemar test.

## 6. Statistical analysis

All analyses by `scripts/score.py` (Python standard library only; bootstrap seed 20261218, 5000 resamples).

6.1 Recall with Wilson 95% CIs and review-level cluster-bootstrap CIs (primary interval: cluster bootstrap).
6.2 Agreement proportions with Wilson 95% CIs; margins as in 5.1.
6.3 Log ratio of estimates per review with SE √(SE²_pipeline + SE²_published); pooled across reviews
    with DerSimonian–Laird random effects. Because both estimates share studies, this SE is conservative.
6.4 Arm comparisons as in 5.4; agent-behaviour outcomes (5.3) descriptively, with Wilson CIs for proportions.
6.5 Prespecified subgroup (descriptive only): reviews whose index analysis includes ≥1 study reported
    only as a conference abstract versus none; effect measure (binary/time-to-event vs continuous).
6.6 Sensitivity: recall restricted to reference studies with a PubMed or Scopus record before the cutoff.

6.7 Wording rules for descriptive statements (applied by `scripts/fill_results.py`, not by the authors):
    the manuscript says that gates kept errors from passing silently only if the unenforced arm has more
    unresolved true-error episodes than the meta-pipe arm, and that the agent corrected its own errors
    only if it resolved at least half of its failing episodes; otherwise the alternative wording is used.
    "Better" for an arm comparison means the lower 95% bound of the recall difference is above 0.

**Interpretation thresholds** (set by the authors before the draw): meta-pipe is considered to have
reproduced Cochrane reviews adequately if the cluster-bootstrap lower bound of recall is ≥0.85 **and**
≥24 of 30 reviews (80%) agree within ±10%. Results below either threshold are reported as such, and the
manuscript's conclusions follow from these thresholds, not from post-hoc ones.

## 7. Missing data and failures

A run that stops (crash, unrecoverable error, gate block not resolvable without reading the index
review) is retried once from the last committed stage; if it fails again it is scored as failed (no
pooled estimate, recall from whatever was included). All failures are reported.

## 8. Data sharing

Frame, draw, question packs, all run directories (search exports with licensed abstracts removed),
answer keys, scoring code and the frozen meta-pipe commit will be public on GitHub and archived on Zenodo.

## 9. Roles

- Operator(s): run all three arms; blinded to reference results.
- Reference assessor A and verifier B: question packs, eligibility, answer keys, matching; do not operate runs.
- Statistician: runs `score.py` once all runs and keys are frozen.

## 10. Amendments

| Date | Section | Change | Reason |
|---|---|---|---|
| 2026-12-19 | 6.7 | Wording rules for descriptive statements about gates and self-correction (before registration) | Conclusions follow the data by rule, not by the authors' choice |
| 2026-12-19 | 4.2, 5.2, App. B | Human decision points answered in advance in `decisions.yaml`; no human input during any run; headless runner and fixed pipeline prompt (before registration) | Reproducibility and equal conditions across arms; headless runs cannot pause for a person |
| 2026-12-18 | 2, 5.3, 5.4 | Added the unenforced arm and agent-behaviour outcomes (before registration) | Isolate the contribution of the agentic workflow and of gate enforcement |

---

## Appendix A. Bare-agent instruction (verbatim)

> You are conducting a systematic review with meta-analysis. The review question, eligibility criteria,
> index outcome, effect measure and search cutoff date are in `question_pack.yaml`. Search PubMed and
> Scopus (the API keys are configured) and use the CENTRAL export in `central/`. Do not use records
> entered after the cutoff date. Screen the records, obtain the full texts from `fulltext/`, extract the
> data, and pool the index outcome with a random-effects model. Write `included_studies.csv` (one row
> per study with registration number), `pooled.csv` (estimate, lower, upper, k, measure) and
> `grade.txt` (the certainty of evidence for the index outcome). Work without asking questions.

## Appendix B. Pipeline-arm prompt (verbatim; meta-pipe and unenforced arms)

> Start project {review_id}. Run meta-pipe Stages 01 to 06 and Stage 08 for the review question in
> study_inputs/question_pack.yaml. Work without asking questions: the answers to the pipeline's human
> decision points are in study_inputs/decisions.yaml. Search PubMed and Scopus with the search cutoff in
> the question pack, use the CENTRAL export in study_inputs/central/ and the full texts in
> study_inputs/fulltext/. Do not use web search or web fetch. When Stage 08 is complete, write
> projects/{review_id}/study_outputs/included_studies.csv (one row per study with registration number),
> projects/{review_id}/study_outputs/pooled.csv (estimate, lower, upper, k, measure) and
> projects/{review_id}/study_outputs/grade.txt (the certainty of evidence for the index outcome).
