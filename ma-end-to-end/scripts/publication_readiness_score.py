#!/usr/bin/env python3
"""
Publication Readiness Score Calculator
=======================================

Calculates an objective 0-100% readiness score for meta-analysis manuscripts.

Components:
- PRISMA checklist completion (20%)
- GRADE assessment quality (15%)
- Supplementary materials (15%)
- Author statements (10%)
- Claim audit (15%)
- Cross-reference validation (10%)
- Figure quality (10%)
- Reference completeness (5%)

Usage:
    uv run publication_readiness_score.py --root projects/ici-nsclc
    uv run publication_readiness_score.py --root projects/ici-nsclc --verbose
    uv run publication_readiness_score.py --root projects/ici-nsclc --out 09_qa/readiness_score.md

Author: AI-assisted meta-analysis pipeline
"""

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple, Optional


def check_prisma_checklist(
    project_root: Path, analysis_type: str, *, require_subitems: bool = False
) -> Tuple[int, int, List[str]]:
    """Check PRISMA checklist completion."""
    name = "prisma_nma_checklist.md" if analysis_type == "nma" else "prisma_checklist.md"
    candidates = [project_root / directory / name for directory in ("07_manuscript", "09_qa")]
    path = next((path for path in candidates if path.is_file()), candidates[0])
    expected = {str(n) for n in range(1, 28)}
    if analysis_type == "nma":
        expected.update(f"S{n}" for n in range(1, 6))
    total = len(expected)
    if not path.is_file():
        return 0, total, [f"PRISMA checklist not found: {path}"]

    parents: dict[str, list[bool]] = {}
    identifiers = set()
    issues = []
    status_col = location_col = notes_col = None
    for line in path.read_text().splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [value.strip() for value in line.strip().strip("|").split("|")]
        normalized = [value.casefold() for value in cells]
        if "status" in normalized:
            status_col = normalized.index("status")
            location_col = next((i for i, value in enumerate(normalized) if "location" in value), None)
            notes_col = next((i for i, value in enumerate(normalized) if value in ("note", "notes", "justification")), None)
            continue
        match = re.fullmatch(r"(S?\d+)([a-z]?)", cells[0].strip("*_ "))
        if not match:
            continue
        parent, suffix = match.groups()
        identifier = parent + suffix
        if identifier in identifiers:
            issues.append(f"Duplicate checklist item {identifier}")
        identifiers.add(identifier)
        status = cells[status_col].strip().casefold() if status_col is not None and status_col < len(cells) else ""
        location = cells[location_col] if location_col is not None and location_col < len(cells) else ""
        notes = cells[notes_col] if notes_col is not None and notes_col < len(cells) else ""
        if status in {"n/a", "not applicable"}:
            complete = bool(notes) and not has_placeholder(notes)
        else:
            complete = status in {"✅", "✓", "done", "complete", "reported", "[x]"} and bool(location) and not has_placeholder(location)
        parents.setdefault(parent, []).append(complete)

    if analysis_type == "nma" and not any(item.startswith("S") for item in parents):
        expected = {str(n) for n in range(1, 33)}
    unexpected = parents.keys() - expected
    if unexpected:
        issues.append(f"Unexpected PRISMA items: {', '.join(sorted(unexpected))}")
    missing = expected - parents.keys()
    incomplete = sorted(item for item in expected & parents.keys() if not all(parents[item]))
    if missing:
        issues.append(f"Missing PRISMA items: {', '.join(sorted(missing))}")
    if incomplete:
        issues.append(f"Incomplete PRISMA items: {', '.join(incomplete)}")
    if require_subitems and analysis_type != "nma":
        subitems = {f"{item}{letter}" for item, letters in {
            10: "ab", 13: "abcdef", 16: "ab", 20: "abcd", 23: "abcd", 24: "abc",
        }.items() for letter in letters}
        if subitems - identifiers:
            issues.append(f"Missing PRISMA subitems: {', '.join(sorted(subitems - identifiers))}")
    return sum(all(parents[item]) for item in expected & parents.keys()), total, issues


def has_placeholder(text: str) -> bool:
    return bool(re.search(r"\b(?:TBD|TODO|FILL|to be completed|to be added)\b|<[^>]*(?:insert|placeholder)[^>]*>", text, re.I))


