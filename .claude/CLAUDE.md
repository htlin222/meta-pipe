# Project Configuration for Claude Code

Project-level guidance for Claude Code. The pipeline instructions live in the root
[`CLAUDE.md`](../CLAUDE.md) / [`AGENTS.md`](../AGENTS.md); this file only covers the `.claude/` folder.

## Skills location

Add project skills to the local `.claude/skills/` directory so they are version-controlled with the code:

```bash
.claude/skills/my-skill/SKILL.md        # correct: project-local
~/.claude/skills/my-skill/SKILL.md      # avoid: global, not shared with the repo
```

`.claude/skills/ma-*` are synced copies of the `ma-*/` modules (`tooling/sync-skills.sh`) and are not tracked.

## Local settings

- `settings.json` (tracked): shared hooks, such as the pipeline progress snapshot in `hooks/pipeline-progress.sh`.
- `settings.local.json` (git-ignored): your own permissions and environment. To use agent teams, start from the
  example: `cp .claude/settings.local.json.example .claude/settings.local.json`.

Add project-specific instructions, patterns or guidelines below.

---
