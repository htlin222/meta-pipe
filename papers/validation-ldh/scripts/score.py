# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Score the validation study (protocol section 6). Every number in the manuscript comes from here.

Inputs (schemas in ../data/SCHEMA.md):
  reference.csv   one row per index review: published pooled estimate of the index outcome
  per_study.csv   one row per (review, arm, reference study): found / included by the arm
  per_review.csv  one row per (review, arm): pooled estimate, GRADE, time, cost, human input
  gate_metrics.csv, gate_episodes.csv   optional, from agent_events.py
Arms: "metapipe" (gates enforced), "unenforced" (same pipeline, gates silent), "bare" (same model, no pipeline).

Outputs: summary.json and tables.md in --out.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
from collections import defaultdict
from pathlib import Path

Z = 1.959963984540054
TOL = math.log(1.10)  # primary agreement margin: pooled ratio within +/-10 % (protocol 6.2)
TOL2 = math.log(1.20)
BOOT = 5000
MISS_REASONS = ("not_indexed_before_cutoff", "abstract_only", "search_strategy", "screening",
                "fulltext_unavailable", "fulltext_exclusion", "extraction", "analysis", "unclassified")
SEED = 20261218


def wilson(x: int, n: int) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = x / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def read(path: Path) -> list[dict]:
    return list(csv.DictReader(open(path)))


def ratio_scale(measure: str) -> bool:
    return measure.upper() in {"RR", "OR", "HR", "IRR"}


def to_log(est: float, lo: float, hi: float, measure: str) -> tuple[float, float]:
    """Point estimate and SE on the analysis scale (log for ratios; raw for MD/SMD)."""
    if ratio_scale(measure):
        return math.log(est), (math.log(hi) - math.log(lo)) / (2 * Z)
    return est, (hi - lo) / (2 * Z)


def significant(lo: float, hi: float, measure: str) -> int:
    null = 1.0 if ratio_scale(measure) else 0.0
    return 1 if (lo > null or hi < null) else 0


def direction(est: float, measure: str) -> int:
    null = 1.0 if ratio_scale(measure) else 0.0
    return (est > null) - (est < null)


def dl_pool(y: list[float], se: list[float]) -> dict:
    """DerSimonian-Laird random effects (pooling discrepancies across reviews, protocol 6.3)."""
    k = len(y)
    if k == 0:
        return {}
    w = [1 / s ** 2 for s in se]
    fe = sum(wi * yi for wi, yi in zip(w, y)) / sum(w)
    q = sum(wi * (yi - fe) ** 2 for wi, yi in zip(w, y))
    c = sum(w) - sum(wi ** 2 for wi in w) / sum(w)
    tau2 = max(0.0, (q - (k - 1)) / c) if k > 1 and c > 0 else 0.0
    ws = [1 / (s ** 2 + tau2) for s in se]
    mu = sum(wi * yi for wi, yi in zip(ws, y)) / sum(ws)
    s = math.sqrt(1 / sum(ws))
    i2 = max(0.0, (q - (k - 1)) / q) * 100 if q > 0 else 0.0
    return {"k": k, "est": mu, "lo": mu - Z * s, "hi": mu + Z * s, "tau2": tau2, "I2": i2}


def cluster_boot(by_review: dict[str, list[int]], reviews: list[str]) -> tuple[float, float]:
    rng = random.Random(SEED)
    vals = []
    for _ in range(BOOT):
        pick = [rng.choice(reviews) for _ in reviews]
        x = sum(sum(by_review[r]) for r in pick)
        n = sum(len(by_review[r]) for r in pick)
        vals.append(x / n if n else float("nan"))
    vals.sort()
    return vals[int(0.025 * BOOT)], vals[int(0.975 * BOOT) - 1]


def paired_diff_boot(a: dict[str, list[int]], b: dict[str, list[int]], reviews: list[str]) -> tuple[float, float, float]:
    def rec(d, pick):
        n = sum(len(d[r]) for r in pick)
        return sum(sum(d[r]) for r in pick) / n if n else float("nan")
    point = rec(a, reviews) - rec(b, reviews)
    rng = random.Random(SEED + 1)
    vals = sorted(rec(a, p) - rec(b, p) for p in ([rng.choice(reviews) for _ in reviews] for _ in range(BOOT)))
    return point, vals[int(0.025 * BOOT)], vals[int(0.975 * BOOT) - 1]


