"""Shared metadata helpers for ``projects/<name>/.ma_meta.json``.

A project's quality mode (``strict`` vs ``draft``) is stored in
``.ma_meta.json`` at the project root. This module is the single place
that reads it — other scripts should import :func:`get_quality_mode`
instead of re-parsing the JSON so a schema change stays in one file.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_MODE = "strict"
DRAFT_MODE = "draft"
VALID_MODES = (DEFAULT_MODE, DRAFT_MODE)
# Projects at gate_version >= 2 have their stage assertions enforced (check-stage, Stop hook).
# Older projects predate the file layout those assertions read and get warnings instead.
# >= 3: the protocol must also plan meta-regression (methods_gate.py).
GATE_VERSION = 3


def load_project_meta(project_path: Path) -> dict:
    """Return the parsed .ma_meta.json dict, or an empty dict if missing."""
    meta_path = project_path / ".ma_meta.json"
    if not meta_path.exists():
        return {}
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def get_quality_mode(project_path: Path) -> str:
    """Return the quality mode for a project. Defaults to ``strict``.

    Unknown values fall back to ``strict`` — that is the safer default,
    because strict mode fails closed on quality gates.
    """
    meta = load_project_meta(project_path)
    mode = meta.get("quality_mode", DEFAULT_MODE)
    if mode not in VALID_MODES:
        return DEFAULT_MODE
    return mode


def is_draft(project_path: Path) -> bool:
    return get_quality_mode(project_path) == DRAFT_MODE

def write_project_meta(project_path: Path, name: str, mode: str) -> None:
    """Initialize project metadata, retaining the creation date and extra keys."""
    path = project_path / ".ma_meta.json"
    meta = load_project_meta(project_path)
    if not meta:  # a new project: enforce the stage assertions (stage_assertions.py) from the start
        meta["gate_version"] = GATE_VERSION
    meta.setdefault("created_at", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    meta.setdefault("schema_version", 1)
    meta.update(project_name=name, quality_mode=mode)
    path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
