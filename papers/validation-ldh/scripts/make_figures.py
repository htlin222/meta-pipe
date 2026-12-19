# /// script
# requires-python = ">=3.10"
# dependencies = ["matplotlib>=3.8"]
# ///
"""Figures 1-3 of the manuscript, from the scored data (PNG at 300 dpi and PDF).

  Figure 1  selection flow (frame -> draw -> eligibility -> three arms)
  Figure 2  study-level recall per review and pooled, by arm
  Figure 3  ratio of reproduced to published estimate per review (log scale), by arm

  uv run papers/validation-ldh/scripts/make_figures.py --data papers/validation-ldh/data \
      --summary papers/validation-ldh/results/summary.json --frame papers/validation-ldh/data/frame.csv \
      --out papers/validation-ldh/results/figures
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

ARMS = [("metapipe", "meta-pipe (gates enforced)", "#0B2E8A", "o"),
        ("unenforced", "Unenforced (gates silent)", "#5B8DEF", "s"),
        ("bare", "Bare agent (no workflow)", "#9AA0A6", "D")]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.linewidth": 0.6, "xtick.major.width": 0.6,
                     "ytick.major.width": 0.6, "legend.frameon": False})
RATIO = {"RR", "OR", "HR", "IRR"}


def read(p: Path) -> list[dict]:
    return list(csv.DictReader(open(p)))


def save(fig, out: Path, name: str) -> None:
    for ext in ("png", "pdf"):
        fig.savefig(out / f"{name}.{ext}", dpi=300, bbox_inches="tight")
    plt.close(fig)


def fig1(summary: dict, frame: Path | None, out: Path) -> None:
    rows = read(frame) if frame and frame.exists() else []
    total = len(rows)
    auto = sum(1 for r in rows if r.get("auto_eligible") == "1")
    fl = summary.get("flow", {})
    n = summary.get("n_reviews", 0)
    boxes = [
        f"Cochrane reviews, PubMed date\n1 Jul–15 Dec 2026\nn = {total}",
        f"Passed automatic filters\nn = {auto}",
        f"Drawn and checked for eligibility\nn = {fl.get('checked', '?')}",
        f"Eligible index reviews\nn = {n}",
    ]
    side = [f"Excluded by filters\nn = {total - auto}" if rows else "",
            "", f"Ineligible, replaced by reserve\nn = {fl.get('ineligible', '?')}", ""]
    fig, ax = plt.subplots(figsize=(6.3, 5.2))
    ax.axis("off")
    ys = [0.9, 0.68, 0.46, 0.24]
    cx, bw = 0.33, 0.44
    for y, t, s in zip(ys, boxes, side):
        ax.add_patch(FancyBboxPatch((cx - bw / 2, y - 0.07), bw, 0.13, boxstyle="round,pad=0.005", fc="white", ec="black", lw=0.7))
        ax.text(cx, y - 0.005, t, ha="center", va="center", fontsize=7.5)
        if s:
            ax.add_patch(FancyBboxPatch((0.64, y - 0.17), 0.35, 0.1, boxstyle="round,pad=0.005", fc="#F1F3F4", ec="black", lw=0.6))
            ax.text(0.815, y - 0.12, s, ha="center", va="center", fontsize=7)
            ax.annotate("", xy=(0.64, y - 0.12), xytext=(cx, y - 0.12), arrowprops=dict(arrowstyle="->", lw=0.6))
    for y0, y1 in zip(ys[:-1], ys[1:]):
        ax.annotate("", xy=(cx, y1 + 0.06), xytext=(cx, y0 - 0.07), arrowprops=dict(arrowstyle="->", lw=0.7))
    for i, (_, lab, col, _) in enumerate(ARMS):
        x = 0.01 + i * 0.335
        ax.add_patch(FancyBboxPatch((x, -0.02), 0.315, 0.1, boxstyle="round,pad=0.005", fc="white", ec=col, lw=1.2))
        ax.text(x + 0.1575, 0.03, f"{lab}\nn = {n} runs", ha="center", va="center", fontsize=7)
        ax.annotate("", xy=(x + 0.1575, 0.085), xytext=(cx, ys[-1] - 0.07), arrowprops=dict(arrowstyle="->", lw=0.6))
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.05, 1.0)
    save(fig, out, "figure1_flow")


def fig2(studies: list[dict], summary: dict, out: Path) -> None:
    rec: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    for s in studies:
        rec[s["arm"]][s["review_id"]].append(int(s["included"]))
    reviews = sorted({s["review_id"] for s in studies})
    order = sorted(reviews, key=lambda r: -sum(rec["metapipe"][r]) / max(1, len(rec["metapipe"][r])))
    fig, ax = plt.subplots(figsize=(5.2, 0.17 * len(reviews) + 1.9))
    allx: list[float] = []
    for j, (arm, lab, col, mk) in enumerate(ARMS):
        if arm not in rec:
            continue
        ys = [i + (j - 1) * 0.22 for i in range(len(order))]
        xs = [sum(rec[arm][r]) / len(rec[arm][r]) if rec[arm][r] else math.nan for r in order]
        ax.scatter(xs, ys, s=12, color=col, marker=mk, label=lab, zorder=3, lw=0)
        allx += [x for x in xs if not math.isnan(x)]
        A = summary["arms"].get(arm, {}).get("recall")
        if A:
            y = len(order) + 0.9 + j * 0.9
            lo, hi = A["cluster_boot"]
            ax.plot([lo, hi], [y, y], color=col, lw=1.4)
            ax.scatter([A["p"]], [y], s=26, color=col, marker=mk, zorder=3, lw=0)
            ax.text(1.02, y, f"{A['x']}/{A['n']}  {100 * A['p']:.1f}% ({100 * lo:.1f}–{100 * hi:.1f})",
                    va="center", fontsize=7, color=col, transform=ax.get_yaxis_transform())
    ax.set_yticks(list(range(len(order))) + [len(order) + 1.8])
    ax.set_yticklabels(order + ["Pooled (95% CI)"], fontsize=7)
    ax.axhline(len(order) + 0.35, color="black", lw=0.5)
    ax.set_xlim(max(0.0, math.floor((min(allx, default=0.5) - 0.05) * 10) / 10), 1.0)
    ax.invert_yaxis()
    ax.set_xlabel("Study-level recall (reference studies included / reference studies)")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=3, fontsize=7)
    save(fig, out, "figure2_recall")


def fig3(ref: list[dict], runs: list[dict], out: Path) -> None:
    R = {r["review_id"]: r for r in ref}
    rows = [r for r in runs if r["estimate"] and R[r["review_id"]]["measure"].upper() in RATIO]
    reviews = sorted({r["review_id"] for r in rows})
    fig, ax = plt.subplots(figsize=(6.3, 0.17 * len(reviews) + 1.4))
    for lo, hi, shade in ((1 / 1.2, 1.2, "#F1F3F4"), (1 / 1.1, 1.1, "#DADCE0")):
        ax.axvspan(lo, hi, color=shade, lw=0, zorder=0)
    ax.axvline(1, color="black", lw=0.6)
    allx: list[float] = []
    for j, (arm, lab, col, mk) in enumerate(ARMS):
        xs, ys = [], []
        for i, rid in enumerate(reviews):
            r = next((x for x in rows if x["review_id"] == rid and x["arm"] == arm), None)
            if r:
                xs.append(float(r["estimate"]) / float(R[rid]["estimate"]))
                ys.append(i + (j - 1) * 0.22)
        ax.scatter(xs, ys, s=12, color=col, marker=mk, label=lab, zorder=3, lw=0)
        allx += xs
    ax.set_xscale("log")
    ticks = [0.5, 0.67, 0.75, 0.8, 0.9, 1, 1.1, 1.25, 1.33, 1.5, 2]
    ax.set_xticks(ticks)
    ax.set_xticklabels([str(t) for t in ticks])
    ax.minorticks_off()
    lim = min(2.5, max([1.3] + [max(x, 1 / x) * 1.1 for x in allx if x > 0]))
    ax.set_xlim(1 / lim, lim)
    ticks = [t for t in ticks if 1 / lim <= t <= lim]
    ax.set_xticks(ticks)
    ax.set_xticklabels([str(t) for t in ticks])
    ax.set_yticks(range(len(reviews)))
    ax.set_yticklabels(reviews, fontsize=7)
    ax.invert_yaxis()
    ax.set_xlabel("Ratio of reproduced to published pooled estimate (log scale); bands ±10% and ±20%")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=3, fontsize=7)
    save(fig, out, "figure3_estimates")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--summary", type=Path, required=True)
    ap.add_argument("--frame", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    summary = json.loads(a.summary.read_text())
    fig1(summary, a.frame, a.out)
    fig2(read(a.data / "per_study.csv"), summary, a.out)
    fig3(read(a.data / "reference.csv"), read(a.data / "per_review.csv"), a.out)
    print(f"figures 1-3 -> {a.out}")


if __name__ == "__main__":
    main()
