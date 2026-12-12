# Running meta-pipe with any coding agent

meta-pipe is a set of plain files: Markdown instructions (`AGENTS.md`, `ma-*/SKILL.md`), Python and R
scripts, and shell gates. Any coding agent that can read files and run commands can drive it. So can a
person at a terminal. This page lists what each agent picks up automatically, and how the few
agent-specific features work elsewhere.

## 1. Instructions

| Agent | Reads automatically | Nothing to do? |
|---|---|---|
| Codex CLI, Cursor, GitHub Copilot (coding agent), OpenCode, Aider (`--read AGENTS.md`), Jules, Zed... | `AGENTS.md` | yes |
| Claude Code | `CLAUDE.md` → symlink to `AGENTS.md` | yes |
| Gemini CLI | `GEMINI.md` → symlink to `AGENTS.md` | yes |
| Anything else | point it at `AGENTS.md` | one line in its config |

Edit **`AGENTS.md` only**. The symlinks keep the other names in step. On Windows without symlink
support, git checks a symlink out as a one-line text file holding the path. In that case tell the agent to
read `AGENTS.md`.

## 2. Skills (`/ma-*`)

Every stage is a module with a `SKILL.md` (frontmatter `name` and `description` only, which is the common
format). In the docs, `/ma-xyz` means **read `ma-xyz/SKILL.md` and follow it**.

- **Agents with a skill or slash-command system** load the skills from a folder. `make skills` copies the
  modules into `.claude/skills/`. `.agents/skills` is a symlink to it, so Claude Code and agents that follow
  the `.agents/skills` convention, such as Codex, see the same set. If your agent reads skills from
  somewhere else, run `make skills TARGET=<that folder>`.
- **Agents without skills** read `ma-*/SKILL.md` when `AGENTS.md` tells them to. Nothing to install.

## 3. Scripted LLM steps: choose the backend

Four scripts send prompts to an LLM:

- `ai_screen.py` (title/abstract and full-text screening)
- `assess_rob2.py` (RoB 2)
- `extract_arms_llm.py` (arm-level extraction)
- `llm_extract_cli.py` (extraction)

All four call `tooling/python/llm_backend.py`, so they run on whatever you have:

| `MA_LLM_BACKEND` | Uses | Needs |
|---|---|---|
| `claude` | `claude -p --output-format json` (`--bare` when `ANTHROPIC_API_KEY` is set) | Claude Code CLI |
| `codex` | `codex exec --output-last-message … -` | Codex CLI |
| `gemini` | `gemini -p … --output-format json` (prompt on stdin) | Gemini CLI |
| `openai` | `POST {LLM_API_BASE}/v1/chat/completions` | `LLM_API_BASE` (default OpenAI), `LLM_API_KEY` or `OPENAI_API_KEY`, `MA_LLM_MODEL` |
| `cmd` | any command: prompt on stdin, answer on stdout | `MA_LLM_CMD`, e.g. `ollama run llama3.1` |
| `auto` (default) | the first available: `cmd` if `MA_LLM_CMD` is set, then `openai` if `LLM_API_BASE` is set, then `claude`, `codex` and `gemini` if on PATH, then `openai` if `OPENAI_API_KEY` is set | |

- `MA_LLM_MODEL` sets the model. The defaults are `haiku` for `claude` and the CLI's own default for
  `codex` and `gemini`.
- `MA_LLM_CONCURRENCY` (default 6) sets how many LLM calls the scripted steps run in parallel; each
  script also takes `--workers N`, and `1` restores serial calls. Results are always applied in
  input order, so the output files do not depend on it.
- `MA_LLM_RETRIES` (default 2) sets how many times a transient failure (timeout, HTTP 429/5xx, "overloaded",
  dropped connection) is retried with exponential backoff. Other errors fail at once.
- `llm_extract_cli.py --cli <backend>` overrides the backend for one run.
- `make llm-check` shows the backend the scripts will use and sends it one test prompt.

The `openai` backend also reaches local models, which keeps screening data on your machine. For example,
Ollama:

```bash
LLM_API_BASE=http://localhost:11434 MA_LLM_MODEL=llama3.1 MA_LLM_BACKEND=openai \
  uv run tooling/python/ai_screen.py --project my-project --reviewer 1
```

The same goes for vLLM, LM Studio, LiteLLM, OpenRouter and Azure gateways. Keys stay out of files: start
the command with `op run --env-file=.env -- …`.

