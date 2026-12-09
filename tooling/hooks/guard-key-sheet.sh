#!/usr/bin/env bash
# Block any agent tool call that would read the user's API-key upload (metapipe_api_keys.csv / .zip).
# Agent-neutral pre-tool hook: tool call as JSON on stdin, exit 2 = blocked (reason on stderr).
# Logic: tooling/hooks/guard_key_sheet.py (standard library only). Test by hand:
#   echo '{"tool_name":"Read","tool_input":{"file_path":"/tmp/metapipe_api_keys.csv"}}' | bash tooling/hooks/guard-key-sheet.sh
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if command -v uv >/dev/null 2>&1; then
  exec uv run --no-project --quiet python "$HERE/guard_key_sheet.py"
fi
exec python3 "$HERE/guard_key_sheet.py"   # fallback when uv is not installed
