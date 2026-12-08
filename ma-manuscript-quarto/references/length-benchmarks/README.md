# Length benchmarks

Word counts measured from published open-access articles, used by `scripts/length_lint.py`.
Each JSON holds per-article paragraph counts by section, abstract and summary-box counts, and the
ranges across articles (`summary`). No article text is stored.

| File | Articles | Journal | Design |
|---|---|---|---|
| `bmj_nma.json` | Karlsson 2024 (PMC11409395), Yao 2024 (PMC10823535), Händel 2023 (PMC10152340), Xu 2018 (PMC6222274) | BMJ | network meta-analysis |

Counting rule (same for drafts and articles): one paragraph = one `<p>` (draft: one block between blank
lines); words = whitespace tokens; citations, headings, tables, figures, legends, formulas and back
matter removed; the summary box is counted separately. Build a new benchmark with
`scripts/build_length_benchmark.py`; pick 3-6 recent articles of the same journal and design.
