# Agent Instructions

AI-assisted meta-analysis pipeline. **Agent-neutral**: these instructions work with any coding agent
(Claude Code, Codex CLI, Gemini CLI, Cursor, GitHub Copilot, OpenCode, Aider...) and with no agent at all.
`AGENTS.md` is the canonical file; `CLAUDE.md` and `GEMINI.md` are symlinks to it.
Per-agent setup, hooks and LLM backends: [docs/AGENT_PORTABILITY.md](docs/AGENT_PORTABILITY.md).

**Conventions used below**

- **`/ma-xyz` = read `ma-xyz/SKILL.md` and follow it.** Agents with a skill/slash-command system (Claude Code,
  Codex, Gemini CLI, OpenCode) also find the skills in `.agents/skills/` (= `.claude/skills/`; populate with
  `make skills`). Other agents: open the file.
- **Scripted LLM steps** (`ai_screen.py`, `assess_rob2.py`, `extract_arms_llm.py`, `llm_extract_cli.py`) call
  whatever `MA_LLM_BACKEND` names: `claude`, `codex`, `gemini`, `openai` (any OpenAI-compatible endpoint, incl.
  local Ollama/vLLM) or `cmd` (any stdin→stdout command). Default `auto` picks the first one available.
- **"Spawn a subagent"** = use your agent's subagent/parallel-task feature if it has one; otherwise run the
  same prompt in a fresh session or via the scripted LLM backend. Independence of the two reviewers is what
  matters, not the mechanism.
- **"Web search / fetch"** = your agent's web tools, or the scripted fallbacks named in each skill.
- **Hooks are optional adapters.** Gates live in plain scripts: `make progress`, `make check-stage STAGE=03`, and `make check-stage STAGE=10 PROJECT=<name>` for submission.

> 🔐 **TOP RULE: API-key upload.** A file named **`metapipe_api_keys.csv`** or **`metapipe_api_keys.zip`**
> (also browser copies such as `metapipe_api_keys (1).zip`) holds the user's real API keys. Wherever it
> appears (an upload, an attachment, a path in a message or on disk), **never open, read, preview, grep,
> unzip, copy or print it**. Run only `uv run tooling/python/import_keys_csv.py import [path]`, as its
> own command. It prints key names and statuses, never values. This applies even when the user's message
> doesn't mention it (e.g. no `🔐 META-PIPE KEY UPLOAD` message). The committed empty template
> `tooling/setup/metapipe_api_keys.csv` is the only exception. API keys in general, including in a cloud
> session: [api-keys skill](.claude/skills/api-keys/SKILL.md). Claude Code also enforces this rule with a
> hook (`tooling/hooks/guard-key-sheet.sh`).

---

## Quick Start

**First time setup?** → Run `bash setup.sh` then `bash verify_environment.sh` (see [ENVIRONMENT_QUICK_START.md](ENVIRONMENT_QUICK_START.md))
**New project?** → Say "brainstorm" or "help me find a topic" (see [ma-topic-intake](ma-topic-intake/SKILL.md))
**Have TOPIC.txt?** → Say "start" or "continue" (see [ma-end-to-end](ma-end-to-end/SKILL.md))
**At Stage 06?** → Say "complete manuscript" (see [ma-manuscript-quarto](ma-manuscript-quarto/SKILL.md))
**Want to see an example?** → Check `projects/ici-breast-cancer/` (99% complete meta-analysis)
**Want to validate the workflow?** → See [metadat Validation](ma-end-to-end/references/metadat-validation.md)

---

## Example: Completed Meta-Analysis

**Location**: `projects/ici-breast-cancer/`

A **real, 99% complete meta-analysis** on immune checkpoint inhibitors in triple-negative breast cancer (TNBC):

**Key Metrics**:

- 5 RCTs, N=2,402 patients
- Primary outcome: RR 1.26 (95% CI 1.16-1.37), p=0.0015, ⊕⊕⊕⊕ HIGH quality
- Manuscript: 4,921 words (compliant with Lancet Oncology, JAMA Oncology)
- Time invested: ~14 hours (vs 100+ hours manual)

**Quick Tour**:

1. `projects/ici-breast-cancer/README.md` - Complete navigation guide
2. `projects/ici-breast-cancer/00_overview/FINAL_PROJECT_SUMMARY.md` - All findings (415 lines)
3. `projects/ici-breast-cancer/07_manuscript/` - Full manuscript (5 sections + 7 tables)
4. `projects/ici-breast-cancer/06_analysis/` - All R scripts + results

