# Agent Reference

Lookup material moved out of [`AGENTS.md`](../AGENTS.md), which keeps only the rules an agent cannot learn by
reading the code. Nothing here is a rule; read it when you need it.

## Pipeline stages and skills

| Stage | Skill                       | Key tasks                                   |
| ----- | --------------------------- | ------------------------------------------- |
| 00    | `/ma-topic-intake`          | Brainstorming, competitor scan, feasibility |
| 01-02 | `/ma-search-bibliography`   | PROSPERO, search, dedupe                    |
| 03    | `/ma-screening-quality`     | Dual-review screening, kappa                |
| 03b   | `/ma-screening-quality`     | Analysis-type confirmation gate (Step 8)    |
| 04    | `/ma-fulltext-management`   | PDF retrieval, Unpaywall                    |
| 04b   | `/ma-fulltext-management`   | Full-text eligibility (`ai_screen.py --stage fulltext`) |
| 05    | `/ma-data-extraction`       | Data extraction, RoB assessment             |
| 06a   | `/ma-meta-analysis`         | Pairwise MA (R scripts 01-12)               |
| 06b   | `/ma-network-meta-analysis` | NMA (R scripts nma_01-15)                   |
| 06c   | `/ma-diagnostic-accuracy`   | DTA: bivariate GLMM, SROC, DTA-NMA          |
| 07    | `/ma-manuscript-quarto`     | Manuscript assembly, rendering              |
| 08    | `/ma-peer-review`           | GRADE assessment, SoF table                 |
| 09    | `/ma-publication-quality`   | QA, overclaim audit, readiness score        |
| 10    | `/ma-submission-prep`       | PROSPERO, final checks, submit              |

Orchestration: `/ma-end-to-end` (whole workflow, resume behaviour) and `/ma-agent-teams` (parallel sessions).

## Repository layout

```
meta-pipe/
├── ma-*/        # one module per stage, each with SKILL.md, scripts/, references/
├── docs/        # design plans and reference notes
├── tooling/     # shared Python tools, hooks, setup
├── packages/    # optional metapipe R package
└── projects/<project-name>/   # TOPIC.txt plus one folder per stage: 01_protocol/, 02_search/, …
```

Worked examples: `projects/ici-breast-cancer/` (pairwise, 5 RCTs; start at its `README.md`) and
`projects/dlbcl-frontline-nma/` (network meta-analysis).

## Agent teams (experimental, optional)

Role prompts live in `ma-agent-teams/prompts/`; print one with
`uv run tooling/python/team_spawn_helper.py --project <name> --role <role> [--list]`. Claude Code automation needs
v2.1.32+ and `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` (copy `.claude/settings.local.json.example`). Other agents:
one session per role, gate with `make check-stage STAGE=<nn>`.

| Role                    | Stages | Owns                        |
| ----------------------- | ------ | --------------------------- |
| protocol-architect      | 00-01  | `01_protocol/**`            |
| search-specialist       | 02     | `02_search/**`              |
| screener-a / screener-b | 03     | `03_screening/**`           |
| fulltext-manager        | 04     | `04_fulltext/**`            |
| data-extractor          | 05     | `05_extraction/**`          |
| statistician            | 06     | `06_analysis/**`            |
| manuscript-writer       | 07     | `07_manuscript/**`          |
| qa-auditor              | 08-09  | `08_reviews/**`, `09_qa/**` |

## Further reading

- [Methods best practices](../ma-end-to-end/references/methods-best-practices.md): estimand + MID, Core GRADE, ROB-ME, robustness set, RAISE
- [Time guidance](../ma-end-to-end/references/time-guidance.md), [Getting started](../GETTING_STARTED.md), [metadat validation](../ma-end-to-end/references/metadat-validation.md)
- NMA: [overview](../ma-network-meta-analysis/references/nma-overview.md), [R guide](../ma-network-meta-analysis/references/nma-r-guide.md), [completion checklist](../ma-network-meta-analysis/references/nma-completion-checklist.md), [nmakit figures](../ma-network-meta-analysis/assets/nmakit/README.md), [arm-level Bayesian template](../ma-network-meta-analysis/assets/r/nma_15_bayes_armlevel.R), [figure styles](../ma-network-meta-analysis/references/nma-figure-styles.md), [metapipe R package](../packages/metapipe/README.md)
- R figures: [guide](../ma-meta-analysis/references/r-figure-guide.md), [forest plots](../ma-meta-analysis/references/r-guides/01-forest-plots.md), [Table 1](../ma-meta-analysis/references/r-guides/05-table1-gtsummary.md), [multi-panel](../ma-meta-analysis/references/r-guides/04-multi-panel.md)
- Journals: [formatting](../ma-publication-quality/references/journal-formatting.md), [supplementary template](../ma-manuscript-quarto/references/supplementary-materials-template.md)
- QA: [assertion catalogue](../ma-end-to-end/references/assertion-catalogue.md), [figure review protocol](../ma-publication-quality/references/figure-review-protocol.md)
