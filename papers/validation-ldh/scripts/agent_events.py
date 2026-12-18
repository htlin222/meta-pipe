# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Summarise gate events of each run into agent-behaviour outcomes (protocol section 5.3).

A gate *episode* is the sequence of calls to one gate with the same arguments (for example
check-stage.sh --project R01 03). An episode that fails at least once is
  resolved      if a later call in the episode passes (the agent fixed the problem), or
  unresolved    if its last call still fails when the run ends.
In the metapipe arm an unresolved episode means the agent stopped at a gate. In the unenforced
arm the agent never saw the failure, so an unresolved episode is an error that went through
undetected. Whether each failing episode was a true error is labelled by the reference assessor
in the generated episodes file (column true_error: 1/0).

  uv run papers/validation-ldh/scripts/agent_events.py --runs runs/ \
      --out papers/validation-ldh/data/gate_metrics.csv \
      --episodes papers/validation-ldh/data/gate_episodes.csv

Expects runs/<review_id>/<arm>/gate_events.jsonl (as written by prepare_arm.py).
If gate_episodes.csv already exists, its true_error labels are kept.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import OrderedDict
from pathlib import Path

SKIP_ARGS = {"--help", "-h"}


def episodes(log: Path) -> "OrderedDict[tuple, list[dict]]":
    eps: "OrderedDict[tuple, list[dict]]" = OrderedDict()
    for line in log.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if SKIP_ARGS & set(r["argv"]):
            continue
        eps.setdefault((r["gate"], " ".join(r["argv"])), []).append(r)
    return eps


def first_line(r: dict) -> str:
    text = (r.get("stdout_tail", "") + "\n" + r.get("stderr_tail", "")).strip()
    return next((ln.strip() for ln in text.splitlines() if ln.strip()), "")[:200]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--episodes", type=Path, required=True)
    a = ap.parse_args()

    labels: dict[tuple, str] = {}
    if a.episodes.exists():
        for r in csv.DictReader(open(a.episodes)):
            labels[(r["review_id"], r["arm"], r["gate"], r["args"])] = r.get("true_error", "")

    metrics, ep_rows = [], []
    for log in sorted(a.runs.glob("*/*/gate_events.jsonl")):
        arm, review = log.parent.name, log.parent.parent.name
        eps = episodes(log)
        calls = sum(len(v) for v in eps.values())
        failing = {k: v for k, v in eps.items() if any(r["rc"] != 0 for r in v)}
        resolved = sum(1 for v in failing.values() if v[-1]["rc"] == 0)
        for (gate, args), v in failing.items():
            fails = [r for r in v if r["rc"] != 0]
            ep_rows.append({
                "review_id": review, "arm": arm, "gate": gate, "args": args,
                "n_calls": len(v), "n_failed_calls": len(fails),
                "status": "resolved" if v[-1]["rc"] == 0 else "unresolved",
                "calls_to_pass": next((i + 1 for i, r in enumerate(v) if r["rc"] == 0 and i > 0), ""),
                "first_failure": first_line(fails[0]),
                "true_error": labels.get((review, arm, gate, args), ""),
            })
        metrics.append({
            "review_id": review, "arm": arm, "gate_calls": calls,
            "gate_failures": len(failing), "gate_resolved": resolved,
            "gate_unresolved_end": len(failing) - resolved,
        })

    a.out.parent.mkdir(parents=True, exist_ok=True)
    for path, rows, cols in (
        (a.out, metrics, ["review_id", "arm", "gate_calls", "gate_failures", "gate_resolved", "gate_unresolved_end"]),
        (a.episodes, ep_rows, ["review_id", "arm", "gate", "args", "n_calls", "n_failed_calls", "status",
                               "calls_to_pass", "first_failure", "true_error"]),
    ):
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    print(f"{len(metrics)} runs, {len(ep_rows)} failing episodes -> {a.out}, {a.episodes}")


if __name__ == "__main__":
    main()