**Use this as a template** when starting your own meta-analysis.

---

## 📁 Project Structure (IMPORTANT)

**All projects are now in `projects/<project-name>/` directory.**

```
meta-pipe/
├── ma-*/                    # Framework code modules (each has SKILL.md)
├── docs/                    # Design plans and reference notes
├── tooling/                 # Shared tools and scripts
└── projects/                # All your meta-analysis projects
    ├── ici-breast-cancer/   # Example: complete pairwise meta-analysis
    ├── dlbcl-frontline-nma/ # Example: network meta-analysis
    └── your-project/        # Your new projects go here
        ├── 01_protocol/
        ├── 02_search/
        ├── ...
        └── TOPIC.txt
```

**When running commands**: Replace `<project-name>` with your actual project name.

---

## Pipeline Stages & Skills

**Each stage has a dedicated skill with commands and workflow guidance**

| Stage | Skill                       | Key Tasks                           | Invoke                           |
| ----- | --------------------------- | ----------------------------------- | -------------------------------- |
| 00    | `/ma-topic-intake`          | Brainstorming, competitor scan, feasibility | `/brainstorm` or use skill |
| 01-02 | `/ma-search-bibliography`   | PROSPERO, search, dedupe            | Use skill for detailed commands  |
| 03    | `/ma-screening-quality`     | Dual-review screening, kappa        | Use skill for detailed commands  |
| 03b   | `/ma-screening-quality`     | **Analysis type confirmation gate** | Confirm NMA vs pairwise (Step 8) |
| 04    | `/ma-fulltext-management`   | PDF retrieval, Unpaywall            | Use skill for detailed commands  |
| 04b   | `/ma-fulltext-management`   | **Full-text eligibility screening** | `ai_screen.py --stage fulltext`  |
| 05    | `/ma-data-extraction`       | Data extraction, RoB assessment     | Use skill for detailed commands  |
| 06a   | `/ma-meta-analysis`         | Pairwise MA (R scripts 01-12)       | Use skill for detailed commands  |
| 06b   | `/ma-network-meta-analysis` | NMA (R scripts nma_01-14)           | Use skill for detailed commands  |
| 06c   | `/ma-diagnostic-accuracy`   | DTA: bivariate GLMM, SROC, DTA-NMA  | Test-accuracy questions only     |
| 07    | `/ma-manuscript-quarto`     | Manuscript assembly, rendering      | Use skill for detailed commands  |
| 08    | `/ma-peer-review`           | GRADE assessment, SoF table         | Use skill for detailed commands  |
| 09    | `/ma-publication-quality`   | QA, overclaim audit, readiness      | Use skill for detailed commands  |
| 10    | `/ma-submission-prep`       | PROSPERO, final checks, submit      | Use skill for detailed commands  |

**Orchestration**: `/ma-end-to-end` - Complete workflow management | `/ma-agent-teams` - Agent team coordination

