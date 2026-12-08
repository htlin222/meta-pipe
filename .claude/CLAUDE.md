# Project Configuration for Claude Code

Project-level guidance for Claude Code. The pipeline instructions live in the root
[`AGENTS.md`](../AGENTS.md) (`CLAUDE.md` is a symlink to it); this file only covers the `.claude/` folder.

Everything here is an **optional adapter**: the pipeline itself is agent-neutral (see
[`docs/AGENT_PORTABILITY.md`](../docs/AGENT_PORTABILITY.md)). Put gate logic in `tooling/hooks/`, not here.

## Skills location

Add project skills to the local `.claude/skills/` directory so they are version-controlled with the code:

```bash
.claude/skills/my-skill/SKILL.md        # correct: project-local
~/.claude/skills/my-skill/SKILL.md      # avoid: global, not shared with the repo
```

`.claude/skills/ma-*` are synced copies of the `ma-*/` modules (`tooling/sync-skills.sh`) and are not tracked.

## Local settings

- `settings.json` (tracked): shared hooks. The `Stop` hook calls `hooks/pipeline-progress.sh`, a thin adapter over
  the agent-neutral `tooling/hooks/pipeline-progress.sh` (`make progress`).
- `settings.local.json` (git-ignored): your own permissions and environment. To use agent teams, start from the
  example: `cp .claude/settings.local.json.example .claude/settings.local.json`.

Add project-specific instructions, patterns or guidelines below.

---
