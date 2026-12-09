#!/usr/bin/env python3
"""Pre-tool guard: block any agent tool call that would read the user's API-key upload.

The upload is always named metapipe_api_keys.csv / .zip (browser copies such as
"metapipe_api_keys (1).zip" included). Agent-neutral: reads one tool call as JSON on stdin (Claude Code
PreToolUse, Gemini CLI BeforeTool and similar hooks send the tool name and input that way) and exits 2
to block, with the reason on stderr. Called by tooling/hooks/guard-key-sheet.sh.

Allowed: the importer run on its own (`uv run tooling/python/import_keys_csv.py import [path]`), and the
committed empty template tooling/setup/metapipe_api_keys.csv, which holds no secrets.
Standard library only, so it runs under any Python 3.8+.
"""

from __future__ import annotations

import json
import re
import shlex
import sys

NAME_RE = re.compile(r"metapipe_api_keys(?:\s*\(\d+\))?[^\"'\s/\\]*\.(?:csv|zip)", re.I)
TEMPLATE = "tooling/setup/metapipe_api_keys.csv"
CHAIN_RE = re.compile(r"[;&|`<>]|\$\(|\n")
MESSAGE = (
    "BLOCKED: metapipe_api_keys.csv / .zip holds the user's API keys. Never open, read, grep, unzip,\n"
    "copy or print it. Run only, as its own command:\n"
    "  uv run tooling/python/import_keys_csv.py import [path]\n"
    "It prints key names and statuses, never values. See .claude/skills/api-keys/SKILL.md."
)


def _strings(obj: object) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for v in obj.values() for s in _strings(v)]
    if isinstance(obj, list):
        return [s for v in obj for s in _strings(v)]
    return []


def _names_upload(text: str) -> bool:
    return bool(NAME_RE.search(text.replace(TEMPLATE, "")))


def _is_lone_import(command: str) -> bool:
    """True for the importer run as a single command with no chaining or redirection."""
    if CHAIN_RE.search(command):
        return False
    try:
        argv = shlex.split(command)
    except ValueError:
        return False
    while argv and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", argv[0]):  # leading VAR=value
        argv.pop(0)
    if argv[:2] == ["uv", "run"]:
        argv = [a for a in argv[2:] if a not in ("-q", "--quiet")]
    if not argv or not argv[0].endswith("import_keys_csv.py"):
        return False
    return len(argv) >= 2 and argv[1] in ("import", "find", "status", "where", "prompt")


def decide(payload: dict) -> bool:
    """Return True to allow."""
    tool_input = payload.get("tool_input", payload.get("input", payload))
    if isinstance(tool_input, dict) and isinstance(tool_input.get("command"), str):
        command = tool_input["command"]
        if not _names_upload(command):
            return True
        return _is_lone_import(command)
    # Read / Grep / NotebookRead / any other tool: block if any argument names the upload
    fields = {k: v for k, v in tool_input.items()} if isinstance(tool_input, dict) else tool_input
    return not any(_names_upload(s) for s in _strings(fields))


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        payload = {"input": raw}
    if not isinstance(payload, dict):
        payload = {"input": payload}
    if decide(payload):
        return 0
    print(MESSAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
