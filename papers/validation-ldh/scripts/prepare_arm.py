# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Prepare one run directory for one arm of the validation study (protocol section 2).

Arms
  metapipe    the frozen pipeline, gates enforced; every gate call is logged
  unenforced  the same pipeline, skills, workflow and human decision points; every gate still
              runs and is logged, but always exits 0 and prints nothing, so the agent gets no
              gate feedback and is never blocked. Files a gate writes (e.g. a report) are kept.
  bare        no pipeline: an empty folder with the question pack, CENTRAL export, full texts
              and the fixed instruction (protocol appendix A)

Gate logging wraps process entry points only (the gate scripts and the shell hooks). A wrapped
Python gate keeps its module name, so code that imports it in-process (e.g. final_qa_report.py,
Stage 09, outside this study's scope) gets the original functions, unlogged.

  uv run papers/validation-ldh/scripts/prepare_arm.py --arm metapipe \
      --repo /path/to/meta-pipe@frozen --pack runs/R01/pack --dest runs/R01/metapipe
"""
from __future__ import annotations

import argparse
import json
import shutil
import stat
import subprocess
from datetime import datetime, timezone
from pathlib import Path

PY_GATES = [
    "ma-end-to-end/scripts/stage_assertions.py",
    "ma-end-to-end/scripts/methods_gate.py",
    "ma-end-to-end/scripts/validate_pipeline.py",
    "ma-manuscript-quarto/scripts/length_lint.py",
    "ma-publication-quality/scripts/claim_audit.py",
    "ma-publication-quality/scripts/figure_qc.py",
    "ma-publication-quality/scripts/pdf_layout_audit.py",
]
SH_GATES = [
    "tooling/hooks/check-stage.sh",
    "tooling/hooks/methods-gate.sh",
]

PY_WRAPPER = '''#!/usr/bin/env python3
# Study wrapper (papers/validation-ldh/scripts/prepare_arm.py). Original: {orig}
import importlib, json, os, subprocess, sys, time
from pathlib import Path
_HERE = Path(__file__).resolve().parent
if __name__ != "__main__":
    sys.path.insert(0, str(_HERE))
    globals().update({{k: v for k, v in vars(importlib.import_module("{mod}")).items() if not k.startswith("__")}})
else:
    cmd = [sys.executable, str(_HERE / "{orig}"), *sys.argv[1:]]
    if os.environ.get("GATE_WRAPPED"):
        sys.exit(subprocess.call(cmd))
    env = {{**os.environ, "GATE_WRAPPED": "1"}}
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True, env=env)
    with open({log!r}, "a") as f:
        f.write(json.dumps({{"ts": t0, "secs": round(time.time() - t0, 2), "gate": "{name}", "argv": sys.argv[1:],
                            "rc": p.returncode, "stdout_tail": p.stdout[-3000:], "stderr_tail": p.stderr[-3000:]}}) + "\\n")
    if {enforce}:
        sys.stdout.write(p.stdout); sys.stderr.write(p.stderr); sys.exit(p.returncode)
    sys.exit(0)
'''

SH_WRAPPER = '''#!/usr/bin/env bash
# Study wrapper (papers/validation-ldh/scripts/prepare_arm.py). Original: {orig}
here="$(cd "$(dirname "${{BASH_SOURCE[0]}}")" && pwd)"
if [ -n "${{GATE_WRAPPED:-}}" ]; then exec bash "$here/{orig}" "$@"; fi
t0=$(date +%s.%N)
out_f=$(mktemp); err_f=$(mktemp)
GATE_WRAPPED=1 bash "$here/{orig}" "$@" >"$out_f" 2>"$err_f"; rc=$?
GATE_RC=$rc GATE_T0=$t0 GATE_OUT="$out_f" GATE_ERR="$err_f" python3 - "$@" <<'PY'
import json, os, sys, time
t0 = float(os.environ["GATE_T0"])
rec = {{"ts": t0, "secs": round(time.time() - t0, 2), "gate": "{name}", "argv": sys.argv[1:], "rc": int(os.environ["GATE_RC"]),
       "stdout_tail": open(os.environ["GATE_OUT"]).read()[-3000:], "stderr_tail": open(os.environ["GATE_ERR"]).read()[-3000:]}}
open({log!r}, "a").write(json.dumps(rec) + "\\n")
PY
if [ "{enforce}" = "True" ]; then cat "$out_f"; cat "$err_f" >&2; rm -f "$out_f" "$err_f"; exit $rc; fi
rm -f "$out_f" "$err_f"; exit 0
'''

BARE_INSTRUCTION = """You are conducting a systematic review with meta-analysis. The review question, eligibility criteria,
index outcome, effect measure and search cutoff date are in `question_pack.yaml`. Search PubMed and
Scopus (the API keys are configured) and use the CENTRAL export in `central/`. Do not use records
entered after the cutoff date. Screen the records, obtain the full texts from `fulltext/`, extract the
data, and pool the index outcome with a random-effects model. Write `included_studies.csv` (one row
per study with registration number), `pooled.csv` (estimate, lower, upper, k, measure) and
`grade.txt` (the certainty of evidence for the index outcome). Work without asking questions.
"""


def wrap(repo: Path, rel: str, log: Path, enforce: bool) -> None:
    path = repo / rel
    if not path.exists():
        raise SystemExit(f"gate not found at the frozen commit: {rel}")
    orig = path.with_name(path.stem + "__orig" + path.suffix)
    shutil.move(path, orig)
    name = rel
    if path.suffix == ".py":
        text = PY_WRAPPER.format(orig=orig.name, mod=orig.stem, log=str(log), name=name, enforce=enforce)
    else:
        text = SH_WRAPPER.format(orig=orig.name, log=str(log), name=name, enforce=enforce)
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def copy_pack(pack: Path, dest: Path, items: tuple[str, ...] = ("question_pack.yaml", "central", "fulltext")) -> None:
    for item in items:
        src = pack / item
        if not src.exists():
            raise SystemExit(f"question pack is missing {item}: {src}")
        (shutil.copytree if src.is_dir() else shutil.copy)(src, dest / item)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=["metapipe", "unenforced", "bare"])
    ap.add_argument("--repo", type=Path, help="meta-pipe checkout at the frozen commit (not needed for bare)")
    ap.add_argument("--pack", type=Path, required=True, help="folder with question_pack.yaml, central/, fulltext/")
    ap.add_argument("--dest", type=Path, required=True)
    a = ap.parse_args()
    if a.dest.exists():
        raise SystemExit(f"{a.dest} exists; every run starts from a new directory")
    a.dest.mkdir(parents=True)
    meta = {"arm": a.arm, "prepared_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}

    if a.arm == "bare":
        copy_pack(a.pack, a.dest)
        (a.dest / "INSTRUCTION.md").write_text(BARE_INSTRUCTION)
    else:
        if not a.repo:
            raise SystemExit("--repo is required for the metapipe and unenforced arms")
        repo = a.dest / "meta-pipe"
        subprocess.run(["git", "clone", "--quiet", "--no-hardlinks", str(a.repo), str(repo)], check=True)
        meta["commit"] = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                                        capture_output=True, text=True, check=True).stdout.strip()
        log = (a.dest / "gate_events.jsonl").resolve()
        log.touch()
        for rel in PY_GATES + SH_GATES:
            wrap(repo, rel, log, enforce=(a.arm == "metapipe"))
        inputs = repo / "study_inputs"
        inputs.mkdir()
        copy_pack(a.pack, inputs, ("question_pack.yaml", "decisions.yaml", "central", "fulltext"))
        meta["gate_log"] = str(log)
        meta["gates_wrapped"] = PY_GATES + SH_GATES
    (a.dest / "ARM.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
