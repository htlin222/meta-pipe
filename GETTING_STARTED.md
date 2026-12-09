# Getting Started

Quick guide to set up and run the meta-analysis pipeline.

## Prerequisites

- `uv` on PATH
- R (≥ 4.2) + `renv`
- Quarto
- API keys in `.env` ([setup guide](ma-search-bibliography/references/api-setup.md))

## 0. Configure API Keys

```bash
cp .env.example .env  # Edit with your keys
```

Minimum: `PUBMED_API_KEY` — [Get from NCBI](https://www.ncbi.nlm.nih.gov/account/)

## 1. Initialize Project

```bash
cd "$(git rev-parse --show-toplevel)"
uv run tooling/python/init_project.py --name <project-name>
```

This creates `projects/<project-name>/` with all stage folders and a `TOPIC.txt` file.

## 2. Edit TOPIC.txt

Write your research question in `projects/<project-name>/TOPIC.txt`.

Or say **"brainstorm"** to get interactive help refining your topic.

Before committing to a topic, check nobody is already doing it (PROSPERO + INPLASY + OSF registries + recent PubMed reviews):

```bash
cd tooling/python
uv run ../../ma-topic-intake/scripts/prospero_client.py health
uv run ../../ma-topic-intake/scripts/inplasy_client.py health
uv run ../../ma-topic-intake/scripts/osf_client.py health
uv run ../../ma-topic-intake/scripts/topic_competitor_scan.py \
    --candidates ../../ma-topic-intake/references/competitor-scan-candidates.example.yaml
```

Only a `GO` clears the topic; `UNKNOWN` means a search failed and is never a pass. See [ma-topic-intake](ma-topic-intake/SKILL.md) Step 0.

## 3. Run the Pipeline

All stage-by-stage commands are in **[AGENTS.md](AGENTS.md)** — the single source of truth for the pipeline.

| Stage | Section in AGENTS.md | Key Output         |
| ----- | -------------------- | ------------------ |
| 01    | Protocol & PROSPERO  | pico.yaml          |
| 02    | Search               | dedupe.bib         |
| 03    | Screening            | decisions.csv      |
| 04    | Fulltext             | manifest.csv       |
| 05    | Extraction           | extraction.csv     |
| 06    | Analysis (R)         | figures/, tables/  |
| 07    | Manuscript           | manuscript.pdf     |
| 08    | GRADE                | grade_summary.md   |
| 09    | QA                   | final_qa_report.md |

### Network meta-analysis figures (Stage 06b)

For a journal-styled network graph, league table, forest plot and beading plot with automatic figure QC:

```bash
cd projects/<project-name>/06_analysis
cp ../../../ma-network-meta-analysis/assets/r/nma_14_publication_figures.R .
Rscript nma_14_publication_figures.R          # outputs in nmakit/ (figures, tables, report.md)
cd ../../../tooling/python
uv run ../../ma-network-meta-analysis/scripts/validate_nma_outputs.py --root ../../projects/<project-name>
```

Set `NMA_FIG_STYLE <- "bmj"` (default `"lancet"`) in `nma_01_setup.R` to match the target journal.
See [nmakit README](ma-network-meta-analysis/assets/nmakit/README.md).

## 4. Validate a submission

Run `make check-stage STAGE=10 PROJECT=<name>` after the journal-format render,
review and artifact inventory have been recorded. Follow the
[submission gate procedure](ma-end-to-end/SKILL.md#submission-gate) to resolve
each block in `09_qa/final_qa_report.md`.

## 5. Example Project

See `projects/ici-breast-cancer/` for a complete (99%) meta-analysis you can use as a template.

Generate a screening guide from the bundled protocol and deduplicated bibliography.

```bash
uv run --project tooling/python tooling/python/generate_quickstart_guide.py \
  --project ici-breast-cancer --stage screening --out /tmp/screening-guide.md
```

## Notes

- Always use `uv run` for Python scripts, never `python3` directly
- Use `uv add <package>` for dependencies
- Keep all `round-XX` data (never overwrite)
- Use `rip` not `rm` for deletions
- If PRISMA shows NA, check that `db_counts.csv` and `decisions.csv` exist