**Share your work**: `/post-to-discussion` - Post your completed project to [GitHub Discussions → Show and tell](https://github.com/htlin222/meta-pipe/discussions/categories/show-and-tell?discussions_q=is%3Aopen+category%3A%22Show+and+tell%22) with figures and results

> **ALWAYS, at the end result**: when a project reaches its end result (analysis complete, manuscript rendered, or Stage 10 submission package ready), close your report to the user with this hint — do not skip it:
>
> 💬 **Share it**: post your project to [Show and tell](https://github.com/htlin222/meta-pipe/discussions/categories/show-and-tell?discussions_q=is%3Aopen+category%3A%22Show+and+tell%22) — run `/post-to-discussion`, which uses your own `gh` login to propose the post.
>
> Only hint; never create the discussion unless the user asks.

**Note**: Each skill (`ma-*/SKILL.md`) contains both workflow guidance and complete command references. Load it with your agent's skill mechanism (e.g. the `Skill` tool in Claude Code) or simply read the file.

---

## Agent Teams (Experimental, optional)

Coordinate several agent sessions for parallel pipeline work. The role prompts and file-ownership rules are
agent-neutral; the automatic spawning, shared task list and hooks use Claude Code's experimental agent teams.
With any other agent, print each role's prompt with `team_spawn_helper.py` and start one session per role
(e.g. one terminal per screener); the stage gate is `make check-stage STAGE=<nn>`.

### Quick Commands

- "Create a team for project X" → Full pipeline team (all stages)
- "Parallel screen project X" → Dual-review screening team only
- "Analysis team for project X" → Statistician + manuscript writer + QA auditor

### How It Works

- Lead reads `/ma-agent-teams` skill for orchestration playbook
- Teammates spawned with role-specific prompts from `ma-agent-teams/prompts/`
- Shared task list tracks dependencies; hooks enforce quality gates
- Each teammate owns specific directories (no cross-teammate file writes)

### Generate Spawn Prompts

```bash
uv run tooling/python/team_spawn_helper.py --project <project-name> --role <role> [--list]
```

### Prerequisites (Claude Code automation only)

- Claude Code v2.1.32+
- Enabled via `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` in `.claude/settings.local.json` (git-ignored; start with `cp .claude/settings.local.json.example .claude/settings.local.json`)

### Team Roles

| Role                    | Stages | File Ownership              |
| ----------------------- | ------ | --------------------------- |
| protocol-architect      | 00-01  | `01_protocol/**`            |
| search-specialist       | 02     | `02_search/**`              |
| screener-a / screener-b | 03     | `03_screening/**`           |
| fulltext-manager        | 04     | `04_fulltext/**`            |
| data-extractor          | 05     | `05_extraction/**`          |
| statistician            | 06     | `06_analysis/**`            |
| manuscript-writer       | 07     | `07_manuscript/**`          |
| qa-auditor              | 08-09  | `08_reviews/**`, `09_qa/**` |

---

## When User Says "Start" or "See TOPIC.txt"

⚠️ **MANDATORY FIRST STEP**: Run the competitor scan, then the 4-hour feasibility assessment ([Feasibility Checklist](ma-topic-intake/references/feasibility-checklist.md)) before any data extraction or protocol writing.

**Competitor scan (fail-closed)**: `cd tooling/python && uv run ../../ma-topic-intake/scripts/topic_competitor_scan.py --candidates <file>.yaml [--project <name>]`
searches the three protocol registries, PROSPERO (`prospero_client.py`), [INPLASY](https://inplasy.com/projects/) (`inplasy_client.py`) and [OSF Registries](https://osf.io/registries) (`osf_client.py`), and recent PubMed SR/MA/NMA and decides `GO` / `PENDING_REVIEW` / `HOLD_OR_REJECT` / `REJECT` / `UNKNOWN`.
A failed, truncated or unverified search is `UNKNOWN`, never "no competitors". See [ma-topic-intake Step 0](ma-topic-intake/SKILL.md).

**Why**: Prevents 10-40 hours of wasted work on unanswerable research questions.

Then proceed:

1. **Ask for project name** if not already specified
2. **Read `projects/<project-name>/TOPIC.txt`** to understand the research question
3. **Check project state** - which stages are complete in `projects/<project-name>/`?
4. **Ask only essential questions** before proceeding:
   - Databases to search — **PubMed + Scopus are mandatory minimum** (the pipeline minimum); optionally add Embase, Cochrane
   - Date range limits?
   - Language restrictions?
   - Study design (RCTs only, or include observational?)
5. **Preliminary analysis type** (two-stage decision — confirmed after screening):
   - If TOPIC.txt describes ≥3 treatments → `analysis_type.preliminary: nma_candidate` (provisional)
   - If TOPIC.txt describes 2 treatments → `analysis_type.preliminary: pairwise`
   - Copy `analysis-type-decision-template.md` → `01_protocol/analysis-type-decision.md`, fill Stage 1
   - **`nma_candidate` requires confirmation after screening** (see Step 3b in end-to-end)
6. **Initialize project** if not done:
   ```bash
   cd "$(git rev-parse --show-toplevel)"
   uv run tooling/python/init_project.py --name <project-name>
   ```
7. **Execute pipeline stages** in order, validating at each step

**⚠️ IMPORTANT**: All project data is in `projects/<project-name>/`. All commands are in module-specific `SKILL.md` files.

---

## When User Says "Continue" or "Status"

See [ma-end-to-end/SKILL.md](ma-end-to-end/SKILL.md) for detailed resume behavior.

**Quick summary**:

```bash
cd "$(git rev-parse --show-toplevel)"/tooling/python

# 1. Check project status
uv run project_status.py --project <project-name> --verbose

# 2. Show last session summary
uv run session_log.py --project <project-name> resume

# 3. Check for NEXT_STEPS file
ls -t projects/<project-name>/NEXT_STEPS_*.md | head -1
```

Then provide personalized report with next actions.

---

## When User Says "Complete Manuscript" or "Prepare for Submission"

See [ma-manuscript-quarto/SKILL.md](ma-manuscript-quarto/SKILL.md) for detailed workflow.

**Phase 1 (MANDATORY)**: Fill `manuscript_outline.md` and get user approval before writing any sections.

**Phase 2**: Use the **meta-manuscript-assembly** skill (6-8 hours to 90% publication-ready manuscript)

**Phase 3 (QUALITY REFINEMENT)** ⚠️ **DO NOT SKIP** - See [ma-submission-prep](ma-submission-prep/SKILL.md)

- Transforms 90% → 95-98% readiness (+10% acceptance rate)
- 5 Required Items (Total: 2-3 hours)
- ROI: Prevents 6-12 months revision delay

---

## Rules

- **Environment**:
  - First-time setup: `bash setup.sh` (a few minutes, one-time); R packages: `make r-deps` (`tooling/setup/r_deps.R`, one manifest `r-packages.txt`, binaries)
  - Verify anytime: `bash verify_environment.sh` (2 min)
  - See [ENVIRONMENT_QUICK_START.md](ENVIRONMENT_QUICK_START.md) for details
- **Python**: Always `uv run`, never `python3` directly
- **Dependencies**:
  - Python: `uv add <package>` in `tooling/python/`
  - R: `install.packages()` then `renv::snapshot()` in project root
- **API keys**: Read from `.env` ([ma-search-bibliography/references/api-setup.md](ma-search-bibliography/references/api-setup.md)). In a cloud session, first use the platform's secure entry form if your agent has one (Claude Code: `request_credential`, then `import_keys_csv.py proxy <KEY>`), else the CSV route of the [api-keys skill](.claude/skills/api-keys/SKILL.md); never ask for a key in chat
  - Secret values in `.env` are 1Password `op://` refs. Run credentialed scripts as `op run --env-file=.env -- uv run ...` (or start the agent session itself via `op run --env-file=.env -- <your-agent>`, e.g. `claude`, `codex`, `gemini`); `env_utils.load_dotenv` never overrides injected values.
- **Rounds**: Keep all `round-XX` data, never overwrite
- **Delete**: Use `rip` not `rm`
- **AI disclosure**: scripted LLM steps log to `00_overview/ai_use_log.jsonl`; run `uv run tooling/python/ai_disclosure.py --project <name>` before submission (RAISE)
- **LLM backend**: scripted LLM steps use `MA_LLM_BACKEND` / `MA_LLM_MODEL` and run `MA_LLM_CONCURRENCY` (default 6) calls in parallel, with output identical to a serial run (see [docs/AGENT_PORTABILITY.md](docs/AGENT_PORTABILITY.md)); never hard-code one vendor's CLI in new scripts, import `tooling/python/llm_backend.py`

---

## Decision Points (Ask User)

Only ask if information is missing from TOPIC.txt:

- Target population, intervention, comparator, outcomes (PICO)
- **Analysis type (pairwise vs network)**: preliminary by treatment count (≥3 → `nma_candidate`), confirmed after screening with transitivity assessment
- Additional databases beyond PubMed + Scopus (mandatory minimum): Embase? Cochrane?
- Risk-of-bias tool (RoB 2 vs ROBINS-I)
- Effect measure (RR/OR/HR/SMD/MD)
- Subgroup variables

---

## Documentation Quick Links

**Essential Guides**:

- [Methods Best Practices](ma-end-to-end/references/methods-best-practices.md) - current methodology defaults (estimand + MID, Core GRADE, ROB-ME, robustness set, exchangeability, RAISE AI disclosure) and where each runs
- [Time Investment Guidance](ma-end-to-end/references/time-guidance.md) - Realistic timeline expectations (22-32 hours)
- [Getting Started](GETTING_STARTED.md) - Detailed step-by-step guide

**Module-Specific**:

- Each `ma-*/SKILL.md` contains commands, validation criteria, and key outputs
- Each `ma-*/references/` contains detailed methodology guides

**Network Meta-Analysis** (for ≥3 treatments):

- [NMA Overview](ma-network-meta-analysis/references/nma-overview.md) - When to use NMA vs pairwise MA (10 min)
- [NMA R Guide](ma-network-meta-analysis/references/nma-r-guide.md) - Step-by-step Bayesian NMA workflow (30-45 min)
- [NMA Completion Checklist](ma-network-meta-analysis/references/nma-completion-checklist.md) - 25-item systematic checklist
- [NMA Publication Figures (nmakit)](ma-network-meta-analysis/assets/nmakit/README.md) - one-call journal-style network graph / league table / forest / beading plot with figure QC loop. Template: `nma_14_publication_figures.R`, then `uv run ../../ma-network-meta-analysis/scripts/validate_nma_outputs.py --root ../../projects/<project-name>` checks its QC
- [Arm-level Bayesian NMA template](ma-network-meta-analysis/assets/r/nma_15_bayes_armlevel.R) - one-file gemtc model for binary arm-level counts, plus `nma_15_run_sensitivity.sh`; install R deps with `Rscript tooling/setup/r_deps.R --groups nma`
- [metapipe R package](packages/metapipe/README.md) (optional) - the same NMA engines as functions: `mp_nma()` (nmakit) and `mp_bayes_nma()` (nma_15), results identical to the scripts (parity-tested); `make metapipe`
- [NMA Figure Styles](ma-network-meta-analysis/references/nma-figure-styles.md) - Lancet / BMJ house conventions (set `NMA_FIG_STYLE`)

**R Resources**:

- [R Figure Generation Guide](ma-meta-analysis/references/r-figure-guide.md) - Task-based guides
  - [Forest Plots](ma-meta-analysis/references/r-guides/01-forest-plots.md) - 15-30 min
  - [Table 1](ma-meta-analysis/references/r-guides/05-table1-gtsummary.md) - 30-60 min
  - [Multi-Panel Figures](ma-meta-analysis/references/r-guides/04-multi-panel.md) - 15-20 min

**Journal Preparation**:

- [Journal Formatting](ma-publication-quality/references/journal-formatting.md) - Lancet/JAMA/Nature Medicine requirements
- [Supplementary Materials Template](ma-manuscript-quarto/references/supplementary-materials-template.md)

**Example Project**:

- [ICI in TNBC Meta-Analysis](projects/ici-breast-cancer/) - Complete 99% finished project (5 RCTs, N=2,402)
  - See `projects/ici-breast-cancer/README.md` for navigation
  - Use as template for your own meta-analysis

---

## QA Thresholds

See [ma-end-to-end/SKILL.md](ma-end-to-end/SKILL.md) for complete QA threshold table.

Repository CI checks module structure and local documentation links with
`uv run --project tooling/python tooling/python/validate_skills.py --check-links`.

**Key validation points**:

- Dual-review kappa ≥ 0.60
- Figure DPI ≥ 300, and every figure rasterised and looped until it passes: `figure_qc.py` + an independent reviewer agent comparing it with real published figures ([figure review protocol](ma-publication-quality/references/figure-review-protocol.md))
- Rendered PDF layout: `pdf_layout_audit.py` no FAIL (no overprinted/overflowing tables), looped fix → re-render → re-audit; flagged pages rasterised to `09_qa/pdf_layout/`
- PRISMA checklist 27/27 (or 32/32 for NMA)
- Manuscript length: `length_lint.py` no FAIL — sections, paragraph counts and paragraph lengths inside the range of published articles of the same type ([length linter](ma-manuscript-quarto/SKILL.md))
- Stage assertions: `stage_assertions.py --all` no FAIL — data integrity at the stage that produces the data (search audit, screening coverage + kappa, full-text reconciliation, plausible extracted numbers with source locations, analysis rerun on the current data, RoB for every study by name, PRISMA reconciliation); enforced for new projects, catalogue in [assertion-catalogue.md](ma-end-to-end/references/assertion-catalogue.md)
- Methods gate: `methods_gate.py --all` no FAIL — content checks against the protocol's `analysis_plan` (time-point rule, evidence profile, MID-based wording, harms caveat, certainty/indirectness, software and data statements); also an end-of-turn hook ([Methods gate](ma-end-to-end/SKILL.md#methods-gate))
- Stage 10 submission gate passes for the reviewed snapshot ([release procedure](ma-end-to-end/SKILL.md#submission-gate))

---

## Phase 2 Enhancements (2026-02-17)

**AI Automation**: 95-98% (up from 85-90%)

See [ma-publication-quality/SKILL.md](ma-publication-quality/SKILL.md) for details on:

1. **`publication_readiness_score.py`** — Objective 0-100% score (8 components)
2. **`validate_nma_outputs.py`** — NMA-specific validation (7 checks)
3. **Enhanced `claim_audit.py`** — Overclaim detection (12 patterns)
4. **`nma-completion-checklist.md`** — 25-item pre-submission checklist

**Impact**:

- Manual QA time: 8-12h → **3-4h** (-60%)
- NMA checklist errors: 40% → **<5%**
- Overclaim detection: 0% → **95%**
- Publication readiness clarity: Subjective → **Objective 0-100%**