**Screening quality.** The dual-review design, kappa gate (≥ 0.60) and adjudication do not change with the
backend. Report the backend and model you used in the methods section, and if you change models, repeat
the pilot round.

## 4. Subagents and parallel work

Skills sometimes say "spawn a subagent", for example for independent dual screening or dual extraction,
or for the fresh figure reviewer in each round. Do it like this:

| Your agent has | Do this |
|---|---|
| Subagents or parallel tasks (Claude Code, Codex, OpenCode, Cursor background agents, …) | Use them, one per reviewer or shard, each with only its own prompt |
| No subagents | Run each reviewer prompt in a **fresh session**, or use the scripted path (`ai_screen.py --reviewer 1/2`) |

The requirement is **independence**: reviewer B must not see reviewer A's decisions. Separate sessions or
processes give you that. How they are started does not matter.

**Agent teams** (`ma-agent-teams`) work in two ways:

- **Automated:** Claude Code's experimental team feature (`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`,
  `.claude/settings.local.json.example`).
- **By hand, with any agent:** `uv run tooling/python/team_spawn_helper.py --project <p> --role <role>` prints
  a role's prompt. Start one agent session per role. File ownership is a directory rule (`ma-agent-teams/SKILL.md`),
  so it holds whatever the agent.

## 5. Web search and fetch

Data extraction (`ma-data-extraction`), full-text retrieval and topic brainstorming use the agent's web
tools when it has them. Without web tools, use the scripted paths each skill lists:

- `web_search_study_data.py` (PubMed and ClinicalTrials.gov APIs)
- the Unpaywall / PMC retrieval scripts in `ma-fulltext-management`
- `llm_extract_cli.py` on downloaded PDFs

## 6. Hooks and gates

The gates are plain scripts. Hooks only call them:

| Gate | Command | Claude Code adapter |
|---|---|---|
| Progress snapshot → `projects/<p>/.progress/` | `make progress [PROJECT=p]` = `bash tooling/hooks/pipeline-progress.sh` | `Stop` hook in `.claude/settings.json` → `.claude/hooks/pipeline-progress.sh` |
| Methods gate + stage assertions | `bash tooling/hooks/methods-gate.sh [--project p]`; `make check-stage` runs both per stage | `Stop` hook → `.claude/hooks/methods-gate.sh` (blocks once when work moved past a failing stage) |
| Stage artifacts present | `make check-stage STAGE=03 [PROJECT=p]` = `bash tooling/hooks/check-stage.sh` | `TaskCompleted` hook → `ma-agent-teams/hooks/task-completed.sh` |
| Manuscript length | `make lint-length PROJECT=p` | called by `build_manuscript.sh` |
| Figure QC | `figure_qc.py` + reviewer loop | (none; protocol in `ma-publication-quality/references/figure-review-protocol.md`) |
| API-key upload never read (`metapipe_api_keys.csv/.zip`) | `bash tooling/hooks/guard-key-sheet.sh` (tool call JSON on stdin, exit 2 = block) | `PreToolUse` hook (Read, Bash, Grep, NotebookRead) → `.claude/hooks/guard-key-sheet.sh` |

The key-upload guard is a **pre-tool** hook: wire it before tool calls in agents that have one (e.g. a
Gemini CLI `BeforeTool` hook). Agents without hooks rely on the top rule in `AGENTS.md`. See the
[api-keys skill](../.claude/skills/api-keys/SKILL.md).

To wire a gate into another agent, point its end-of-turn or post-task hook at the command. Pass
`--stdin` if the hook sends a JSON payload on stdin. Otherwise run it yourself, or ask the agent to run it,
at the end of each stage. `check-stage.sh` exits 2 when an artifact is missing; treat any non-zero exit as
"not done".

## 7. Without an agent

Every stage can be run by hand: each `SKILL.md` lists the exact `uv run …` and `Rscript …` commands.
Two commands cover the session-level loop:

- `make status PROJECT=p` shows where the project stands.
- `make check-stage STAGE=nn` gates each stage.

## Claude Code–only extras (optional)

- `.demo/`: a tmux/herdr live demo in which one Claude Code session drives another.
- `web/server.py` live mode: streams `claude -p --output-format stream-json`. The static demo works without
  it.
- `tooling/build-skill.sh` and the release workflow: package the pipeline as a Claude `.skill` archive. The
  same folder also works as a plain skill directory for other agents.
- `.claude/settings.json` and `.claude/settings.local.json.example`: hooks and agent-team settings.

None of these extras is needed to run the pipeline.
