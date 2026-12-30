#!/usr/bin/env python3
"""What the scripted LLM steps must be told about a project: its outcome and its treatment nodes.

`assess_rob2.py` and `extract_arms_llm.py` once carried one project's outcome
(pCR) and treatment nodes (ten HER2 regimen classes) in their prompts, so any
other project was assessed for an outcome it did not study and its arms were
forced into nodes it did not have. Both now ask here. The answer comes from the
command line or from `01_protocol/pico.yaml`; when neither gives it the run
stops. There is no default outcome and no default node list.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml


def load_pico(proj: Path) -> dict:
    path = proj / "01_protocol" / "pico.yaml"
    if not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise SystemExit(f"ERROR: {path} is not valid YAML: {e}")
    return data if isinstance(data, dict) else {}


def _names(value) -> list[str]:
    """Outcome names from a string, a list of strings or a list of {name: ...}."""
    items = value if isinstance(value, list) else [value]
    out = []
    for it in items:
        name = it.get("name") if isinstance(it, dict) else it
        if isinstance(name, str) and name.strip():
            out.append(name.strip())
    return out


def outcome_for(proj: Path, cli: str | None) -> str:
    """The outcome this run is about: `--outcome`, else the protocol's one primary outcome."""
    if cli and cli.strip():
        return cli.strip()
    outcomes = load_pico(proj).get("outcomes")
    primary = _names(outcomes.get("primary") if isinstance(outcomes, dict) else None)
    if len(primary) == 1:
        return primary[0]
    why = ("names no primary outcome" if not primary
           else f"names {len(primary)} primary outcomes ({'; '.join(primary)})")
    raise SystemExit(
        f"ERROR: no outcome to assess. {proj / '01_protocol' / 'pico.yaml'} {why}. "
        "Pass --outcome \"<outcome name>\" or fill outcomes.primary in the protocol. "
        "There is no default outcome."
    )


def _node(code: str, definition: str) -> tuple[str, str]:
    return code.strip(), re.sub(r"\s+", " ", definition).strip()


def parse_nodes(value) -> list[tuple[str, str]]:
    """(code, definition) pairs from a mapping, a list of "CODE definition" strings or a list of {code, definition}."""
    nodes: list[tuple[str, str]] = []
    if isinstance(value, dict):
        nodes = [_node(str(k), str(v if v is not None else "")) for k, v in value.items()]
    elif isinstance(value, list):
        for it in value:
            if isinstance(it, dict) and it.get("code"):
                nodes.append(_node(str(it["code"]), str(it.get("definition") or it.get("label") or "")))
            elif isinstance(it, str) and it.strip():
                code, _, definition = it.strip().partition(" ")
                nodes.append(_node(code.rstrip(":,"), definition))
    nodes = [n for n in nodes if n[0]]
    codes = [c.lower() for c, _ in nodes]
    dup = sorted({c for c in codes if codes.count(c) > 1})
    if dup:
        raise SystemExit(f"ERROR: treatment node code(s) given twice: {', '.join(dup)}")
    return nodes


def nodes_for(proj: Path, nodes_file: str | None, no_nodes: bool) -> list[tuple[str, str]]:
    """The project's treatment nodes: `--nodes-file`, else `analysis_plan.nodes`; [] only with `--no-nodes`."""
    if no_nodes:
        return []
    if nodes_file:
        path = Path(nodes_file)
        if not path.is_file():
            raise SystemExit(f"ERROR: --nodes-file {path} not found")
        lines = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()]
        nodes = parse_nodes([re.sub(r"[\t,|]+", " ", ln, count=1) for ln in lines if ln and not ln.startswith("#")])
        source = str(path)
    else:
        plan = load_pico(proj).get("analysis_plan")
        nodes = parse_nodes(plan.get("nodes") if isinstance(plan, dict) else None)
        source = f"analysis_plan.nodes in {proj / '01_protocol' / 'pico.yaml'}"
    if not nodes:
        raise SystemExit(
            f"ERROR: no treatment nodes: {source} lists none. Give the project's nodes as "
            "analysis_plan.nodes in the protocol (a list of \"CODE definition\") or with --nodes-file "
            "(one \"CODE definition\" per line), or pass --no-nodes to leave the node column empty "
            "(pairwise review). There is no default node list."
        )
    return nodes
