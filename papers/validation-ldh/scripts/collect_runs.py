# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Collect the frozen runs into per_review.csv and one list of included studies per run.

Reads runs/<review_id>/<arm>/: run.json (time, cost, restarts) and the three study outputs
(included_studies.csv, pooled.csv, grade.txt), which the pipeline arms write under
meta-pipe/projects/<review_id>/study_outputs/ and the bare agent writes in its run folder.
Gate columns are merged from gate_metrics.csv when it exists (agent_events.py).

Writes
  <data>/per_review.csv                       scored by score.py
  <data>/included/<review_id>__<arm>.csv      for blinded matching (protocol 4.4); the
                                              assessor receives copies with arm labels hidden
  uv run papers/validation-ldh/scripts/collect_runs.py --runs runs --data papers/validation-ldh/data
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

COLS = ["review_id", "arm", "estimate", "lo", "hi", "k", "measure", "n_included_total", "grade",
        "runtime_min", "cost_usd", "human_interventions", "gate_failures", "divergence"]
GRADES = ("very low", "low", "moderate", "high")


def outputs_dir(run: Path, review: str, arm: str) -> Path:
    return run if arm == "bare" else run / "meta-pipe" / "projects" / review / "study_outputs"


def read_pooled(path: Path) -> dict:
    if not path.exists():
        return {}
    rows = list(csv.DictReader(open(path)))
    if not rows:
        return {}
    r = {k.strip().lower(): (v or "").strip() for k, v in rows[0].items()}
    pick = lambda *names: next((r[n] for n in names if r.get(n)), "")  # noqa: E731
    return {"estimate": pick("estimate", "est", "pooled"), "lo": pick("lower", "lo", "ci_lower", "lcl"),
            "hi": pick("upper", "hi", "ci_upper", "ucl"), "k": pick("k", "n_studies"), "measure": pick("measure", "sm")}


def read_grade(path: Path) -> str:
    if not path.exists():
        return ""
    text = path.read_text().lower()
    # longest label first so "very low" is not read as "low"
    return next((g for g in sorted(GRADES, key=len, reverse=True) if g in text), "")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--data", type=Path, required=True)
    a = ap.parse_args()
    gates: dict[tuple, str] = {}
    gm = a.data / "gate_metrics.csv"
    if gm.exists():
        gates = {(r["review_id"], r["arm"]): r["gate_failures"] for r in csv.DictReader(open(gm))}
    inc_dir = a.data / "included"
    inc_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for rj in sorted(a.runs.glob("*/*/run.json")):
        run, arm, review = rj.parent, rj.parent.name, rj.parent.parent.name
        meta = json.loads(rj.read_text())
        out = outputs_dir(run, review, arm)
        pooled = read_pooled(out / "pooled.csv")
        inc = out / "included_studies.csv"
        n_inc = ""
        if inc.exists():
            inc_rows = list(csv.DictReader(open(inc)))
            n_inc = str(len(inc_rows))
            (inc_dir / f"{review}__{arm}.csv").write_text(inc.read_text())
        rows.append({
            "review_id": review, "arm": arm, **{k: pooled.get(k, "") for k in ("estimate", "lo", "hi", "k", "measure")},
            "n_included_total": n_inc, "grade": read_grade(out / "grade.txt"),
            "runtime_min": meta.get("runtime_min", ""), "cost_usd": meta.get("cost_usd", ""),
            "human_interventions": meta.get("restarts", 0), "gate_failures": gates.get((review, arm), ""),
            "divergence": "",
        })
    with open(a.data / "per_review.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    missing = sum(1 for r in rows if not r["estimate"])
    print(f"{len(rows)} runs collected ({missing} without a pooled estimate) -> {a.data / 'per_review.csv'}")


if __name__ == "__main__":
    main()
