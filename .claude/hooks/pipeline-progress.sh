#!/usr/bin/env bash
# Claude Code adapter for the agent-neutral progress snapshot.
# Registered as a Stop hook in .claude/settings.json. The logic lives in
# tooling/hooks/pipeline-progress.sh, which any agent or a human can run.
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec bash "$REPO/tooling/hooks/pipeline-progress.sh" --stdin --format claude-json "$@"
