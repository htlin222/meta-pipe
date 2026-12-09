# Getting started with meta-pipe

[繁體中文](GETTING_STARTED.zh-TW.md)

Set up your first systematic review, check whether the question is already being studied, and follow the pipeline through analysis and manuscript preparation. You can use a coding agent or run the stages from a terminal.

![Pipeline from topic and protocol through search, screening, extraction, analysis, manuscript, and submission checks](docs/assets/getting-started/pipeline-en.png)

| Start here | If you want to… |
| --- | --- |
| [Set up the environment](#1-set-up-the-environment) | Install dependencies and configure search credentials |
| [Create a project](#2-create-a-project-and-write-the-question) | Create your workspace and record the review question |
| [Run the pipeline](#3-check-the-topic-and-run-the-pipeline) | Start with an agent or run the topic check yourself |
| [Try a worked example](#4-try-a-worked-example) | Preview screening and network meta-analysis figures |

## 1. Set up the environment

From the root of your clone, run setup and verify the installation.

```bash
bash setup.sh
bash verify_environment.sh
```

Python tools use `uv`, statistical analyses use R, and manuscript rendering uses Quarto. Install JAGS if your analysis uses Bayesian NMA. For prerequisites and troubleshooting, see the [environment guide](ENVIRONMENT_QUICK_START.md).

### Configure API keys

If you can edit the workspace locally, create `.env` from the template and keep any existing file.

```bash
if [ ! -f .env ]; then cp .env.example .env; fi
```

Add your `PUBMED_API_KEY`. The credential template requires only this key. For the evidence search in Stage 02, the pipeline uses PubMed and Scopus as its minimum database set. Set up Scopus access separately for automated retrieval. You can use 1Password `op://` references for locally managed credentials. [API setup guide](ma-search-bibliography/references/api-setup.md)

If you cannot edit `.env` in the cloud workspace, fill in the [blank key sheet](tooling/setup/metapipe_api_keys.csv) on your device. Upload it as `metapipe_api_keys.zip` if possible. Use the message printed by the command below. The importer handles the attachment and reports key names and statuses only.

```bash
uv run tooling/python/import_keys_csv.py prompt
```

![Cloud API key workflow: fill the template, upload a ZIP with the specified filename, and let the importer write .env and report only key names and statuses](docs/assets/getting-started/cloud-en.png)

## 2. Create a project and write the question

```bash
uv run tooling/python/init_project.py --name my-meta-analysis
```

Edit `projects/my-meta-analysis/TOPIC.txt`. Include the population, intervention or exposure, comparator, outcomes, and eligible study designs if you know them. If you are still choosing a question, ask your coding agent to **“Help me brainstorm a topic.”**

## 3. Check the topic and run the pipeline

**With an agent.** Open the repository in a coding agent and say **“Start project my-meta-analysis.”** The agent follows [AGENTS.md](AGENTS.md). It starts with the competitor scan and feasibility assessment before drafting the protocol.

**From a terminal.** Copy the candidate template and tailor it to the question in `TOPIC.txt`. The scan checks PROSPERO, INPLASY, OSF Registries, and recent PubMed reviews, and groups duplicate registrations across registries.

```bash
cp ma-topic-intake/references/competitor-scan-candidates.example.yaml \
  projects/my-meta-analysis/01_protocol/candidates.yaml
# Edit candidates.yaml before running the scan.
uv run --project tooling/python ma-topic-intake/scripts/topic_competitor_scan.py \
  --candidates projects/my-meta-analysis/01_protocol/candidates.yaml \
  --project my-meta-analysis
```

![Topic check: verify coverage in PROSPERO, INPLASY, OSF, and PubMed, then review flagged records and confirm novelty and feasibility. Failed or incomplete searches return UNKNOWN](docs/assets/getting-started/topic-en.png)

Open `01_protocol/competitor-scan/report.md` inside the project and review flagged records. `GO` clears the automated scan. `PENDING_REVIEW` means the flagged records or feasibility questions still need adjudication. If the result is `UNKNOWN`, resolve the failed, incomplete, or unverified search and rerun it. Complete the feasibility assessment before drafting the protocol. [Topic intake and decision rules](ma-topic-intake/SKILL.md)

### Find the next stage

Each stage’s guide lists the commands and validation checks. The paths below are relative to your project folder.

| Stage | Guide | Outputs to look for |
| --- | --- | --- |
| 00 | [Topic intake](ma-topic-intake/SKILL.md) | `TOPIC.txt`, `01_protocol/competitor-scan/report.md` |
| 01–02 | [Protocol and search](ma-search-bibliography/SKILL.md) | `01_protocol/pico.yaml`, `02_search/round-01/dedupe.bib` |
| 03 | [Dual-review screening](ma-screening-quality/SKILL.md) | `03_screening/round-01/decisions.csv`, agreement report |
| 04 | [Full-text retrieval and eligibility](ma-fulltext-management/SKILL.md) | `04_fulltext/manifest.csv`, `04_fulltext/fulltext_decisions.csv` |
| 05 | [Data extraction and risk of bias](ma-data-extraction/SKILL.md) | `05_extraction/extraction.csv`, source records and bias assessments |
| 06 | Analyze the data: [pairwise](ma-meta-analysis/SKILL.md), [network](ma-network-meta-analysis/SKILL.md), or [diagnostic accuracy](ma-diagnostic-accuracy/SKILL.md) | `06_analysis/` scripts, tables, and figures |
| 07–08 | [Manuscript](ma-manuscript-quarto/SKILL.md) and [evidence certainty](ma-peer-review/SKILL.md) | `07_manuscript/index.pdf`, `08_reviews/grade_summary.csv` |
| 09–10 | [Publication QA](ma-publication-quality/SKILL.md) and [submission](ma-submission-prep/SKILL.md) | `09_qa/final_qa_report.md`, journal submission package |

During screening, resolve reviewer disagreements and confirm the study network supports NMA if you are considering that route. Record the decision before analysis. To resume, ask the agent to **“Continue project my-meta-analysis”** or check progress from the terminal. [End-to-end workflow](ma-end-to-end/SKILL.md)

```bash
uv run --project tooling/python tooling/python/project_status.py \
  --project my-meta-analysis --verbose
```

Keep each `round-XX` folder. If a PRISMA count shows `NA`, check that `db_counts.csv` and `decisions.csv` exist for the relevant round. Use `uv add` in `tooling/python/` when adding Python dependencies.

### Validate a submission

After rendering the journal formats, recording the reviews and sealing the
artifact manifest, run `make check-stage STAGE=10 PROJECT=my-meta-analysis`.
The report in `09_qa/final_qa_report.md` identifies any unresolved checks.
[Submission gate procedure](ma-end-to-end/SKILL.md#submission-gate)

## 4. Try a worked example

The [ICI-TNBC example](projects/ici-breast-cancer/) includes screening records, analyses, and a manuscript. Create a screening guide from its bundled protocol and deduplicated bibliography.

```bash
uv run --project tooling/python tooling/python/generate_quickstart_guide.py \
  --project ici-breast-cancer --stage screening --out /tmp/screening-guide.md
```

### Network meta-analysis figures (Stage 06b)

Run nmakit with the bundled example to preview its journal-style figures. For BMJ styling, use `--style bmj`.

```bash
Rscript ma-network-meta-analysis/assets/nmakit/run_nma.R \
  --example continuous --style lancet --outdir /tmp/nma_demo
```

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/nma-showcase-dark.png">
  <img src="docs/assets/readme/nma-showcase-light.png" alt="nmakit example showing a network graph, league table, forest plot, and beading plot with the dopamine agonist dataset from netmeta">
</picture>

For your own Stage 06b analysis, set the effect measure, reference treatment, and style to match the protocol. The `nma_14_publication_figures.R` template produces figures, tables, and a report in `06_analysis/nmakit/`. Run the output validator from the repository root after generating the project figures. [NMA stage guide](ma-network-meta-analysis/SKILL.md) · [nmakit inputs and options](ma-network-meta-analysis/assets/nmakit/README.md)

```bash
uv run --project tooling/python ma-network-meta-analysis/scripts/validate_nma_outputs.py \
  --root projects/my-meta-analysis
```
