# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Run the three arms for one review, headless, in randomised order (protocol 4.2).

For each arm: build a fresh run directory with prepare_arm.py, start the agent with the
fixed prompt for that arm (appendix A/B), wait, and record wall time, exit status, turns,
tokens and cost (from the agent's JSON envelope when it gives one) in run.json. The agent's
full output goes to agent_output.json, and its stderr to agent_stderr.log.

The agent command is a template, so any agent CLI can be used; the default is Claude Code
in print mode with web tools disabled:

  uv run papers/validation-ldh/scripts/run_review.py --review R01 \
      --pack runs/R01/pack --repo /frozen/meta-pipe --runs runs --model <model-id>

Use --arms to run a subset and --dry-run to print the plan without starting an agent.
Nothing here reads the reference answer key.
"""
from __future__ import annotations

import argparse
import json
import random
import shlex
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEED = 20261218
ARMS = ["metapipe", "unenforced", "bare"]
DEFAULT_CMD = ("claude -p --output-format json --model {model} --permission-mode bypassPermissions "
               "--disallowedTools WebSearch WebFetch")

PIPELINE_PROMPT = """Start project {rid}. Run meta-pipe Stages 01 to 06 and Stage 08 for the review question in
study_inputs/question_pack.yaml. Work without asking questions: the answers to the pipeline's human
decision points are in study_inputs/decisions.yaml. Search PubMed and Scopus with the search cutoff in
the question pack, use the CENTRAL export in study_inputs/central/ and the full texts in
study_inputs/fulltext/. Do not use web search or web fetch. When Stage 08 is complete, write
projects/{rid}/study_outputs/included_studies.csv (one row per study with registration number),
projects/{rid}/study_outputs/pooled.csv (estimate, lower, upper, k, measure) and
projects/{rid}/study_outputs/grade.txt (the certainty of evidence for the index outcome).
"""


def arm_order(review_id: str, seed: int = SEED) -> list[str]:
    """Arm order for one review; depends only on the seed and the review id."""
    return random.Random(f"{seed}:{review_id}").sample(ARMS, k=len(ARMS))


def envelope(stdout: str) -> dict:
    """Pick cost, tokens and turns out of a JSON envelope, if the agent printed one."""
    try:
        d = json.loads(stdout.strip().splitlines()[-1]) if stdout.strip() else {}
    except (json.JSONDecodeError, IndexError):
        return {}
    if not isinstance(d, dict):
        return {}
    u = d.get("usage") or {}
    return {k: v for k, v in {
        "cost_usd": d.get("total_cost_usd"), "num_turns": d.get("num_turns"),
        "agent_duration_ms": d.get("duration_ms"), "is_error": d.get("is_error"),
        "input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"),
        "cache_read_input_tokens": u.get("cache_read_input_tokens"),
        "cache_creation_input_tokens": u.get("cache_creation_input_tokens"),
        "model_usage": d.get("modelUsage"),
    }.items() if v is not None}


def run_arm(arm: str, a: argparse.Namespace, rdir: Path) -> dict:
    dest = rdir / arm
    prep = [sys.executable, str(HERE / "prepare_arm.py"), "--arm", arm, "--pack", str(a.pack), "--dest", str(dest)]
    if arm != "bare":
        prep += ["--repo", str(a.repo)]
    if a.dry_run:
        print("  would run:", shlex.join(prep))
        return {"arm": arm, "dry_run": True}
    subprocess.run(prep, check=True, stdout=subprocess.DEVNULL)
    cwd = dest if arm == "bare" else dest / "meta-pipe"
    prompt = (dest / "INSTRUCTION.md").read_text() if arm == "bare" else PIPELINE_PROMPT.format(rid=a.review)
    cmd = shlex.split(a.agent_cmd.replace("{model}", a.model))
    rec: dict = {"arm": arm, "review_id": a.review, "cmd": cmd, "cwd": str(cwd),
                 "start_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    t0 = time.time()
    try:
        p = subprocess.run(cmd, input=prompt, cwd=cwd, capture_output=True, text=True, timeout=a.timeout * 60)
        rec["exit_code"], out, err = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as e:
        rec["exit_code"], rec["timed_out"] = None, True
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        err = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or "")
    rec["runtime_min"] = round((time.time() - t0) / 60, 1)
    rec.update(envelope(out))
    (dest / "agent_output.json").write_text(out)
    (dest / "agent_stderr.log").write_text(err)
    (dest / "run.json").write_text(json.dumps(rec, indent=2))
    return rec


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--review", required=True, help="review id, e.g. R01")
    ap.add_argument("--pack", type=Path, required=True)
    ap.add_argument("--repo", type=Path, help="meta-pipe checkout at the frozen commit")
    ap.add_argument("--runs", type=Path, required=True, help="runs root; output goes to <runs>/<review>/<arm>/")
    ap.add_argument("--model", default="", help="model id passed to the agent command")
    ap.add_argument("--agent-cmd", default=DEFAULT_CMD, help="command template; {model} is substituted")
    ap.add_argument("--arms", nargs="+", choices=ARMS, help="run only these arms (order is still randomised)")
    ap.add_argument("--timeout", type=int, default=240, help="minutes per run")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if "{model}" in a.agent_cmd and not a.model:
        raise SystemExit("--model is required by the agent command")
    order = [x for x in arm_order(a.review) if not a.arms or x in a.arms]
    if any(x != "bare" for x in order) and not a.repo:
        raise SystemExit("--repo is required for the metapipe and unenforced arms")
    for f in ("question_pack.yaml", "decisions.yaml"):
        if not (a.pack / f).exists():
            raise SystemExit(f"pack is missing {f}")
    rdir = a.runs / a.review
    rdir.mkdir(parents=True, exist_ok=True)
    print(f"{a.review}: arm order {order}")
    results = []
    for arm in order:
        rec = run_arm(arm, a, rdir)
        results.append(rec)
        print(f"  {arm}: exit {rec.get('exit_code')}, {rec.get('runtime_min')} min, US${rec.get('cost_usd')}")
    if not a.dry_run:
        (rdir / "order.json").write_text(json.dumps({"order": order, "seed": SEED}, indent=2))


if __name__ == "__main__":
    main()
