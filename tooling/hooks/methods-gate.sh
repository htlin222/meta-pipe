#!/usr/bin/env bash
# Methods gate as an end-of-turn hook. Agent-neutral: run by hand, from any agent's
# end-of-turn hook, or in CI.
#
# Usage:
#   bash tooling/hooks/methods-gate.sh [--project NAME] [--stdin] [--format text|claude-json]
#
# Runs ma-end-to-end/scripts/methods_gate.py (and stage_assertions.py) --all --advance-only on the active project
# (.demo/ACTIVE_PROJECT, else the most recently modified project). It blocks only when
# work has moved past a stage whose content checks fail: a project may sit at a failing
# stage while it is being worked on, but a later stage must not start on top of it.
#
#   text        prints the problems; exit 1 when blocking
#   claude-json Claude Code Stop hook: exit 2 with the problems on stderr (Claude keeps
#               working on them); never blocks twice in a row (stop_hook_active), so a
#               problem the agent cannot fix is reported instead of looping
#
# Also runs stage_assertions.py (data integrity) for projects with gate_version >= 2 in
# .ma_meta.json. Projects without an `analysis_plan` in 01_protocol/pico.yaml predate the
# contract and skip the methods gate. Set MA_METHODS_GATE=off to silence the hook.
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
project=""; read_stdin=0; format="text"
while [ $# -gt 0 ]; do
  case "$1" in
    --project) project="${2:-}"; shift 2 ;;
    --stdin) read_stdin=1; shift ;;
    --format) format="${2:-text}"; shift 2 ;;
    -h|--help) sed -n '2,20p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 64 ;;
  esac
done
[ "${MA_METHODS_GATE:-on}" = off ] && exit 0
payload=""; [ "$read_stdin" = 1 ] && payload="$(cat 2>/dev/null || true)"
active="$(printf '%s' "$payload" | jq -r '.stop_hook_active // false' 2>/dev/null || echo false)"
if [ -z "$project" ] && [ -f "$REPO/.demo/ACTIVE_PROJECT" ]; then
  project="$(tr -d '[:space:]' < "$REPO/.demo/ACTIVE_PROJECT")"
fi
if [ -z "$project" ]; then
  project="$(ls -td "$REPO"/projects/*/ 2>/dev/null | grep -v '/legacy/$' | head -1 | xargs -I{} basename {})"
fi
[ -n "$project" ] && [ -d "$REPO/projects/$project" ] || exit 0
P="$REPO/projects/$project"
# Methods gate once the protocol has its contract; stage assertions for gate_version >= 2.
msg=""; rc=0   # rc=1 only when a gate blocks; a gate that cannot read its input reports, never blocks
if grep -q '^analysis_plan:' "$P/01_protocol/pico.yaml" 2>/dev/null; then
  out="$(cd "$REPO" && uv run --project tooling/python --locked --quiet \
          ma-end-to-end/scripts/methods_gate.py --root "$P" --all --advance-only --quiet 2>&1)"
  r=$?; [ -n "$out" ] && msg="$out"; [ "$r" -eq 1 ] && rc=1
fi
version="$(jq -r '.gate_version // 0' "$P/.ma_meta.json" 2>/dev/null || echo 0)"
if [ "${version:-0}" -ge 2 ] 2>/dev/null; then
  out="$(cd "$REPO" && uv run --project tooling/python --locked --quiet \
          ma-end-to-end/scripts/stage_assertions.py --root "$P" --all --advance-only --quiet 2>&1)"
  r=$?; [ -n "$out" ] && msg="${msg:+$msg
}$out"; [ "$r" -eq 1 ] && rc=1
fi
if [ "$rc" -eq 1 ]; then
  if [ "$format" = claude-json ]; then
    [ "$active" = true ] && { printf '%s\n' "$msg" >&2; exit 0; }   # already blocked once: report, don't loop
    printf '%s\n' "$msg" >&2
    exit 2
  fi
  printf '%s\n' "$msg"
  exit 1
fi
[ -n "$msg" ] && [ "$format" = text ] && printf '%s\n' "$msg"
exit 0
