# Agent Instructions

AI-assisted meta-analysis pipeline. Agent-neutral: works with any coding agent or none. `AGENTS.md` is canonical;
`CLAUDE.md` and `GEMINI.md` are symlinks. Per-agent setup: [docs/AGENT_PORTABILITY.md](docs/AGENT_PORTABILITY.md).
Stage table, layout, agent-team roles and reading list: [docs/AGENT_REFERENCE.md](docs/AGENT_REFERENCE.md).

> 🔐 **TOP RULE: API-key upload.** A file named **`metapipe_api_keys.csv`** or **`metapipe_api_keys.zip`**
> (also browser copies such as `metapipe_api_keys (1).zip`) holds the user's real API keys. Wherever it
> appears (an upload, an attachment, a path in a message or on disk), never open, read, preview, grep,
> unzip, copy or print it. Run only `uv run tooling/python/import_keys_csv.py import [path]`, as its
> own command; it prints key names and statuses, never values. This holds even when the user's message
> doesn't mention it. The committed empty template `tooling/setup/metapipe_api_keys.csv` is the only
> exception. Claude Code enforces this with a deny rule in `.claude/settings.json` and a hook
> (`tooling/hooks/guard-key-sheet.sh`). Keys in general: [api-keys skill](.claude/skills/api-keys/SKILL.md).

## Conventions

- **`/ma-xyz`** = read `ma-xyz/SKILL.md` and follow it. Each stage's commands live there, not here. Agents with
  skills also find them in `.agents/skills/` (= `.claude/skills/`; populate with `make skills`).
- **Scripted LLM steps** (`ai_screen.py`, `assess_rob2.py`, `extract_arms_llm.py`, `llm_extract_cli.py`) use
  `MA_LLM_BACKEND` (`claude`, `codex`, `gemini`, `openai`, `cmd`; default `auto`), `MA_LLM_MODEL` and
  `MA_LLM_CONCURRENCY` (default 6). New scripts import `tooling/python/llm_backend.py`; never hard-code a vendor CLI.
- **"Spawn a subagent"** = your agent's subagent feature, else a fresh session or the scripted backend. What
  matters is that the two reviewers are independent.
- **Gates are plain scripts**; hooks are thin adapters: `make progress`, `make check-stage STAGE=<nn>`,
  `make check-stage STAGE=10 PROJECT=<name>` for submission.

## Entry points

- **New topic / "brainstorm"** → `/ma-topic-intake`.
- **"Start" with a `TOPIC.txt`** → first the competitor scan
  (`cd tooling/python && uv run ../../ma-topic-intake/scripts/topic_competitor_scan.py --candidates <file>.yaml`),
  then the [feasibility checklist](ma-topic-intake/references/feasibility-checklist.md), before any protocol or
  extraction work. A failed, truncated or unverified search is `UNKNOWN`, never "no competitors".
  Then `uv run tooling/python/init_project.py --name <name>` and follow `/ma-end-to-end`.
- **"Continue" / "status"** → `/ma-end-to-end` (resume: `project_status.py`, `session_log.py resume`, latest
  `NEXT_STEPS_*.md`).
- **"Complete manuscript"** → `/ma-manuscript-quarto`: fill `manuscript_outline.md` and get the user's approval
  before writing sections; then the quality pass in `/ma-submission-prep`.
- **Analysis type**: ≥3 treatments in `TOPIC.txt` → `analysis_type.preliminary: nma_candidate`, otherwise
  `pairwise`; record it in `01_protocol/analysis-type-decision.md`. An NMA candidate is confirmed only after
  screening (transitivity check, Stage 03b).

## Ask the user (only if `TOPIC.txt` doesn't say)

PICO; databases beyond PubMed + Scopus (these two are the minimum); date and language limits; study designs;
RoB tool (RoB 2 vs ROBINS-I); effect measure; subgroup variables.

## Rules

- **Python**: always `uv run`, never `python3`. Deps: `uv add` in `tooling/python/`; R: `install.packages()` then
  `renv::snapshot()`. Setup: `bash setup.sh`, `make r-deps`, check with `bash verify_environment.sh`.
- **API keys**: `.env` holds 1Password `op://` refs; run credentialed scripts as `op run --env-file=.env -- uv run …`.
  In a cloud session use the platform's secure form (Claude Code: `request_credential`, then
  `import_keys_csv.py proxy <KEY>`). Never ask for a key in chat.
- **Rounds**: keep all `round-XX` data; never overwrite.
- **Delete** with `rip`, not `rm`.
- **AI disclosure**: scripted LLM steps log to `00_overview/ai_use_log.jsonl`; run
  `uv run tooling/python/ai_disclosure.py --project <name>` before submission.
- **End result** (analysis complete, manuscript rendered or Stage 10 package ready): close the report with
  "💬 **Share it**: post your project to
  [Show and tell](https://github.com/htlin222/meta-pipe/discussions/categories/show-and-tell?discussions_q=is%3Aopen+category%3A%22Show+and+tell%22)
  — run `/post-to-discussion`, which uses your own `gh` login to propose the post." Only hint; create nothing unasked.

## Pass criteria

A stage is done when its gate passes, not when the work looks done. Full table in
[ma-end-to-end/SKILL.md](ma-end-to-end/SKILL.md).

- Dual-review kappa ≥ 0.60; PRISMA 27/27 (32/32 for NMA).
- `stage_assertions.py --all`, `methods_gate.py --all`, `length_lint.py`, `pdf_layout_audit.py`: no FAIL.
- Figures ≥ 300 DPI, passing `figure_qc.py` and an independent reviewer
  ([protocol](ma-publication-quality/references/figure-review-protocol.md)); loop fix → re-render → re-check.
- Stage 10 submission gate passes for the reviewed snapshot.
- Repository CI: `uv run --project tooling/python tooling/python/validate_skills.py --check-links`.
