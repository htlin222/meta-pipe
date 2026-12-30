#!/usr/bin/env python3
"""SHA-256 manifest of the artifacts a reader would need to reproduce a review.

Two things this script used to get wrong, both of which defeat its purpose:

* It hashed only `06_analysis/figures` and `06_analysis/tables`. A figure's
  checksum proves the PNG has not changed; it says nothing about whether the
  numbers behind it did. The extraction database, the analysis scripts, the
  search strings and the rendered manuscript are what a reproducibility audit
  actually needs, and they are included here.
* It keyed the manifest by ABSOLUTE path, so a manifest generated on one
  machine could not be verified on another. Keys are now relative to the
  project root.

Verify a manifest later with:
    uv run ma-end-to-end/scripts/hash_artifacts.py --root <project> --verify <manifest>

Usage:
    uv run ma-end-to-end/scripts/hash_artifacts.py --root projects/<name> [--out PATH]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

# group -> (subdirectory, glob). Order is the order a reader would check them.
GROUPS: list[tuple[str, str, str]] = [
    ("project", ".", ".ma_meta.json"),
    ("project", ".", "TOPIC.txt"),
    ("ai_provenance", "00_overview", "ai_use_log.jsonl"),
    ("protocol", "01_protocol", "*.*"),
    ("search", "02_search", "round-*/*.*"),
    ("screening", "03_screening", "**/*.csv"),
    ("screening", "03_screening", "**/*.bib"),
    ("screening", "03_screening", "**/*.md"),
    ("fulltext", "04_fulltext", "**/*.csv"),
    ("extraction", "05_extraction", "**/*.csv"),
    ("extraction", "05_extraction", "**/*.sqlite"),
    ("extraction", "05_extraction", "**/*.md"),
    ("extraction", "05_extraction", "**/*.jsonl"),
    # timepoints/timepoint_summary.json is what the methods gate reads; a data dictionary is YAML/JSON
    ("extraction", "05_extraction", "**/*.json"),
    ("extraction", "05_extraction", "**/*.yaml"),
    ("extraction", "05_extraction", "**/*.yml"),
    ("analysis", "06_analysis", "*.R"),
    ("analysis", "06_analysis", "*.sh"),
    ("analysis", "06_analysis", "*.csv"),
    ("analysis", "06_analysis", "*.rds"),
    ("analysis", "06_analysis", "*.txt"),
    ("analysis", "06_analysis", "*.md"),
    # Inputs and scripts that are not R or CSV (prisma_spec.yaml holds the PRISMA flow counts).
    # They were left out, so they could change after the review was recorded with the same digest.
    ("analysis", "06_analysis", "*.yaml"),
    ("analysis", "06_analysis", "*.yml"),
    ("analysis", "06_analysis", "*.json"),
    ("analysis", "06_analysis", "*.py"),
    ("analysis", "06_analysis", "*.Rmd"),
    ("analysis", "06_analysis", "*.qmd"),
    ("analysis", "06_analysis", "renv.lock"),
    ("analysis", "06_analysis", ".Rprofile"),
    ("analysis", "06_analysis/renv", "activate.R"),
    ("analysis", "06_analysis/manuscript_snippets", "*.md"),
    # nmakit writes the tables and figures an NMA manuscript reports (effects_vs_reference.csv,
    # league table, forest...), not only summary.json: a changed estimate must change the digest (#84).
    ("analysis", "06_analysis/nmakit", "**/*.*"),
    ("analysis", "06_analysis/tables", "**/*.*"),
    ("analysis", "06_analysis/figures", "**/*.*"),
    ("manuscript", "07_manuscript", "*.qmd"),
    ("manuscript", "07_manuscript", "*.md"),
    ("manuscript", "07_manuscript", "*.bib"),
    ("manuscript", "07_manuscript", "*.csl"),
    ("manuscript", "07_manuscript", "*.csv"),
    ("manuscript", "07_manuscript", "*.py"),
    ("manuscript", "07_manuscript", "*.yml"),
    ("manuscript", "07_manuscript", "_generated/*.md"),
    ("manuscript", "07_manuscript", "figures/**/*.*"),
    ("manuscript", "07_manuscript", "tables/**/*.*"),
    ("manuscript", "07_manuscript", "supplement/**/*.*"),
    ("manuscript", "07_manuscript", "supplementary/**/*.*"),
    ("rendered", "07_manuscript", "index_files/**/*.*"),
    ("rendered", "07_manuscript", "_manuscript/**/*.*"),
    ("rendered", "07_manuscript", "index.docx"),
    ("rendered", "07_manuscript", "index.html"),
    ("rendered", "07_manuscript", "index.pdf"),
    ("rendered", "07_manuscript", "index.tex"),
    ("rendered", "07_manuscript", "manuscript.docx"),
    ("rendered", "07_manuscript", "manuscript.html"),
    ("rendered", "07_manuscript", "manuscript.pdf"),
    ("rendered", "07_manuscript", "manuscript.tex"),
    ("certainty", "08_reviews", "*.csv"),
    ("certainty", "08_reviews", "*.md"),
    ("certainty", "08_reviews", "*.json"),  # analysis_stats.json: the numbers the GRADE suggestions used
    ("qa", "09_qa", "*_audit.md"),
    ("qa", "09_qa", "*_check.md"),
    ("qa", "09_qa", "*_checklist.md"),
    ("qa", "09_qa", "*_report.md"),
    ("qa", "09_qa", "figure_qc_round*.json"),
    ("qa", "09_qa", "figure_review_round*.md"),
    ("qa", "09_qa", "submission_review.json"),
    ("qa", "09_qa", "render_validation.json"),
]
EXCLUDED = {"09_qa/final_qa_report.md"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build(root: Path) -> dict:
    groups: dict[str, dict[str, str]] = {}
    for group, subdir, pattern in GROUPS:
        base = root / subdir
        if not base.exists():
            continue
        for p in sorted(base.glob(pattern)):
            relative = p.relative_to(root).as_posix()
            if (relative in EXCLUDED or not p.is_file()
                    or re.fullmatch(r"metapipe_api_keys(?: \(\d+\))?\.(?:csv|zip)", p.name, re.I)):
                continue
            if p.name.startswith(".") and relative not in {".ma_meta.json", "06_analysis/.Rprofile"}:
                continue
            if any(part.startswith(".") for part in p.relative_to(root).parts[:-1]):
                continue  # hidden folders hold scratch files (nmakit/.cache, figures/.preview)
            if not p.resolve().is_relative_to(root.resolve()):
                raise ValueError(f"Artifact points outside the project: {relative}")
            groups.setdefault(group, {})[relative] = sha256(p)
    total = sum(len(v) for v in groups.values())
    return {
        "project": root.name,
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "algorithm": "sha256",
        "paths_relative_to": "project root",
        "file_count": total,
        "group_counts": {k: len(v) for k, v in sorted(groups.items())},
        "files": {k: v for k, v in sorted(groups.items())},
    }


def review_digest(manifest: dict) -> str:
    """Fingerprint the files a human reviews, independently of QA reports."""
    reviewable = {group: files for group, files in manifest["files"].items() if group != "qa"}
    return hashlib.sha256(json.dumps(reviewable, sort_keys=True).encode()).hexdigest()


def render_digest(manifest: dict) -> str:
    groups = {key: manifest["files"].get(key, {}) for key in ("manuscript", "rendered")}
    return hashlib.sha256(json.dumps(groups, sort_keys=True).encode()).hexdigest()


def verification_issues(root: Path, manifest_path: Path) -> list[str]:
    try:
        data = json.loads(manifest_path.read_text())
        expected = data["files"]
        if data.get("algorithm") != "sha256" or not isinstance(expected, dict) or not expected:
            raise ValueError("expected nonempty SHA-256 file groups")
        for group, files in expected.items():
            if not isinstance(files, dict) or not files:
                raise ValueError(f"expected nonempty file map in {group}")
        size = sum(len(files) for files in expected.values())
        if data.get("file_count") != size:
            raise ValueError("file count does not match inventory")
        actual = build(root)["files"]
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        return [f"Artifact manifest invalid: {exc}"]

    issues = []
    for group in sorted(expected.keys() | actual.keys()):
        old, new = expected.get(group, {}), actual.get(group, {})
        issues.extend(f"Missing artifact: {path}" for path in sorted(old.keys() - new.keys()))
        issues.extend(f"Unrecorded artifact: {path}" for path in sorted(new.keys() - old.keys()))
        issues.extend(f"Changed artifact: {path}" for path in sorted(old.keys() & new.keys()) if old[path] != new[path])
    return issues


def verify(root: Path, manifest_path: Path) -> int:
    issues = verification_issues(root, manifest_path)
    for issue in issues[:20]:
        print(issue)
    print(f"{len(issues)} manifest verification issues")
    return int(bool(issues))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=".", help="Project root")
    ap.add_argument(
        "--out",
        default="09_qa/artifact_hashes.json",
        help="Output path, relative to --root",
    )
    ap.add_argument(
        "--verify",
        default=None,
        help="Verify an existing manifest instead of writing one",
    )
    ap.add_argument("--review-digest", action="store_true", help="Print the current review input fingerprint")
    ap.add_argument("--render-digest", action="store_true", help="Print the manuscript and render fingerprint")
    args = ap.parse_args()

    root = Path(args.root).resolve()
    if args.verify:
        raise SystemExit(verify(root, Path(args.verify).resolve()))

    data = build(root)
    if not data["file_count"]:
        raise SystemExit("No project artifacts to fingerprint")
    if args.review_digest:
        print(review_digest(data))
        return
    if args.render_digest:
        print(render_digest(data))
        return
    out_path = (root / args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2) + "\n")
    print(f"{data['file_count']} artifacts hashed -> {out_path.relative_to(root)}")
    for k, n in data["group_counts"].items():
        print(f"  {k:20s} {n:4d}")


if __name__ == "__main__":
    main()
