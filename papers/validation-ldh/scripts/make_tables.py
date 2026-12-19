# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Tables 1-3 and the per-review appendix table, as Markdown, from the scored data.

  Table 1  characteristics of the reproduced reviews
  Table 2  gate episodes by gate and arm (failures, true errors, false alarms, resolved, unresolved)
  Table 3  missed studies by reason and arm; first point of divergence outside ±10%

  uv run papers/validation-ldh/scripts/make_tables.py --data papers/validation-ldh/data \
      --summary papers/validation-ldh/results/summary.json --out papers/validation-ldh/results
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

ARM_LABEL = {"metapipe": "meta-pipe", "unenforced": "Unenforced", "bare": "Bare agent"}
ARMS = ["metapipe", "unenforced", "bare"]
REASON_LABEL = {
    "abstract_only": "Conference abstract only", "not_indexed_before_cutoff": "No record before cutoff",
    "fulltext_unavailable": "Full text unavailable", "search_strategy": "Search strategy",
    "screening": "Screening", "fulltext_exclusion": "Full-text exclusion", "extraction": "Extraction",
    "analysis": "Analysis", "unclassified": "Unclassified",
}


def read(p: Path) -> list[dict]:
    return list(csv.DictReader(open(p))) if p.exists() else []


def md(header: list[str], rows: list[list], note: str = "") -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out) + (f"\n\n{note}" if note else "") + "\n"


def ci(e: dict | list, d: int = 2) -> str:
    sep = " to " if min(e[1], e[2]) < 0 else "–"
    return f"{e[0]:.{d}f} ({e[1]:.{d}f}{sep}{e[2]:.{d}f})"


def table1(data: Path) -> str:
    ref = read(data / "reference.csv")
    titles = {r["pmid"]: r["title"] for r in read(data / "draw.csv")}
    rows = [[r["review_id"], titles.get(r["pmid"], ""), r.get("clinical_area", ""), r["outcome"], r["measure"],
             r["k_studies"], ci([float(r["estimate"]), float(r["lo"]), float(r["hi"])]),
             r.get("grade", ""), r.get("search_date", "")] for r in ref]
    return md(["Review", "Title", "Clinical area", "Index outcome", "Measure", "Studies", "Published estimate (95% CI)",
               "GRADE", "Last search"], rows,
              "Index analysis: Analysis 1.1, or the first pooled analysis of a primary outcome (protocol 3.2).")


def table2(data: Path) -> str:
    eps = read(data / "gate_episodes.csv")
    gm = read(data / "gate_metrics.csv")
    by: dict[tuple, Counter] = defaultdict(Counter)
    for e in eps:
        c = by[(e["gate"], e["arm"])]
        c["fail"] += 1
        c["true"] += e["true_error"] == "1"
        c["false"] += e["true_error"] == "0"
        c["res"] += e["status"] == "resolved"
        c["unres"] += e["status"] == "unresolved"
        c["true_unres"] += e["true_error"] == "1" and e["status"] == "unresolved"
    calls = Counter()
    for r in gm:
        calls[r["arm"]] += int(r["gate_calls"])
    rows = []
    for gate in sorted({g for g, _ in by}):
        for arm in ("metapipe", "unenforced"):
            c = by.get((gate, arm))
            if c:
                rows.append([gate.split("/")[-1], ARM_LABEL[arm], c["fail"], c["true"], c["false"], c["res"], c["unres"], c["true_unres"]])
    for arm in ("metapipe", "unenforced"):
        tot = Counter()
        for (g, a), c in by.items():
            if a == arm:
                tot.update(c)
        if tot:
            rows.append([f"**All gates** ({calls[arm]} calls)", f"**{ARM_LABEL[arm]}**", tot["fail"], tot["true"], tot["false"],
                         tot["res"], tot["unres"], tot["true_unres"]])
    return md(["Gate", "Arm", "Failing episodes", "True errors", "False alarms", "Resolved by agent",
               "Unresolved at end", "True errors unresolved"], rows,
              "An episode is the sequence of calls to one gate with the same arguments in one run. In the unenforced arm "
              "the agent never saw the failure, so unresolved true errors passed undetected. True error or false alarm "
              "labelled by the reference assessor, blinded to arm.")


