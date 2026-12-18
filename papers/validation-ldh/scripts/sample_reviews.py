# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Draw the 30 index reviews (plus ordered reserves) from the frame (protocol section 3.3).

Run only after the protocol is registered: the registration records the SHA-256 of
frame.csv and the seed, so anyone can repeat the draw. Reserves replace a drawn review,
in order, only for the protocol's prespecified reasons (section 3.2).

Usage:
  uv run papers/validation-ldh/scripts/sample_reviews.py \
      --frame papers/validation-ldh/data/frame.csv --seed 20261218 \
      --n 30 --reserves 30 --out papers/validation-ldh/data/draw.csv
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import random


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frame", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--reserves", type=int, default=30)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    raw = open(a.frame, "rb").read()
    print(f"frame sha256: {hashlib.sha256(raw).hexdigest()}")
    rows = [r for r in csv.DictReader(open(a.frame)) if r["auto_eligible"] == "1"]
    rows.sort(key=lambda r: int(r["pmid"]))
    order = random.Random(a.seed).sample(rows, k=min(len(rows), a.n + a.reserves))
    with open(a.out, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["draw_order", "role", "pmid", "doi", "title", "eligibility_confirmed", "replacement_reason"])
        for i, r in enumerate(order, 1):
            w.writerow([i, "index" if i <= a.n else "reserve", r["pmid"], r["doi"], r["title"], "", ""])
    print(f"seed {a.seed}: {a.n} index + {len(order) - a.n} reserve reviews -> {a.out}")


if __name__ == "__main__":
    main()