def indexed_recall(studies: list[dict], arm: str) -> dict:
    """Sensitivity 6.6: reference studies with a PubMed/Scopus record before the cutoff."""
    rows = [s for s in studies if s["arm"] == arm and s.get("indexed_before_cutoff", "") == "1"]
    x, n = sum(int(s["included"]) for s in rows), len(rows)
    return {"x": x, "n": n, "p": x / n if n else float("nan"), "wilson": wilson(x, n)}


def precision(runs: list[dict], rec: dict[str, list[int]], arm: str) -> dict:
    tp = tot = 0
    for r in runs:
        if r["arm"] == arm and r.get("n_included_total"):
            tp += sum(rec[r["review_id"]])
            tot += int(r["n_included_total"])
    if tp > tot:
        raise SystemExit(f"{arm}: n_included_total is smaller than the reference studies marked included")
    return {"x": tp, "n": tot, "p": tp / tot if tot else float("nan"), "wilson": wilson(tp, tot)}


def mcnemar_exact(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def fmt(x: float, d: int = 3) -> str:
    return "NA" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{d}f}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="folder with reference.csv, per_study.csv, per_review.csv")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    d, out = Path(a.data), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    ref = {r["review_id"]: r for r in read(d / "reference.csv")}
    studies = read(d / "per_study.csv")
    runs = read(d / "per_review.csv")
    reviews = sorted(ref)
    arms = sorted({r["arm"] for r in runs})
    summary: dict = {"n_reviews": len(reviews), "arms": {}}

    recall_by: dict[str, dict[str, list[int]]] = {arm: defaultdict(list) for arm in arms}
    found_by: dict[str, dict[str, list[int]]] = {arm: defaultdict(list) for arm in arms}
    miss_reasons: dict[str, dict[str, int]] = {arm: {k: 0 for k in MISS_REASONS} for arm in arms}
    for s in studies:
        arm = s["arm"]
        recall_by[arm][s["review_id"]].append(int(s["included"]))
        found_by[arm][s["review_id"]].append(int(s["retrieved"]))
        if s["included"] == "0":
            reason = s.get("miss_reason") or "unclassified"
            miss_reasons[arm][reason] = miss_reasons[arm].get(reason, 0) + 1

    agree: dict[str, dict[str, int]] = {}
    for arm in arms:
        x = sum(sum(v) for v in recall_by[arm].values())
        n = sum(len(v) for v in recall_by[arm].values())
        xr = sum(sum(v) for v in found_by[arm].values())
        lo_b, hi_b = cluster_boot(recall_by[arm], reviews)
        A: dict = {
            "recall": {"x": x, "n": n, "p": x / n if n else float("nan"), "wilson": wilson(x, n),
                       "cluster_boot": (lo_b, hi_b)},
            "retrieval": {"x": xr, "n": n, "p": xr / n if n else float("nan"), "wilson": wilson(xr, n)},
            "miss_reasons": dict(miss_reasons[arm]),
            "recall_indexed": indexed_recall(studies, arm),
            "precision": precision(runs, recall_by[arm], arm),
            "per_review": [],
        }
        ylog, selog = [], []
        within10 = within20 = concl = grade_eq = grade_n = completed = 0
        agree[arm] = {}
        for rid in reviews:
            R = ref[rid]
            m = R["measure"]
            row = next((r for r in runs if r["review_id"] == rid and r["arm"] == arm), None)
            rec = recall_by[arm][rid]
            entry = {"review_id": rid, "measure": m, "recall": f"{sum(rec)}/{len(rec)}"}
            if row is None or not row.get("estimate"):
                entry["status"] = "no pooled estimate"
                agree[arm][rid] = 0
                A["per_review"].append(entry)
                continue
            completed += 1
            pe, pl, ph = float(R["estimate"]), float(R["lo"]), float(R["hi"])
            me, ml, mh = float(row["estimate"]), float(row["lo"]), float(row["hi"])
            y1, s1 = to_log(me, ml, mh, m)
            y0, s0 = to_log(pe, pl, ph, m)
            diff = y1 - y0
            # the two estimates share data, so this SE is conservative (protocol 6.3)
            ylog.append(diff)
            selog.append(math.sqrt(s1 ** 2 + s0 ** 2))
            if ratio_scale(m):
                w10, w20 = abs(diff) <= TOL, abs(diff) <= TOL2
                entry["ratio_of_estimates"] = math.exp(diff)
            else:
                # MD/SMD: margin is 10 % / 20 % of the published CI half-width plus |estimate| (protocol 6.2)
                scale = max(abs(pe), (ph - pl) / 2)
                w10, w20 = abs(diff) <= 0.10 * scale, abs(diff) <= 0.20 * scale
                entry["difference"] = diff
            same = (direction(me, m) == direction(pe, m)) and (significant(ml, mh, m) == significant(pl, ph, m))
            within10 += w10
            within20 += w20
            concl += same
            agree[arm][rid] = int(w10)
            if R.get("grade") and row.get("grade"):
                grade_n += 1
                grade_eq += R["grade"].strip().lower() == row["grade"].strip().lower()
            entry.update({"published": [pe, pl, ph], "pipeline": [me, ml, mh],
                          "within_10pct": int(w10), "within_20pct": int(w20), "same_conclusion": int(same),
                          "runtime_min": row.get("runtime_min"), "cost_usd": row.get("cost_usd"),
                          "human_interventions": row.get("human_interventions")})
            A["per_review"].append(entry)
        k = len(reviews)
        A["completed"] = {"x": completed, "n": k}
        A["within_10pct"] = {"x": within10, "n": k, "wilson": wilson(within10, k)}
        A["within_20pct"] = {"x": within20, "n": k, "wilson": wilson(within20, k)}
        A["same_conclusion"] = {"x": concl, "n": k, "wilson": wilson(concl, k)}
        A["grade_agreement"] = {"x": grade_eq, "n": grade_n}
        ratio_only = [(y, s) for (y, s), rid in zip(zip(ylog, selog), [e["review_id"] for e in A["per_review"] if "published" in e])
                      if ratio_scale(ref[rid]["measure"])]
        if ratio_only:
            p = dl_pool([y for y, _ in ratio_only], [s for _, s in ratio_only])
            A["pooled_ratio_of_estimates"] = {"k": p["k"], "est": math.exp(p["est"]), "lo": math.exp(p["lo"]),
                                              "hi": math.exp(p["hi"]), "I2": p["I2"]}
        rt = [float(e["runtime_min"]) for e in A["per_review"] if e.get("runtime_min")]
        cs = [float(e["cost_usd"]) for e in A["per_review"] if e.get("cost_usd")]
        A["runtime_min"] = {"median": sorted(rt)[len(rt) // 2] if rt else None, "min": min(rt, default=None), "max": max(rt, default=None)}
        hi_ = [float(e["human_interventions"]) for e in A["per_review"] if e.get("human_interventions")]
        A["human_interventions"] = {"median": sorted(hi_)[len(hi_) // 2] if hi_ else None, "total": sum(hi_)}
        gf = [int(r["gate_failures"]) for r in runs if r["arm"] == arm and r.get("gate_failures")]
        A["gate_failures"] = {"total": sum(gf), "reviews_with_any": sum(1 for g in gf if g > 0)}
        A["cost_usd"] = {"median": sorted(cs)[len(cs) // 2] if cs else None, "min": min(cs, default=None), "max": max(cs, default=None)}
        summary["arms"][arm] = A

    summary["comparison"] = {}
    for other in [x for x in arms if x != "metapipe"]:
        if "metapipe" not in arms:
            break
        pt, lo, hi = paired_diff_boot(recall_by["metapipe"], recall_by[other], reviews)
        b = sum(1 for r in reviews if agree["metapipe"][r] == 1 and agree[other][r] == 0)
        c = sum(1 for r in reviews if agree["metapipe"][r] == 0 and agree[other][r] == 1)
        summary["comparison"][other] = {"recall_difference": {"est": pt, "lo": lo, "hi": hi},
                                        "within10_discordant": {"metapipe_only": b, "other_only": c,
                                                                "mcnemar_exact_p": mcnemar_exact(b, c)}}

    # agent behaviour (protocol 5.3): gate_metrics.csv and gate_episodes.csv from agent_events.py
    gm, ge = d / "gate_metrics.csv", d / "gate_episodes.csv"
    if gm.exists():
        for arm in arms:
            rows = [r for r in read(gm) if r["arm"] == arm]
            if not rows:
                continue
            G = {k: sum(int(r[k]) for r in rows) for k in ("gate_calls", "gate_failures", "gate_resolved", "gate_unresolved_end")}
            G["reviews_with_failure"] = sum(1 for r in rows if int(r["gate_failures"]) > 0)
            if ge.exists():
                eps = [r for r in read(ge) if r["arm"] == arm]
                lab = [r for r in eps if r["true_error"] in ("0", "1")]
                G["episodes_labelled"] = {"x": len(lab), "n": len(eps)}
                G["true_errors"] = sum(r["true_error"] == "1" for r in lab)
                G["true_errors_resolved"] = sum(r["true_error"] == "1" and r["status"] == "resolved" for r in lab)
                G["true_errors_unresolved"] = sum(r["true_error"] == "1" and r["status"] == "unresolved" for r in lab)
                G["false_alarms"] = sum(r["true_error"] == "0" for r in lab)
                ctp = sorted(int(r["calls_to_pass"]) for r in eps if r["calls_to_pass"])
                G["calls_to_pass_median"] = ctp[len(ctp) // 2] if ctp else None
            summary["arms"][arm]["gates"] = G

    draw = d / "draw.csv"
    if draw.exists():
        rows = read(draw)
        checked = [r for r in rows if r.get("eligibility_confirmed") in ("0", "1")]
        reasons: dict[str, int] = defaultdict(int)
        for r in checked:
            if r["eligibility_confirmed"] == "0":
                reasons[r.get("replacement_reason") or "unstated"] += 1
        summary["flow"] = {"checked": len(checked), "eligible": sum(r["eligibility_confirmed"] == "1" for r in checked),
                           "ineligible": sum(r["eligibility_confirmed"] == "0" for r in checked),
                           "reasons": dict(reasons)}

    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=float))
    L = ["| Review | Measure | Arm | Recall | Published (95% CI) | Pipeline (95% CI) | Ratio | ±10% | Same conclusion |",
         "|---|---|---|---|---|---|---|---|---|"]
    for arm in arms:
        for e in summary["arms"][arm]["per_review"]:
            if "published" not in e:
                L.append(f"| {e['review_id']} | {e['measure']} | {arm} | {e['recall']} | | {e['status']} | | | |")
                continue
            p, q = e["published"], e["pipeline"]
            ratio = fmt(e.get("ratio_of_estimates", e.get("difference", float('nan'))), 2)
            L.append(f"| {e['review_id']} | {e['measure']} | {arm} | {e['recall']} | {p[0]:.2f} ({p[1]:.2f}–{p[2]:.2f}) | "
                     f"{q[0]:.2f} ({q[1]:.2f}–{q[2]:.2f}) | {ratio} | {'yes' if e['within_10pct'] else 'no'} | "
                     f"{'yes' if e['same_conclusion'] else 'no'} |")
    (out / "tables.md").write_text("\n".join(L) + "\n")
    for arm in arms:
        r = summary["arms"][arm]["recall"]
        print(f"{arm}: recall {r['x']}/{r['n']} = {fmt(r['p'])} (Wilson {fmt(r['wilson'][0])}–{fmt(r['wilson'][1])}; "
              f"cluster bootstrap {fmt(r['cluster_boot'][0])}–{fmt(r['cluster_boot'][1])}); "
              f"within ±10%: {summary['arms'][arm]['within_10pct']['x']}/{len(reviews)}")
    print(f"-> {out/'summary.json'}, {out/'tables.md'}")


if __name__ == "__main__":
    main()