def table3(data: Path, summary: dict) -> str:
    rows = []
    for key, lab in REASON_LABEL.items():
        vals = [summary["arms"].get(a, {}).get("miss_reasons", {}).get(key, 0) for a in ARMS]
        if any(vals):
            rows.append([lab, *vals])
    rows.append(["**Total missed**", *[summary["arms"][a]["recall"]["n"] - summary["arms"][a]["recall"]["x"]
                                      if a in summary["arms"] else "" for a in ARMS]])
    t = md(["Reason a reference study was missed", *[ARM_LABEL[a] for a in ARMS]], rows)
    div = []
    for a in ARMS:
        for e in summary["arms"].get(a, {}).get("per_review", []):
            if e.get("within_10pct") == 0 or "published" not in e:
                pr = next((r for r in read(data / "per_review.csv") if r["review_id"] == e["review_id"] and r["arm"] == a), {})
                div.append([e["review_id"], ARM_LABEL[a], e.get("status", f"{e.get('ratio_of_estimates', e.get('difference', 0)):.2f}"),
                            pr.get("divergence", "") or "[to classify]"])
    t += "\n" + md(["Review", "Arm", "Ratio (or difference) vs published", "First point of divergence"], div,
                   "Divergence categories (protocol 5.2): study set, extracted numbers, outcome or time-point choice, model, measure.")
    return t


def appendix(summary: dict) -> str:
    rows = []
    for a in ARMS:
        for e in summary["arms"].get(a, {}).get("per_review", []):
            if "published" in e:
                rows.append([e["review_id"], ARM_LABEL[a], e["measure"], e["recall"], ci(e["published"]), ci(e["pipeline"]),
                             "yes" if e["within_10pct"] else "no", "yes" if e["same_conclusion"] else "no"])
            else:
                rows.append([e["review_id"], ARM_LABEL[a], e["measure"], e["recall"], "", e.get("status", ""), "no", ""])
    rows.sort(key=lambda r: (r[0], ARMS.index(next(k for k, v in ARM_LABEL.items() if v == r[1]))))
    return md(["Review", "Arm", "Measure", "Recall", "Published (95% CI)", "Reproduced (95% CI)", "Within ±10%", "Same conclusion"], rows)


def supplement_files(out: Path) -> None:
    """Export prompts and the gate list from the scripts themselves, so the supplement cannot drift."""
    import importlib.util
    here = Path(__file__).resolve().parent

    def load(name: str):
        spec = importlib.util.spec_from_file_location(name, here / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        return mod

    prep, runner = load("prepare_arm"), load("run_review")
    (out / "prompt_bare.txt").write_text(prep.BARE_INSTRUCTION.strip() + "\n")
    (out / "prompt_pipeline.txt").write_text(runner.PIPELINE_PROMPT.replace("{rid}", "{review_id}").strip() + "\n")
    rows = [[f"`{g}`", "Python" if g.endswith(".py") else "shell hook / stage gate"] for g in prep.PY_GATES + prep.SH_GATES]
    (out / "gate_list.md").write_text(md(["Gate entry point (frozen commit)", "Kind"], rows))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--summary", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    s = json.loads(a.summary.read_text())
    (a.out / "table1.md").write_text(table1(a.data))
    (a.out / "table2.md").write_text(table2(a.data))
    (a.out / "table3.md").write_text(table3(a.data, s))
    (a.out / "appendix_per_review.md").write_text(appendix(s))
    supplement_files(a.out)
    print(f"tables 1-3 and appendix -> {a.out}")


if __name__ == "__main__":
    main()
