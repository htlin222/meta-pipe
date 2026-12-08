---
name: meta-pipe
description: AI-assisted systematic review and meta-analysis pipeline, from topic brainstorming to a submission-ready manuscript. Covers PRISMA search (PubMed, Scopus), dual-review screening, full-text retrieval, data extraction and risk of bias, pairwise and network meta-analysis in R, GRADE, Quarto manuscript assembly and publication QA. Use when the user wants to plan, run, resume or finish a meta-analysis or systematic review.
---

# meta-pipe

The whole meta-pipe framework, packaged as one skill. Every path below is
relative to this skill's folder. Each stage is its own module with a `SKILL.md`:
read the one for the current stage before acting.

## Route by intent

| User says | Read |
| --- | --- |
| "brainstorm", "help me find a topic" | `brainstorm-topic/SKILL.md`, then `ma-topic-intake/SKILL.md` |
| "start", "continue", "status" | `ma-end-to-end/SKILL.md` |
| "complete manuscript" | `ma-manuscript-quarto/SKILL.md` |
| Parallel / team work | `ma-agent-teams/SKILL.md` |

## Stages

| Stage | Module |
| --- | --- |
| 00 Topic & feasibility | `ma-topic-intake/` |
| 01-02 Protocol, search, dedupe | `ma-search-bibliography/` |
| 03 Screening, analysis-type gate | `ma-screening-quality/` |
| 04 Full text & eligibility | `ma-fulltext-management/` |
| 05 Extraction & risk of bias | `ma-data-extraction/` |
| 06a Pairwise MA | `ma-meta-analysis/` |
| 06b Network MA | `ma-network-meta-analysis/` |
| 07 Manuscript | `ma-manuscript-quarto/` |
| 08 GRADE, peer review | `ma-peer-review/` |
| 09 QA, overclaim audit | `ma-publication-quality/` |
| 10 Submission | `ma-submission-prep/` (start at its `README.md`) |

`AGENTS.md` (= `CLAUDE.md`) holds the full operating rules; `projects/ici-breast-cancer/` is a
worked example to copy from.

## Rules that always apply

- Run the feasibility checklist (`ma-topic-intake/references/feasibility-checklist.md`) before any protocol or extraction work.
- Projects live in `projects/<project-name>/`; create one with `uv run tooling/python/init_project.py --name <project-name>`.
- Python: always `uv run` (dependencies in `tooling/python/pyproject.toml`), never bare `python3`.
- First run on a machine: `bash setup.sh`, then `bash verify_environment.sh`.
- PubMed + Scopus is the minimum search; API keys come from `.env` (see `.env.example`).
- Keep every `round-XX` output; never overwrite.
- QA gates: kappa ≥ 0.60, figures ≥ 300 dpi, PRISMA 27/27 (32/32 for NMA), readiness score ≥ 95%.
