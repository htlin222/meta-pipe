# Extraction Instructions: <project-name>

Give the same file to both extractors. Each works alone and does not see the other's output.

## Scope

- Trial list: `04_fulltext/trials_for_fulltext.csv` (one row per trial unit).
- Outcome: <primary outcome, exact definition, e.g. "pCR = ypT0/is ypN0">.
- Population: <analysis population; ITT preferred, evaluable as sensitivity>.
- Nodes: map each arm to one node from `04_fulltext/nma_eligibility.md`. If an arm fits no node, write `UNMAPPED` and explain.

## Output

Write `05_extraction/extractor_<k>/arms.csv` with one row per arm:

| column | content |
|---|---|
| study | short trial name (same spelling as the trial list) |
| arm | arm label as reported |
| node | node code |
| event | number of patients with the outcome |
| n | denominator (ITT) |
| n_evaluable | denominator for the evaluable population, if reported |
| derived | `yes` if the count was calculated from a percentage |
| source | PMID, DOI, NCT number, or URL |
| quote | verbatim text or table cell supporting `event` and `n` |
| notes | anything unusual (pooled arms, response-adapted design, subgroup only) |

Also write `report.md`: sources searched, trials not found, assumptions made.

## Rules

1. Every number needs a source and a verbatim quote. Do not use numbers from memory.
2. If counts are reported only as percentages, derive them (round to the nearest integer), set `derived = yes`, and quote the percentage.
3. Prefer the primary publication; then the registry results; then regulatory documents; then conference abstracts. Record which one you used.
4. Save downloaded full texts only to `04_fulltext/fulltext_cache/` (not committed).
5. Keep scratch files in your own `work_<role>/` folder. Use absolute paths.
6. Leave a cell empty rather than guessing, and say why in `notes`.
