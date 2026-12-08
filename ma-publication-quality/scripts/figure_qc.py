# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10", "numpy>=1.26"]
# ///
"""Deterministic raster QC for manuscript figures (first half of the figure review loop).

Rasterised checks that need no judgement, run on the PNGs a manuscript embeds:

- resolution: >= 300 dpi at the declared size (line art: >= 600 recommended)
- print width: <= max width for the journal (default 7.2 in, double column)
- clipping: ink touching a canvas edge (labels or legends cut off)
- margins: excess blank border (> 12% of a side) wastes print space
- blank / near-empty canvas
- caption audit (optional, from a .qmd/.md file): legends that rely on colour
  words, US spellings in BMJ-style captions, CI written with a hyphen/en dash

The second half of the loop is the independent visual reviewer
(ma-publication-quality/references/figure-review-protocol.md). Both must pass.

Usage:
  uv run ma-publication-quality/scripts/figure_qc.py --figures projects/<p>/07_manuscript/figures \
      [--captions projects/<p>/07_manuscript/figures.qmd] [--max-width 7.2] [--json out.json]
Exit code 0 = all pass, 1 = at least one FAIL.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

COLOUR_WORDS = r"\b(red|green|blue|orange|yellow|purple|grey|gray|pink|black|white|colou?red|colou?rs?|shaded in)\b"
US_SPELLINGS = {"centered": "centred", "color": "colour", "randomized": "randomised", "analyze": "analyse",
                "favor": "favour", "favors": "favours", "tumor": "tumour", "gray": "grey"}


def check_png(p: Path, max_width: float, min_dpi: int) -> dict:
    im = Image.open(p)
    dpi = im.info.get("dpi", (None, None))[0]
    w_px, h_px = im.size
    r = {"file": p.name, "px": [w_px, h_px], "dpi": round(dpi) if dpi else None, "issues": [], "warnings": []}
    if not dpi:
        r["warnings"].append("no dpi metadata; assuming 300 for size checks")
        dpi = 300
    w_in, h_in = w_px / dpi, h_px / dpi
    r["inches"] = [round(w_in, 2), round(h_in, 2)]
    if dpi < min_dpi - 1:
        r["issues"].append(f"resolution {dpi:.0f} dpi < {min_dpi}")
    if w_in > max_width + 0.05:
        r["warnings"].append(f"print width {w_in:.2f} in > {max_width} in: text will shrink when placed")
    g = np.asarray(im.convert("L"), dtype=np.float32) / 255.0
    ink = g < 0.92
    if not ink.any():
        r["issues"].append("blank canvas")
        return r
    b = max(2, round(dpi / 150))
    edges = {"top": ink[:b].mean(), "bottom": ink[-b:].mean(), "left": ink[:, :b].mean(), "right": ink[:, -b:].mean()}
    hit = [k for k, v in edges.items() if v > 0.002]
    if hit:
        r["issues"].append("ink touches edge (possible clipping): " + ", ".join(hit))
    rows = np.where(ink.any(axis=1))[0]
    cols = np.where(ink.any(axis=0))[0]
    m = {"top": rows[0] / h_px, "bottom": 1 - (rows[-1] + 1) / h_px, "left": cols[0] / w_px, "right": 1 - (cols[-1] + 1) / w_px}
    r["margins"] = {k: round(v, 3) for k, v in m.items()}
    big = [f"{k} {v:.0%}" for k, v in m.items() if v > 0.12]
    if big:
        r["warnings"].append("excess blank margin: " + ", ".join(big))
    fill = ink.mean()
    r["ink_fraction"] = round(float(fill), 4)
    if fill < 0.003:
        r["issues"].append("near-empty figure")
    # chroma: if the figure is chromatic, remind the reviewer to confirm it reads in greyscale
    rgb = np.asarray(im.convert("RGB"), dtype=np.int16)
    chroma = (rgb.max(axis=2) - rgb.min(axis=2)) > 40
    r["chromatic"] = bool(chroma.mean() > 0.002)
    return r


def audit_captions(qmd: Path) -> dict[str, list[str]]:
    txt = qmd.read_text(encoding="utf-8")
    out: dict[str, list[str]] = {}
    for cap, path in re.findall(r"!\[(.*?)\]\(([^)]+?\.(?:png|jpe?g|tiff?|pdf))\)", txt, flags=re.S):
        name = Path(path).name
        probs = []
        for mword in re.findall(COLOUR_WORDS, cap, flags=re.I):
            probs.append(f"caption refers to colour ('{mword}'): describe symbols/shapes instead")
        for us, uk in US_SPELLINGS.items():
            if re.search(rf"\b{us}\b", cap, flags=re.I):
                probs.append(f"US spelling '{us}' (BMJ: '{uk}')")
        if re.search(r"\d\s*[-–]\s*\d+\.\d+\)", cap):
            probs.append("interval written with a dash; BMJ style is '1.60 (0.72 to 3.52)'")
        out[name] = probs
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--figures", required=True, type=Path, help="directory of PNG figures (or a single PNG)")
    ap.add_argument("--captions", type=Path, help="figures.qmd / manuscript file holding ![caption](path) entries")
    ap.add_argument("--max-width", type=float, default=7.2)
    ap.add_argument("--min-dpi", type=int, default=300)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    pngs = [a.figures] if a.figures.is_file() else sorted(a.figures.glob("*.png"))
    if not pngs:
        print(f"no PNG files in {a.figures}", file=sys.stderr)
        return 1
    caps = audit_captions(a.captions) if a.captions else {}
    res = []
    for p in pngs:
        r = check_png(p, a.max_width, a.min_dpi)
        r["issues"] += caps.get(p.name, [])
        if a.captions and p.name not in caps:
            r["warnings"].append("not referenced in captions file")
        r["status"] = "FAIL" if r["issues"] else ("WARN" if r["warnings"] else "PASS")
        res.append(r)
    print("| Figure | Size (in) | dpi | Status | Issues / warnings |\n|---|---|---|---|---|")
    for r in res:
        notes = "; ".join(r["issues"] + [f"(warn) {w}" for w in r["warnings"]]) or "-"
        print(f"| {r['file']} | {r['inches'][0] if 'inches' in r else '?'} x {r['inches'][1] if 'inches' in r else '?'} | {r['dpi']} | {r['status']} | {notes} |")
    if any(r.get("chromatic") for r in res):
        print("\nChromatic figures present: the visual reviewer must confirm each reads in greyscale (shape/symbol coding).")
    if a.json:
        a.json.write_text(json.dumps(res, indent=2))
    n_fail = sum(r["status"] == "FAIL" for r in res)
    print(f"\n{len(res)} figures: {n_fail} FAIL, {sum(r['status'] == 'WARN' for r in res)} WARN")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
