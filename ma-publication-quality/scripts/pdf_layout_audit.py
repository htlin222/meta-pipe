"""Layout audit for a rendered manuscript PDF (runs after every PDF render).

Catches layout breakage that a successful render does not report, chiefly long
tables that cannot break across pages: Typst then piles the rows that do not fit
on top of each other at the foot of the page (unreadable, and the data are lost).

Checks, per page, from the PDF's own glyph boxes:

- FAIL overprint: glyphs drawn on top of other glyphs (stacked table rows,
  colliding text)
- FAIL off-page: text outside the page box (clipped content)
- FAIL past-footer: body text running into or below the page-number footer
- WARN right-margin: text far beyond the body text's right edge (over-wide table)
- FAIL no text: the PDF has no page or no readable text, so none of the above could be checked

With --png-dir, every flagged page is rasterised with the offending glyphs boxed
in red, plus a contact sheet of all pages, so the agent (or a person) can look at
the evidence, fix the source, re-render and run the audit again until it passes.

Usage:
  uv run --project tooling/python ma-publication-quality/scripts/pdf_layout_audit.py \
      --pdf projects/<p>/07_manuscript/index.pdf \
      [--png-dir projects/<p>/09_qa/pdf_layout] [--json projects/<p>/09_qa/pdf_layout_audit.json]
Exit code 0 = PASS (warnings allowed), 1 = at least one FAIL, 2 = usage error.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import pdfplumber

OVERLAP_FRACTION = 0.35   # share of the smaller glyph box that must be covered
MIN_OVERPRINT_PAIRS = 3   # stray kerning collisions stay below this per page
GRID = 12.0               # pt, bucket size for the overlap sweep


def _area(c: dict) -> float:
    return max(0.0, c["x1"] - c["x0"]) * max(0.0, c["bottom"] - c["top"])


def overprinted_chars(chars: list[dict]) -> list[tuple[dict, dict]]:
    """Pairs of visible glyphs whose boxes overlap by more than OVERLAP_FRACTION."""
    glyphs = [c for c in chars if c.get("text", "").strip() and _area(c) > 0.5]
    buckets: dict[tuple[int, int], list[int]] = defaultdict(list)
    for i, c in enumerate(glyphs):
        for gx in range(int(c["x0"] // GRID), int(c["x1"] // GRID) + 1):
            for gy in range(int(c["top"] // GRID), int(c["bottom"] // GRID) + 1):
                buckets[(gx, gy)].append(i)
    seen: set[tuple[int, int]] = set()
    pairs = []
    for members in buckets.values():
        for a_pos, i in enumerate(members):
            for j in members[a_pos + 1:]:
                key = (min(i, j), max(i, j))
                if key in seen:
                    continue
                seen.add(key)
                a, b = glyphs[i], glyphs[j]
                w = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])
                h = min(a["bottom"], b["bottom"]) - max(a["top"], b["top"])
                if w <= 0 or h <= 0:
                    continue
                if w * h > OVERLAP_FRACTION * min(_area(a), _area(b)):
                    pairs.append((a, b))
    return pairs


def _union(boxes: list[tuple]) -> tuple:
    """One rectangle around all offending glyphs of an issue (padded), for the evidence image."""
    return (min(b[0] for b in boxes) - 3, min(b[1] for b in boxes) - 3,
            max(b[2] for b in boxes) + 3, max(b[3] for b in boxes) + 3)


def footer_top(words: list[dict], width: float, height: float) -> float | None:
    """Top of the page-number footer: a lone number, centred, in the bottom 12% of the page."""
    candidates = [w for w in words
                  if re.fullmatch(r"\d{1,4}", w["text"]) and w["top"] > 0.88 * height
                  and abs((w["x0"] + w["x1"]) / 2 - width / 2) < 0.08 * width]
    return min(c["top"] for c in candidates) if candidates else None


def audit(pdf_path: Path) -> dict:
    report: dict = {"pdf": str(pdf_path), "pages": [], "fail": 0, "warn": 0}
    with pdfplumber.open(pdf_path) as pdf:
        page_words = []
        by_size: dict[tuple[int, int], list[float]] = defaultdict(list)  # portrait and landscape apart
        for page in pdf.pages:
            ws = page.extract_words(use_text_flow=False, keep_blank_chars=False)
            page_words.append(ws)
            by_size[(round(page.width), round(page.height))].extend(w["x1"] for w in ws)
        body_rights = {k: sorted(v)[int(0.97 * (len(v) - 1))] for k, v in by_size.items() if v}

        for n, (page, ws) in enumerate(zip(pdf.pages, page_words), start=1):
            width, height = float(page.width), float(page.height)
            issues, warnings, regions = [], [], []

            pairs = overprinted_chars(page.chars)
            if len(pairs) >= MIN_OVERPRINT_PAIRS:
                ys = sorted(a["top"] for a, _ in pairs)
                issues.append(f"overprint: {len(pairs)} overlapping glyph pairs between y={ys[0]:.0f} and "
                              f"y={ys[-1]:.0f} pt (rows or text drawn on top of each other; a long table that "
                              "cannot break across pages?)")
                regions.append(_union([(min(a['x0'], b['x0']), min(a['top'], b['top']),
                           max(a['x1'], b['x1']), max(a['bottom'], b['bottom'])) for a, b in pairs]))

            off = [w for w in ws if w["x0"] < -1 or w["x1"] > width + 1 or w["top"] < -1 or w["bottom"] > height + 1]
            if off:
                issues.append(f"off-page: {len(off)} words outside the page box, e.g. {off[0]['text']!r}")
                regions.append(_union([(w["x0"], w["top"], w["x1"], w["bottom"]) for w in off]))

            ftop = footer_top(ws, width, height)
            if ftop is not None:
                below = [w for w in ws if w["bottom"] > ftop + 1
                         and not (re.fullmatch(r"\d{1,4}", w["text"]) and w["top"] >= ftop - 1)]
                if below:
                    issues.append(f"past-footer: {len(below)} words at or below the page number, "
                                  f"e.g. {below[0]['text']!r} (content overflowed the page)")
                    regions.append(_union([(w["x0"], w["top"], w["x1"], w["bottom"]) for w in below]))

            body_right = body_rights.get((round(width), round(height)))
            if body_right is not None:
                wide = [w for w in ws if w["x1"] > body_right + 36 and w["x1"] <= width + 1]
                if wide:
                    warnings.append(f"right-margin: {len(wide)} words extend > 0.5 in past the text block "
                                    f"(e.g. {wide[0]['text']!r}); table too wide?")
                    regions.append(_union([(w["x0"], w["top"], w["x1"], w["bottom"]) for w in wide]))

            report["pages"].append({"page": n, "issues": issues, "warnings": warnings, "boxes": regions})
            report["fail"] += bool(issues)
            report["warn"] += bool(warnings)
    # Every check above reads glyph boxes. A PDF with no page, or with no extractable text
    # (page images, fonts converted to outlines), gives them nothing to read: that is not a pass.
    report["document_issues"] = []
    if not report["pages"]:
        report["document_issues"].append("the PDF has no pages")
    elif not any(page_words):
        report["document_issues"].append(
            f"no text could be read from any of the {len(report['pages'])} pages (page images or outlined "
            "fonts?): the layout was not audited")
    report["fail"] += len(report["document_issues"])
    report["status"] = "FAIL" if report["fail"] else "PASS"
    return report


def rasterise(pdf_path: Path, report: dict, out_dir: Path, dpi: int) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in out_dir.glob("page-*.png"):  # evidence from an earlier round would mislead
        stale.unlink()
    written = []
    thumbs = []
    with pdfplumber.open(pdf_path) as pdf:
        for entry, page in zip(report["pages"], pdf.pages):
            thumbs.append(page.to_image(resolution=36).original.convert("RGB"))
            if not (entry["issues"] or entry["warnings"]):
                continue
            im = page.to_image(resolution=dpi)
            if entry["boxes"]:
                im.draw_rects(entry["boxes"], stroke="red", fill=(255, 0, 0, 30), stroke_width=3)
            path = out_dir / f"page-{entry['page']:03d}.png"
            im.save(path)
            written.append(str(path))
    if thumbs:
        from PIL import Image, ImageDraw
        cols = 8
        w, h = max(t.width for t in thumbs), max(t.height for t in thumbs)
        rows = -(-len(thumbs) // cols)
        sheet = Image.new("RGB", (cols * w, rows * h), "white")
        draw = ImageDraw.Draw(sheet)
        for i, (t, entry) in enumerate(zip(thumbs, report["pages"])):
            x, y = (i % cols) * w, (i // cols) * h
            sheet.paste(t, (x, y))
            colour = "red" if entry["issues"] else ("orange" if entry["warnings"] else None)
            if colour:
                draw.rectangle([x, y, x + t.width - 1, y + t.height - 1], outline=colour, width=4)
            draw.text((x + 4, y + 4), str(entry["page"]), fill="black")
        sheet_path = out_dir / "contact_sheet.png"
        sheet.save(sheet_path)
        written.append(str(sheet_path))
    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pdf", required=True, type=Path)
    ap.add_argument("--png-dir", type=Path, help="write flagged pages (red boxes) and a contact sheet here")
    ap.add_argument("--dpi", type=int, default=110)
    ap.add_argument("--json", type=Path, help="write the full report as JSON")
    args = ap.parse_args(argv)
    if not args.pdf.is_file():
        print(f"pdf_layout_audit: no such PDF: {args.pdf}", file=sys.stderr)
        return 2
    report = audit(args.pdf)
    if args.png_dir:
        report["images"] = rasterise(args.pdf, report, args.png_dir, args.dpi)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        slim = {**report, "pages": [{k: v for k, v in p.items() if k != "boxes"} for p in report["pages"]]}
        args.json.write_text(json.dumps(slim, indent=2) + "\n")

    print(f"PDF layout audit: {report['status']} ({args.pdf.name}, {len(report['pages'])} pages, "
          f"{report['fail']} failing, {report['warn']} with warnings)")
    for msg in report["document_issues"]:
        print(f"  FAIL: {msg}")
    for p in report["pages"]:
        for msg in p["issues"]:
            print(f"  FAIL p{p['page']}: {msg}")
        for msg in p["warnings"]:
            print(f"  WARN p{p['page']}: {msg}")
    if report.get("images"):
        print(f"  evidence: {Path(report['images'][-1]).parent}/ (look at the flagged pages, fix, re-render, re-run)")
    return 1 if report["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