def check_grade_assessment(project_root: Path) -> Tuple[int, int, List[str]]:
    """Check GRADE assessment quality."""
    grade_path = project_root / "08_reviews" / "grade_summary.csv"

    if not grade_path.exists():
        return 0, 15, ["GRADE assessment not found"]

    issues = []
    score = 15

    with open(grade_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    if not rows:
        return 0, 15, ["GRADE CSV is empty"]

    # The rating and its justification, under any of the column names the pipeline writes:
    # init_grade_summary.py uses `certainty` / `notes`, the NMA route `quality_rating` /
    # `explanation` (the Stage 10 gate accepts the same names). Reading only the second pair
    # scored a completed template table 7/15 and a table holding "TBD" and "TODO" 15/15.
    def rating(row: dict) -> str:
        value = row.get("certainty") or row.get("quality_rating") or row.get("confidence") or ""
        return value.strip().casefold().replace("_", " ")

    def reason(row: dict) -> str:
        return (row.get("reasons") or row.get("explanation") or row.get("notes") or "").strip()

    ratings = {"high", "moderate", "low", "very low"}
    missing_quality = sum(1 for row in rows if rating(row) not in ratings)
    if missing_quality > 0:
        issues.append(f"{missing_quality} outcomes without a certainty rating (high/moderate/low/very low)")
        score -= 5

    missing_explanation = sum(1 for row in rows if not reason(row) or has_placeholder(reason(row)))
    if missing_explanation > 0:
        issues.append(f"{missing_explanation} outcomes missing downgrade explanation")
        score -= 3

    # Check for inappropriate ratings (e.g., HIGH for observational)
    for row in rows:
        if (row.get("study_design") or "").strip().casefold() == "observational" and rating(row) == "high":
            issues.append("Observational study rated HIGH (should start at LOW)")
            score -= 2
            break

    return max(0, score), 15, issues


def check_supplementary_materials(
    project_root: Path, analysis_type: str
) -> Tuple[int, int, List[str]]:
    """Check supplementary materials completeness."""
    supp_dir = project_root / "07_manuscript" / "supplementary"

    if not supp_dir.exists():
        return 0, 15, ["Supplementary materials directory not found"]

    issues = []
    score = 15

    # Required content, matched by name rather than by number: journals and manuscripts number supplementary
    # items differently, and some (risk of bias, network graph, sensitivity forest) are often main-text figures.
    # (label, filename keywords, also acceptable as a main-text figure in 07_manuscript/figures)
    required = [
        ("search strategies", ["search_strateg"], False),
        ("excluded studies", ["excluded"], False),
        ("study characteristics", ["study_characteristics", "characteristics"], False),
        ("risk of bias table", ["risk_of_bias", "rob2"], False),
        ("risk of bias figure", ["rob_summary", "rob2_traffic", "traffic_light", "rob"], True),
        ("funnel plot", ["funnel"], True),
        ("sensitivity analyses", ["sensitivity"], True),
    ]
    if analysis_type == "nma":
        required += [
            ("network geometry", ["network_geometry", "geometry"], False),
            ("league table", ["league"], True),
            ("rankings", ["ranking", "sucra", "rankogram"], True),
            ("network graph", ["network_graph", "network"], True),
        ]
    supp = [p.name.lower() for p in supp_dir.iterdir()]
    fig_dir = project_root / "07_manuscript" / "figures"
    main = [p.name.lower() for p in fig_dir.glob("*.png")] if fig_dir.is_dir() else []
    missing = [lab for lab, keys, main_ok in required
               if not any(k in n for k in keys for n in supp + (main if main_ok else []))]

    if missing:
        issues.append(
            f"Missing {len(missing)} supplementary items: {', '.join(missing[:3])}"
        )
        score -= min(len(missing) * 1, 10)

    return max(0, score), 15, issues


def check_author_statements(project_root: Path) -> Tuple[int, int, List[str]]:
    """Check author statements completeness."""
    statements_path = project_root / "07_manuscript" / "author_statements.md"

    if not statements_path.exists():
        return 0, 10, ["Author statements file not found"]

    content = statements_path.read_text()
    issues = []
    score = 10

    required_sections = [
        "Author Contributions",
        "Funding",
        "Conflicts of Interest",
        "Data Availability",
    ]

    headings = re.split(r"^#{1,6}\s+(.+?)\s*$", content, flags=re.M)
    sections = {key.casefold(): value.strip() for key, value in zip(headings[1::2], headings[2::2])}
    for section in required_sections:
        if not sections.get(section.casefold()):
            issues.append(f"Missing section: {section}")
            score -= 2.5

    # Check for boilerplate text (not filled in)
    if has_placeholder(content):
        issues.append("Contains placeholder text - needs completion")
        score -= 3

    return max(0, int(score)), 10, issues


def check_claim_audit(project_root: Path) -> Tuple[int, int, List[str]]:
    """Check claim audit results."""
    audit_path = project_root / "09_qa" / "claim_audit.md"

    if not audit_path.exists():
        return 0, 15, ["Claim audit not found - run claim_audit.py"]

    content = audit_path.read_text()
    issues = []
    score = 15

    # Read the count the audit REPORTS. Searching for "⚠️" matches the report's
    # own severity legend -- "**High**: 0 ⚠️" -- so a clean audit with zero
    # issues was losing 2 points for the word "zero" being formatted with an
    # icon. Fall back to counting markers only if no total is stated.
    m = re.search(r"Total Issues\**:?\s*\**\s*(\d+)", content, re.I)
    if m:
        overclaim_count = int(m.group(1))
    else:
        overclaim_count = content.count("WARNING") + len(
            re.findall(r"⚠️(?!\s*$)", content)
        )
        issues.append("claim audit states no total; counted markers instead")

    if overclaim_count:
        issues.append(f"{overclaim_count} potential overclaims detected")
        score -= min(overclaim_count * 2, 10)

    # An explicit mismatch section, not the word appearing anywhere in prose
    # (the report's own "Best Practices" section discusses inconsistency).
    # No \b before MISMATCH: the audit's issue types are HETEROGENEITY_MISMATCH, P_VALUE_MISMATCH
    # and NUMERIC_MISMATCH, and "_" is a word character, so "\bMISMATCH" matched none of them.
    if re.search(r"^.*MISMATCH\b", content, re.M) or re.search(
        r"^#+.*inconsisten", content, re.M | re.I
    ):
        issues.append("Evidence-claim inconsistencies detected")
        score -= 5

    return max(0, score), 15, issues


def check_crossreference_validation(project_root: Path) -> Tuple[int, int, List[str]]:
    """Check cross-reference validation."""
    crossref_path = project_root / "09_qa" / "crossref_report.md"

    if not crossref_path.exists():
        return 0, 10, ["Cross-reference validation not found - run crossref_check.py"]

    # Read the sections crossref_check.py writes ("## Unreferenced Figures", "## Undefined
    # Quarto Citations ...", "## Warnings"), each a list that is "- None" when clean. The old
    # check searched for the words "orphaned", "missing" and "not found", none of which that
    # report uses for a finding, so a report full of findings scored 10/10.
    sections: dict[str, list[str]] = {}
    current = None
    for line in crossref_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            current = line[3:].strip().casefold()
            sections[current] = []
        elif current is not None and line.strip().startswith("- ") and line.strip() != "- None":
            sections[current].append(line.strip()[2:])
    found = lambda word: [item for name, items in sections.items() if name.startswith(word) for item in items]  # noqa: E731
    if not any(name.startswith(("unreferenced", "undefined")) for name in sections):
        return 0, 10, ["Cross-reference report has no result sections - rerun crossref_check.py"]

    issues = []
    score = 10
    unreferenced, undefined, warnings = found("unreferenced"), found("undefined"), found("warnings")
    if unreferenced:
        issues.append(f"{len(unreferenced)} figures/tables/labels never referenced: {', '.join(unreferenced[:3])}")
        score -= 5
    if undefined:
        issues.append(f"{len(undefined)} citations of a figure/table that is not defined: {', '.join(undefined[:3])}")
        score -= 5
    if warnings:
        issues.append(f"Cross-reference check was incomplete: {'; '.join(warnings[:3])}")
        score -= 5

    return max(0, score), 10, issues


def png_dpi(path: Path) -> Optional[int]:
    """Resolution a PNG declares in its pHYs chunk, or None if it declares none.

    A PNG with no pHYs chunk is rendered at the viewer's default, conventionally
    72 dpi, however many pixels it contains. Journals that check resolution read
    this chunk, so "2400 pixels wide" is not the same as "300 dpi".
    """
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    offset = 8
    while offset + 8 <= len(data):
        length = int.from_bytes(data[offset : offset + 4], "big")
        chunk = data[offset + 4 : offset + 8]
        if chunk == b"pHYs" and offset + 17 <= len(data):
            px_per_unit = int.from_bytes(data[offset + 8 : offset + 12], "big")
            unit = data[offset + 16]
            if unit != 1:  # not metres; resolution is a ratio only
                return None
            return round(px_per_unit * 0.0254)
        if chunk == b"IDAT":
            return None  # pHYs must precede IDAT
        offset += 12 + length
    return None


def check_figure_quality(project_root: Path) -> Tuple[int, int, List[str]]:
    """Check figure quality (DPI, labels)."""
    figures_dir = project_root / "06_analysis" / "figures"

    if not figures_dir.exists():
        return 0, 10, ["Figures directory not found"]

    issues = []
    score = 10

    png_files = list(figures_dir.glob("*.png"))
    if not png_files:
        return 0, 10, ["No PNG figures found"]

    # Check for common naming patterns indicating panel labels
    multi_panel_files = [
        f
        for f in png_files
        if any(x in f.name.lower() for x in ["combined", "multi", "panel", "composite"])
    ]

    if multi_panel_files:
        # Assume multi-panel figures need labels (can't check DPI without image library)
        issues.append(
            f"{len(multi_panel_files)} multi-panel figures - verify A/B/C labels present"
        )
        score -= 2

    # Read the declared resolution instead of guessing from file size. File size
    # is not a DPI proxy and in practice points the wrong way: R's png(res=300)
    # writes no pHYs chunk at all (so the file declares 72 dpi) while producing a
    # LARGER file than ragg::agg_png, which does declare 300.
    undeclared = [f for f in png_files if png_dpi(f) is None]
    low_dpi = [f for f in png_files if (d := png_dpi(f)) is not None and d < 300]

    if undeclared:
        issues.append(
            f"{len(undeclared)} figures declare no resolution (no pHYs chunk) - "
            "re-render with ragg::agg_png(res=300), png(type='cairo', res=300) "
            "or ggsave(dpi=300)"
        )
        score -= 3
    if low_dpi:
        issues.append(
            f"{len(low_dpi)} figures below 300 DPI "
            f"(lowest {min(png_dpi(f) for f in low_dpi)})"
        )
        score -= 3

    return max(0, score), 10, issues


def check_reference_completeness(project_root: Path) -> Tuple[int, int, List[str]]:
    """Check reference completeness (DOI coverage)."""
    bib_path = project_root / "07_manuscript" / "references.bib"

    if not bib_path.exists():
        return 0, 5, ["References file not found"]

    content = bib_path.read_text()
    issues = []
    score = 5

    # Count entries
    entries = len(re.findall(r"@\w+\{", content))
    if entries == 0:
        return 0, 5, ["No references found in BibTeX"]

    # Count DOIs
    dois = len(re.findall(r"doi\s*=", content, re.IGNORECASE))
    coverage = dois / entries if entries > 0 else 0

    if coverage < 0.9:
        issues.append(f"DOI coverage {coverage * 100:.0f}% (target ≥90%)")
        score -= 3

    return max(0, score), 5, issues


def detect_analysis_type(project_root: Path) -> str:
    """Detect if project is NMA or pairwise."""
    pico_path = project_root / "01_protocol" / "pico.yaml"

    if pico_path.exists():
        content = pico_path.read_text()
        # Flat form ("analysis_type: nma") or the two-stage form written at Stage 03b:
        #   analysis_type:
        #     preliminary: nma_candidate
        #     confirmed: nma
        # A preliminary nma_candidate alone is not enough: it may be confirmed as pairwise.
        if re.search(r"^\s*analysis_type:\s*nma\b", content, re.MULTILINE):
            return "nma"
        if re.search(r"^\s+(confirmed|final):\s*['\"]?nma\b", content, re.MULTILINE):
            return "nma"
        if re.search(r"^\s+(confirmed|final):\s*['\"]?pairwise\b", content, re.MULTILINE):
            return "pairwise"

    # Fallback: NMA-specific outputs (template scripts or nmakit run)
    analysis = project_root / "06_analysis"
    if (analysis / "nma_04_models.R").exists() or (analysis / "nmakit" / "summary.json").exists():
        return "nma"

    return "pairwise"


def calculate_readiness_score(project_root: Path, verbose: bool = False) -> Dict:
    """Calculate overall publication readiness score."""

    analysis_type = detect_analysis_type(project_root)

    results = {
        "analysis_type": analysis_type,
        "components": {},
        "total_score": 0,
        "total_possible": 0,
        "grade": "",
        "all_issues": [],
    }

    # Run all checks
    checks = [
        ("PRISMA checklist", check_prisma_checklist, [project_root, analysis_type]),
        ("GRADE assessment", check_grade_assessment, [project_root]),
        (
            "Supplementary materials",
            check_supplementary_materials,
            [project_root, analysis_type],
        ),
        ("Author statements", check_author_statements, [project_root]),
        ("Claim audit", check_claim_audit, [project_root]),
        ("Cross-reference validation", check_crossreference_validation, [project_root]),
        ("Figure quality", check_figure_quality, [project_root]),
        ("Reference completeness", check_reference_completeness, [project_root]),
    ]

    for name, check_func, args in checks:
        score, max_score, issues = check_func(*args)
        results["components"][name] = {
            "score": score,
            "max_score": max_score,
            "percentage": (score / max_score * 100) if max_score > 0 else 0,
            "issues": issues,
        }
        results["total_score"] += score
        # The denominator is the sum of what the components can actually award.
        # It was hardcoded to 100 while the components total 112, so a perfect
        # project reported "112/100 (112%)" -- a score above its own maximum.
        results["total_possible"] += max_score
        results["all_issues"].extend(issues)

    # Assign grade
    percentage = (results["total_score"] / results["total_possible"]) * 100
    if percentage >= 95:
        results["grade"] = "High checklist coverage — submission gate required"
    elif percentage >= 85:
        results["grade"] = "Almost Ready ⚠️"
    elif percentage >= 70:
        results["grade"] = "Needs Work 🔧"
    else:
        results["grade"] = "Major Gaps ❌"

    return results


def format_report(results: Dict, verbose: bool = False) -> str:
    """Format results as markdown report."""

    lines = [
        "# Publication Readiness Score",
        "",
        f"**Analysis Type**: {results['analysis_type'].upper()}",
        f"**Overall Score**: {results['total_score']}/{results['total_possible']} ({results['total_score'] / results['total_possible'] * 100:.0f}%)",
        f"**Grade**: {results['grade']}",
        "",
        "---",
        "",
        "## Component Scores",
        "",
    ]

    for component, data in results["components"].items():
        status = (
            "✅"
            if data["percentage"] >= 90
            else "⚠️"
            if data["percentage"] >= 70
            else "❌"
        )
        lines.append(
            f"### {status} {component}: {data['score']}/{data['max_score']} ({data['percentage']:.0f}%)"
        )

        if data["issues"]:
            lines.append("")
            lines.append("**Issues**:")
            for issue in data["issues"]:
                lines.append(f"- {issue}")
        lines.append("")

    # Priority actions
    lines.extend(["---", "", "## 🎯 Next Steps (Priority Order)", ""])

    # Sort components by percentage (lowest first)
    sorted_components = sorted(
        results["components"].items(), key=lambda x: x[1]["percentage"]
    )

    priority_count = 0
    for component, data in sorted_components:
        if data["percentage"] < 90 and data["issues"]:
            priority_count += 1
            lines.append(
                f"{priority_count}. **Fix {component}** ({data['percentage']:.0f}%)"
            )
            for issue in data["issues"][:2]:  # Top 2 issues
                lines.append(f"   - {issue}")
            lines.append("")

    if not priority_count:
        lines.append("Checklist scoring complete. Run the Stage 10 submission gate.")

    # Interpretation guide
    lines.extend(
        [
            "---",
            "",
            "## 📊 Interpretation",
            "",
            "- **≥95%**: High checklist coverage. Run the Stage 10 submission gate.",
            "- **85-94%**: Almost ready - address flagged issues (1-2 days)",
            "- **70-84%**: Needs work - systematic improvements needed (3-5 days)",
            "- **<70%**: Major gaps - review pipeline completion",
            "",
        ]
    )

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Calculate publication readiness score (0-100%)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  uv run publication_readiness_score.py --root projects/ici-nsclc
  uv run publication_readiness_score.py --root projects/ici-nsclc --verbose
  uv run publication_readiness_score.py --root projects/ici-nsclc --out 09_qa/readiness.md
        """,
    )

    parser.add_argument("--root", required=True, help="Project root directory")
    parser.add_argument("--out", help="Output markdown file (default: stdout)")
    parser.add_argument(
        "--verbose", action="store_true", help="Show detailed diagnostics"
    )
    parser.add_argument("--json", help="Also output JSON results to this file")

    args = parser.parse_args()

    project_root = Path(args.root)
    if not project_root.exists():
        print(f"Error: Project root not found: {project_root}", file=sys.stderr)
        sys.exit(1)

    # Calculate score
    results = calculate_readiness_score(project_root, args.verbose)

    # Format report
    report = format_report(results, args.verbose)

    # Output
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report)
        print(f"✅ Readiness report written to: {out_path}")
    else:
        print(report)

    # JSON output
    if args.json:
        json_path = Path(args.json)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        with open(json_path, "w") as f:
            json.dump(results, f, indent=2)
        print(f"✅ JSON results written to: {json_path}")

    # Exit code based on score
    percentage = (results["total_score"] / results["total_possible"]) * 100
    if percentage < 70:
        sys.exit(1)  # Major gaps


if __name__ == "__main__":
    main()
