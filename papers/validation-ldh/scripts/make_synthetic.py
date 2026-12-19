# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Write a SYNTHETIC 30-review data set with the study's file layout, for testing the build.

The numbers are random and mean nothing. Every file starts with or contains the word SYNTHETIC
where the format allows, and the output folder must not be data/. Used by build.sh --demo.

  uv run papers/validation-ldh/scripts/make_synthetic.py --out /tmp/synthetic
"""
from __future__ import annotations

import argparse
import csv
import math
import random
from pathlib import Path

SCENARIOS = {  # recall, log-ratio SD per arm; "poor" exercises the manuscript's alternative wording
    "good": {"metapipe": (0.95, 0.04), "unenforced": (0.90, 0.08), "bare": (0.78, 0.15)},
    "poor": {"metapipe": (0.82, 0.15), "unenforced": (0.83, 0.15), "bare": (0.80, 0.16)},
}
REASONS = ["abstract_only", "not_indexed_before_cutoff", "fulltext_unavailable", "search_strategy",
           "screening", "fulltext_exclusion", "extraction"]
GATES = ["tooling/hooks/check-stage.sh", "ma-end-to-end/scripts/stage_assertions.py",
         "ma-end-to-end/scripts/methods_gate.py", "tooling/hooks/methods-gate.sh"]


def w(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="") as f:
        dw = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        dw.writeheader()
        dw.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--scenario", choices=sorted(SCENARIOS), default="good")
    a = ap.parse_args()
    if a.out.resolve().name == "data":
        raise SystemExit("refusing to write synthetic data into a folder named data/")
    a.out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(a.seed)
    ARMS = SCENARIOS[a.scenario]
    poor = a.scenario == "poor"
    ref, studies, runs, gm, ge, draw = [], [], [], [], [], []
    for i in range(1, 31):
        rid = f"R{i:02d}"
        measure = rng.choice(["RR", "RR", "OR", "HR", "MD"])
        k = rng.randint(3, 14)
        if measure == "MD":
            est = rng.uniform(-3, 3)
            half = rng.uniform(0.4, 1.5)
            lo, hi = est - half, est + half
        else:
            est = math.exp(rng.gauss(0, 0.35))
            half = rng.uniform(0.1, 0.4)
            lo, hi = est * math.exp(-half), est * math.exp(half)
        ref.append({"review_id": rid, "pmid": f"SYNTHETIC{i}", "outcome": "SYNTHETIC outcome", "measure": measure,
                    "estimate": f"{est:.3f}", "lo": f"{lo:.3f}", "hi": f"{hi:.3f}", "k_studies": k,
                    "grade": rng.choice(["high", "moderate", "low", "very low"])})
        draw.append({"draw_order": i, "role": "index", "pmid": f"SYNTHETIC{i}", "doi": "", "title": f"SYNTHETIC review {i}",
                     "eligibility_confirmed": "1", "replacement_reason": ""})
        for arm, (p, sd) in ARMS.items():
            inc = 0
            for j in range(k):
                got = rng.random() < p
                inc += got
                studies.append({"review_id": rid, "arm": arm, "study_id": f"{rid}-S{j:02d}",
                                "retrieved": int(got or rng.random() < 0.5), "included": int(got),
                                "miss_reason": "" if got else rng.choice(REASONS),
                                "indexed_before_cutoff": int(rng.random() < 0.9)})
            failed = arm == "bare" and rng.random() < 0.1
            if measure == "MD":
                e = est + rng.gauss(0, sd * 3)
                l, h = e - half, e + half
            else:
                e = est * math.exp(rng.gauss(0, sd))
                l, h = e * math.exp(-half), e * math.exp(half)
            runs.append({"review_id": rid, "arm": arm,
                         "estimate": "" if failed else f"{e:.3f}", "lo": "" if failed else f"{l:.3f}",
                         "hi": "" if failed else f"{h:.3f}", "k": inc, "measure": measure,
                         "n_included_total": inc + rng.randint(0, 2),
                         "grade": rng.choice(["high", "moderate", "low", "very low"]),
                         "runtime_min": round(rng.uniform(40, 110) if arm != "bare" else rng.uniform(10, 40), 1),
                         "cost_usd": round(rng.uniform(5, 11) if arm != "bare" else rng.uniform(1, 4), 2),
                         "human_interventions": int(rng.random() < 0.1), "gate_failures": "", "divergence": ""})
            if arm == "bare":
                continue
            nf = rng.randint(0, 4)
            res = 0
            for g in range(nf):
                resolved = arm == "metapipe" and rng.random() < (0.3 if poor else 0.9)
                res += resolved
                ge.append({"review_id": rid, "arm": arm, "gate": rng.choice(GATES), "args": f"SYNTHETIC {g}",
                           "n_calls": 2 if resolved else 1, "n_failed_calls": 1,
                           "status": "resolved" if resolved else "unresolved",
                           "calls_to_pass": 2 if resolved else "", "first_failure": "SYNTHETIC",
                           "true_error": int(rng.random() < 0.8)})
            gm.append({"review_id": rid, "arm": arm, "gate_calls": rng.randint(15, 40), "gate_failures": nf,
                       "gate_resolved": res, "gate_unresolved_end": nf - res})
    w(a.out / "reference.csv", ref)
    w(a.out / "per_study.csv", studies)
    w(a.out / "per_review.csv", runs)
    w(a.out / "gate_metrics.csv", gm)
    w(a.out / "gate_episodes.csv", ge)
    w(a.out / "draw.csv", draw)
    (a.out / "SYNTHETIC_DATA_README.txt").write_text("SYNTHETIC test data from make_synthetic.py. Not study results.\n")
    print(f"SYNTHETIC data -> {a.out}")


if __name__ == "__main__":
    main()
