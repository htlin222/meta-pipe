#!/usr/bin/env bash
# Sync the */SKILL.md module directories into an agent skills folder.
#
# Default target is .claude/skills/; .agents/skills is a tracked symlink to it, so
# agents that read either folder (Claude Code, Codex, and others that follow the
# .agents/skills convention) see the same skills. For an agent that reads skills
# from somewhere else, pass --target (repeatable). Agents without a skill system
# need nothing: they read ma-*/SKILL.md directly (see AGENTS.md).
#
# Usage:
#   ./tooling/sync-skills.sh                         # -> .claude/skills (= .agents/skills)
#   ./tooling/sync-skills.sh --target .gemini/skills # another folder (repeatable)
#   ./tooling/sync-skills.sh --dry                   # preview only, no writes

set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

targets=()
dry=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry) dry=1; shift ;;
    --target) targets+=("${2:?--target needs a directory}"); shift 2 ;;
    -h|--help) sed -n '2,14p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 64 ;;
  esac
done
[[ ${#targets[@]} -eq 0 ]] && targets=(".claude/skills")

rsync_flags=(-a --delete --exclude='__pycache__')
[[ $dry -eq 1 ]] && rsync_flags+=(--dry-run)

for SKILLS_DIR in "${targets[@]}"; do
  mkdir -p "$SKILLS_DIR"
  synced=0
  for dir in */; do
    [[ -f "${dir}SKILL.md" ]] || continue
    # a tracked symlink (e.g. .claude/skills/ma-agent-teams) already points at the module
    [[ -L "${SKILLS_DIR}/${dir%/}" ]] && { synced=$((synced + 1)); continue; }
    rsync "${rsync_flags[@]}" "$dir" "${SKILLS_DIR}/${dir}"
    synced=$((synced + 1))
  done
  echo "Synced ${synced} skill modules to ${SKILLS_DIR}/"
done
[[ $dry -eq 1 ]] && echo "(dry run — no files were written)" || true
