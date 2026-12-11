#!/usr/bin/env bash
# Claude Code adapter for the agent-neutral methods gate (Stop hook).
# The logic lives in tooling/hooks/methods-gate.sh, which any agent or a human can run.
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec bash "$REPO/tooling/hooks/methods-gate.sh" --stdin --format claude-json "$@"
