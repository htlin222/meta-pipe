#!/usr/bin/env bash
# Claude Code adapter for the agent-neutral API-key upload guard.
# Registered as a PreToolUse hook in .claude/settings.json. The logic lives in
# tooling/hooks/guard-key-sheet.sh, which any agent's pre-tool hook can call.
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec bash "$REPO/tooling/hooks/guard-key-sheet.sh" "$@"
