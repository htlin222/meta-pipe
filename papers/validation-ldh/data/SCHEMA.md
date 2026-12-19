# Data files for `scripts/score.py`

Fill these from frozen runs and the verified answer keys (protocol 4.3–4.4). Do not edit by hand after scoring.

## reference.csv — one row per index review (reference assessor)
| column | meaning |
|---|---|
| review_id | R01–R30 (draw order of eligible reviews) |
| pmid | PMID of the Cochrane review |
| outcome | index outcome name |
| measure | RR, OR, HR, RD, MD or SMD |
| estimate, lo, hi | published pooled estimate and 95% CI of the index analysis |
| k_studies | studies in the index analysis |
| grade | high / moderate / low / very low (blank if not rated) |
| clinical_area | Cochrane review group or clinical area (Table 1) |
| search_date | date of the review's last search, YYYY-MM-DD (Table 1; also the run's search cutoff) |

## per_study.csv — one row per (review, arm, reference study)
| column | meaning |
|---|---|
| review_id, arm | arm is `metapipe`, `unenforced` or `bare` |
| study_id | reference study identifier (registration number preferred) |
| retrieved | 1 if any record of the study reached screening |
| included | 1 if the arm included the study in its index analysis |
| miss_reason | when included = 0: not_indexed_before_cutoff, abstract_only, search_strategy, screening, fulltext_unavailable, fulltext_exclusion, extraction, analysis |

## per_review.csv — one row per (review, arm)
| column | meaning |
|---|---|
| review_id, arm | |
| estimate, lo, hi | the arm's pooled estimate (blank if none) |
| k | studies pooled |
| n_included_total | all studies the arm included (for precision) |
| grade | the arm's certainty rating |
| runtime_min, cost_usd, human_interventions, gate_failures | run metrics |
| divergence | first point of divergence when outside ±10% (protocol 5.2) |

## gate_metrics.csv, gate_episodes.csv — from `scripts/agent_events.py`
Generated from `runs/<review_id>/<arm>/gate_events.jsonl`. The reference assessor fills
`gate_episodes.csv` column `true_error` (1 = the gate found a real error in the project files,
0 = false alarm), blinded to arm; re-running `agent_events.py` keeps existing labels.
