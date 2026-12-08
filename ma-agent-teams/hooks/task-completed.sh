#!/bin/bash
# Claude Code agent-teams adapter (TaskCompleted hook).
# Exit 2 = reject completion and send feedback; exit 0 = accept.
#
# Detects which stage a task is about from its description and delegates to the
# agent-neutral stage gate, tooling/hooks/check-stage.sh.

set -uo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TASK_DESC="${CLAUDE_TASK_DESCRIPTION:-${MA_TASK_DESCRIPTION:-}}"

args=()
if [[ "$TASK_DESC" =~ projects/([a-zA-Z0-9_-]+)/ ]]; then
    args+=(--project "${BASH_REMATCH[1]}")
fi
TASK_LOWER=$(printf '%s' "$TASK_DESC" | tr '[:upper:]' '[:lower:]')
for keyword in protocol search screening fulltext extraction analysis manuscript grade review qa; do
    [[ "$TASK_LOWER" == *"$keyword"* ]] && args+=("$keyword")
done
exec bash "$REPO_ROOT/tooling/hooks/check-stage.sh" ${args[@]+"${args[@]}"}  # bash 3.2-safe
