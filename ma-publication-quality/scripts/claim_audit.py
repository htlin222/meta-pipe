#!/usr/bin/env python3
"""
Enhanced Claim Audit Script
============================

Compares claims in Abstract vs Results AND detects overclaims.

Features:
1. Numeric consistency (Abstract vs Results)
2. Overclaim detection (strength of language vs evidence)
3. Confidence level appropriateness (p-values vs claims)
4. Limitation acknowledgment check
5. GRADE-claim consistency

Overclaim Patterns:
- "strong evidence" when p=0.04 (borderline significance)
- "robust findings" when GRADE=LOW
- "conclusively demonstrated" when I²>75% (high heterogeneity)
- "minimal heterogeneity" when I²>50%
- Causal language for observational studies

Exit status: 0 = no CRITICAL or HIGH issue; 1 = at least one (the report is still written).

Author: AI-assisted meta-analysis pipeline
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Dict, List, Tuple


# Regex patterns
NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?%?\b")
# Written as plain text or as Markdown/Quarto/LaTeX: p = 0.04, *p* = 0.04, $p$ < .001;
# I²=82%, I² = 82.5%, *I*^2^ = 82%, $I^2$ = 82\%. The old patterns took only "p=0.04" and
# "I²=82%" (an integer, and the check then searched for that exact spelling), so a value
# written any other way was never compared with the words around it.
P_VALUE_RE = re.compile(r"(?<![A-Za-z])p[*_$]*\s*[=<>]\s*(0?\.\d+)", re.IGNORECASE)
I_SQUARED_RE = re.compile(
    r"(?<![A-Za-z])I[*_$]*\s*(?:²|\^?\{?2\}?\^?|<sup>2</sup>)[*_$]*\s*(?:=|of|was|:)\s*(\d+(?:\.\d+)?)\s*\\?%",
    re.IGNORECASE,
)


# Overclaim patterns (pattern, severity, explanation)
OVERCLAIM_PATTERNS = [
    # Strength claims
    (r"\b(strong|robust|compelling|conclusive|definitive)\s+(evidence|proof|demonstration)",
     "HIGH",
     "Use 'significant' or 'consistent' instead of 'strong/robust/conclusive'"),

    (r"\b(clearly|obviously|definitively|unequivocally)\s+(show|demonstrate|prove)",
     "HIGH",
     "Avoid absolute language - use 'suggest' or 'indicate'"),

    (r"\bprove[sd]?\b",
     "CRITICAL",
     "Meta-analyses do not 'prove' - use 'suggest' or 'support'"),

    # Causality overclaims (exclude standard hyphenated clinical terms like 'all-cause mortality')
    (r"(?<!all-)(?<!non-)\b(cause[sd]?|led to|resulted in)\b",
     "MODERATE",
     "Use 'associated with' unless RCT evidence supports causality"),

    # Heterogeneity minimization
    (r"\b(minimal|low|negligible)\s+(heterogeneity|inconsistency)",
     "MODERATE",
     "Verify I² - 'minimal' only if I²<25%"),

    (r"\b(high|substantial)\s+(consistency|agreement)",
     "MODERATE",
     "Check I² - 'high consistency' only if I²<50%"),

    # Generalizability overclaims
    (r"\b(all|every|any)\s+(patient|population|setting)",
     "MODERATE",
     "Overgeneralization - acknowledge study limitations"),

    # Certainty overclaims
    (r"\b(certainly|undoubtedly|without question|beyond doubt)",
     "HIGH",
     "Overconfident language - science is always provisional"),

    # Effect size exaggeration
    (r"\b(dramatic|profound|remarkable|striking)\s+(effect|benefit|improvement)",
     "MODERATE",
     "Quantify effect size objectively (e.g., 'RR 2.5') rather than subjective adjectives"),

    # Missing limitations
    (r"\bno\s+(limitation|weakness|concern)",
     "MODERATE",
     "Every meta-analysis has limitations - acknowledge them"),
]


# Words that do not fit a certainty rating (a wording heuristic of this pipeline),
# by number of filled circles: 1 = very low, 2 = low, 3 = moderate.
GRADE_INCONSISTENT = {
    1: ["strong", "robust", "conclusive", "clear"],
    2: ["strong", "robust", "conclusive"],
    3: ["conclusive", "definitive"],
}
GRADE_LABEL = {1: "very low", 2: "low", 3: "moderate"}
# A rating is written as symbols or in words. Symbols: filled ⊕ then empty circles in
# any of the glyphs in use (⊖ ⊝ ◯ ○ ⭘ O). Only ⊕ followed by ⊖ was read, so "⊕⊕◯◯" and
# "low-certainty evidence" were never compared with the words around them.
GRADE_SYMBOL_RE = re.compile(r"(⊕{1,4})[⊖⊝◯○⭘O]{0,3}")
_LEVEL = r"(very[ -]low|(?<!very )(?<!very-)low|moderate)"
_NOUN = r"(?:certainty|quality|confidence)"
GRADE_WORD_RE = re.compile(
    rf"\b{_LEVEL}(?:\s+|-)(?:GRADE\s+)?{_NOUN}\b"
    rf"|\b{_NOUN}(?:\s+(?:of|in)(?:\s+the)?\s+(?:evidence|estimates?))?"
    rf"(?:\s+(?:was|is|were|are|as|rated|judged|graded|assessed|of|to\s+be)|\s*[:(])+\s*{_LEVEL}\b"
    rf"|\bGRADE(?:\s+(?:rating|certainty|assessment))?(?:\s+(?:was|is)|\s*[:(])\s*{_LEVEL}\b",
    re.IGNORECASE,
)


def find_grade_ratings(text: str) -> List[Tuple[int, int, str]]:
    """Certainty ratings below high in `text`: (position, level 1-3, text as written)."""
    found = []
    for m in GRADE_SYMBOL_RE.finditer(text):
        if len(m.group(1)) < 4:
            found.append((m.start(), len(m.group(1)), m.group()))
    for m in GRADE_WORD_RE.finditer(text):
        word = next(g for g in m.groups() if g).lower().replace("-", " ")
        level = {"very low": 1, "low": 2, "moderate": 3}[word]
        found.append((m.start(), level, m.group()))
    return sorted(found)


def extract_numbers(text: str) -> set[str]:
    """Extract numeric tokens from text."""
    return set(NUMBER_RE.findall(text))


def extract_p_values(text: str) -> List[Tuple[str, float]]:
    """Extract p-values as (text as written, value)."""
    return [(m.group(), float(m.group(1))) for m in P_VALUE_RE.finditer(text)]


def extract_i_squared(text: str) -> List[Tuple[str, float]]:
    """Extract I² values as (text as written, percent)."""
    return [(m.group(), float(m.group(1))) for m in I_SQUARED_RE.finditer(text)]


def check_overclaims(text: str, context: str = "") -> List[Dict]:
    """Check for overclaim patterns."""
    issues = []

    for pattern, severity, explanation in OVERCLAIM_PATTERNS:
        matches = re.finditer(pattern, text, re.IGNORECASE)

        for match in matches:
            # Extract surrounding context (50 chars before/after)
            start = max(0, match.start() - 50)
            end = min(len(text), match.end() + 50)
            snippet = text[start:end].replace("\n", " ")

            issues.append({
                "type": "OVERCLAIM",
                "severity": severity,
                "pattern": match.group(),
                "location": context,
                "snippet": f"...{snippet}...",
                "explanation": explanation
            })

    return issues


def check_p_value_claims(text: str, p_values: List[Tuple[str, float]] | None = None) -> List[Dict]:
    """Check if claim strength matches p-value magnitude (every borderline p-value in `text`)."""
    issues = []
    strong_patterns = r"\b(strong|robust|compelling|conclusive)\b"

    for match in P_VALUE_RE.finditer(text):
        pv_str, pv_val = match.group(), float(match.group(1))
        if not 0.01 < pv_val < 0.05:
            continue
        # Check surrounding 200 characters
        context = text[max(0, match.start() - 200):min(len(text), match.end() + 200)]
        if re.search(strong_patterns, context, re.IGNORECASE):
            issues.append({
                "type": "P_VALUE_MISMATCH",
                "severity": "MODERATE",
                "pattern": f"Borderline significance ({pv_str}) with strong claim",
                "location": "Results/Abstract",
                "snippet": context.replace("\n", " "),
                "explanation": f"p={pv_val:.3f} is borderline - use 'significant' not 'strong evidence'"
            })

    return issues


def check_heterogeneity_claims(text: str, i_squared_values: List[Tuple[str, float]] | None = None) -> List[Dict]:
    """Check if heterogeneity descriptions match the I² values in `text`."""
    issues = []

    for match in I_SQUARED_RE.finditer(text):
        i2_val = float(match.group(1))
        context = text[max(0, match.start() - 100):min(len(text), match.end() + 100)]

        # Check for inconsistent descriptions
        if i2_val >= 75:  # High heterogeneity
            if re.search(r"\b(low|minimal|negligible)\s+(heterogeneity|inconsistency)", context, re.IGNORECASE):
                issues.append({
                    "type": "HETEROGENEITY_MISMATCH",
                    "severity": "HIGH",
                    "pattern": f"I²={i2_val:g}% described as 'low heterogeneity'",
                    "location": "Results",
                    "snippet": context.replace("\n", " "),
                    "explanation": f"I²={i2_val:g}% is HIGH heterogeneity (≥75%) - acknowledge substantial inconsistency"
                })

        elif i2_val >= 50:  # Moderate heterogeneity
            if re.search(r"\b(low|minimal|negligible|high consistency)\s+", context, re.IGNORECASE):
                issues.append({
                    "type": "HETEROGENEITY_MISMATCH",
                    "severity": "MODERATE",
                    "pattern": f"I²={i2_val:g}% described inaccurately",
                    "location": "Results",
                    "snippet": context.replace("\n", " "),
                    "explanation": f"I²={i2_val:g}% is MODERATE heterogeneity (50-75%) - describe accurately"
                })

    return issues


def check_grade_consistency(abstract: str, results: str, discussion: str = "") -> List[Dict]:
    """Check if claim language matches GRADE ratings (symbols or words), section by section."""
    issues = []
    seen = set()

    for location, text in (("Abstract", abstract), ("Results", results), ("Discussion", discussion)):
        for pos, level, written in find_grade_ratings(text):
            # incompatible language within 200 characters of the rating
            context = text[max(0, pos - 200):min(len(text), pos + 200)]
            for term in GRADE_INCONSISTENT[level]:
                found = re.search(rf"\b{term}\b", context, re.IGNORECASE)
                if not found:
                    continue
                key = (location, level, term, max(0, pos - 200) + found.start())
                if key in seen:      # one word next to "low certainty (⊕⊕◯◯)" is one issue
                    continue
                seen.add(key)
                issues.append({
                    "type": "GRADE_INCONSISTENCY",
                    "severity": "HIGH",
                    "pattern": f"{written} with '{term}' language",
                    "location": location,
                    "snippet": context.replace("\n", " "),
                    "explanation": f"{GRADE_LABEL[level]} certainty incompatible with '{term}' - use modest language"
                })

    return issues


def check_limitations_acknowledged(discussion: str) -> List[Dict]:
    """Check if limitations are acknowledged."""
    issues = []

    if not discussion:
        return issues

    # Look for limitations section. A "## Limitations" heading owns everything up to the
    # next heading (bullets and paragraphs included); otherwise fall back to the first
    # paragraph that mentions limitations. The old regex alone stopped at the first blank
    # line, so a headed, bulleted section was measured as just its heading ("1 words").
    limitations_section = re.search(
        r"^#{1,6}[^\n]*\blimitations?\b[^\n]*\n(.*?)(?=^#{1,6} |\Z)",
        discussion,
        re.IGNORECASE | re.DOTALL | re.MULTILINE,
    ) or re.search(
        r"(limitation|weakness|concern)s?\b.*?(?=\n\n|\n#|$)",
        discussion,
        re.IGNORECASE | re.DOTALL
    )

    if not limitations_section:
        issues.append({
            "type": "MISSING_LIMITATIONS",
            "severity": "MODERATE",
            "pattern": "No limitations section found",
            "location": "Discussion",
            "snippet": "",
            "explanation": "Every meta-analysis should acknowledge limitations (heterogeneity, publication bias, study quality)"
        })
    else:
        # Check if limitations are substantial (>50 words)
        lim_text = limitations_section.group()
        word_count = len(lim_text.split())

        if word_count < 50:
            issues.append({
                "type": "SUPERFICIAL_LIMITATIONS",
                "severity": "LOW",
                "pattern": f"Limitations section only {word_count} words",
                "location": "Discussion",
                "snippet": lim_text[:200],
                "explanation": "Limitations section seems superficial - provide substantive discussion"
            })

    return issues


def generate_audit_report(abstract_path: Path, results_path: Path,
                          discussion_path: Path = None) -> Dict:
    """Generate comprehensive claim audit report."""

    abstract_text = abstract_path.read_text()
    results_text = results_path.read_text()
    discussion_text = discussion_path.read_text() if discussion_path and discussion_path.exists() else ""

    # Original numeric consistency check
    abstract_numbers = extract_numbers(abstract_text)
    results_numbers = extract_numbers(results_text)
    missing_numbers = sorted(abstract_numbers - results_numbers)

    # Extract statistical values
    p_values = extract_p_values(results_text)
    i_squared = extract_i_squared(results_text)

    # Run all overclaim checks
    all_issues = []

    # A number the abstract reports and the Results do not is an issue, not a footnote: it
    # was listed under "Numeric Consistency" while the summary said "Total Issues: 0" and
    # "No overclaims detected", and the readiness score reads the total.
    if missing_numbers:
        all_issues.append({
            "type": "NUMERIC_MISMATCH",
            "severity": "HIGH",
            "pattern": ", ".join(missing_numbers[:12]) + (" ..." if len(missing_numbers) > 12 else ""),
            "location": "Abstract",
            "snippet": f"{len(missing_numbers)} number(s) in the Abstract do not appear in the Results",
            "explanation": "Every number in the Abstract must appear in the Results - correct whichever is wrong"
        })

    # Check each section for overclaims
    all_issues.extend(check_overclaims(abstract_text, "Abstract"))
    all_issues.extend(check_overclaims(results_text, "Results"))
    all_issues.extend(check_overclaims(discussion_text, "Discussion"))

    # Statistical claim checks
    all_issues.extend(check_p_value_claims(abstract_text + results_text, p_values))
    all_issues.extend(check_heterogeneity_claims(results_text, i_squared))

    # GRADE consistency
    all_issues.extend(check_grade_consistency(abstract_text, results_text, discussion_text))

    # Limitations check
    all_issues.extend(check_limitations_acknowledged(discussion_text))

    # Sort by severity
    severity_order = {"CRITICAL": 0, "HIGH": 1, "MODERATE": 2, "LOW": 3}
    all_issues.sort(key=lambda x: severity_order.get(x["severity"], 99))

    return {
        "numeric_consistency": {
            "abstract_numbers": len(abstract_numbers),
            "results_numbers": len(results_numbers),
            "missing": missing_numbers
        },
        "statistical_values": {
            "p_values": len(p_values),
            "i_squared": len(i_squared)
        },
        "overclaim_issues": all_issues,
        "total_issues": len(all_issues),
        "critical_count": sum(1 for i in all_issues if i["severity"] == "CRITICAL"),
        "high_count": sum(1 for i in all_issues if i["severity"] == "HIGH"),
        "moderate_count": sum(1 for i in all_issues if i["severity"] == "MODERATE")
    }


def format_audit_report(results: Dict) -> str:
    """Format audit results as markdown."""

    lines = [
        "# Enhanced Claim Audit Report",
        "",
        "## Summary",
        "",
        f"- **Total Issues**: {results['total_issues']}",
        f"- **Critical**: {results['critical_count']} 🔴",
        f"- **High**: {results['high_count']} ⚠️",
        f"- **Moderate**: {results['moderate_count']} ℹ️",
        "",
        "---",
        "",
        "## Numeric Consistency (Abstract vs Results)",
        "",
        f"- Abstract numbers: {results['numeric_consistency']['abstract_numbers']}",
        f"- Results numbers: {results['numeric_consistency']['results_numbers']}",
        ""
    ]

    if results['numeric_consistency']['missing']:
        lines.append("**⚠️ Numbers in Abstract NOT in Results:**")
        for num in results['numeric_consistency']['missing']:
            lines.append(f"- {num}")
    else:
        lines.append("✅ All abstract numbers found in results")

    lines.extend([
        "",
        "---",
        "",
        "## Overclaim Issues",
        ""
    ])

    if not results['overclaim_issues']:
        lines.append("✅ No overclaims detected")
    else:
        for i, issue in enumerate(results['overclaim_issues'], 1):
            severity_emoji = {
                "CRITICAL": "🔴",
                "HIGH": "⚠️",
                "MODERATE": "ℹ️",
                "LOW": "💡"
            }.get(issue['severity'], "")

            lines.extend([
                f"### {severity_emoji} Issue #{i}: {issue['type']}",
                "",
                f"**Severity**: {issue['severity']}",
                f"**Location**: {issue['location']}",
                f"**Pattern**: `{issue['pattern']}`",
                "",
                f"**Context**: {issue['snippet']}",
                "",
                f"**Fix**: {issue['explanation']}",
                "",
                "---",
                ""
            ])

    # Recommendations
    lines.extend([
        "",
        "## 📋 Recommendations",
        ""
    ])

    if results['critical_count'] > 0:
        lines.append("🔴 **CRITICAL**: Address all critical issues before submission")

    if results['high_count'] > 0:
        lines.append("⚠️ **HIGH**: Review high-severity issues - likely to trigger reviewer concerns")

    if results['moderate_count'] > 0:
        lines.append("ℹ️ **MODERATE**: Consider moderate issues to improve manuscript quality")

    if results['total_issues'] == 0:
        lines.append("✅ No overclaims detected - claims match evidence strength")

    lines.extend([
        "",
        "---",
        "",
        "## 💡 Best Practices",
        "",
        "1. **Use modest language**: 'suggest', 'indicate', 'consistent with' > 'prove', 'conclusively show'",
        "2. **Match p-values**: p<0.05 = 'significant', not 'strong evidence'",
        "3. **Acknowledge I²**: High heterogeneity (≥50%) weakens conclusions",
        "4. **Respect GRADE**: LOW/VERY LOW certainty ≠ 'robust findings'",
        "5. **Include limitations**: Every meta-analysis has methodological constraints",
        ""
    ])

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Enhanced claim audit: numeric consistency + overclaim detection",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  uv run claim_audit.py --abstract 07_manuscript/00_abstract.qmd \\
                        --results 07_manuscript/03_results.qmd \\
                        --out 09_qa/claim_audit.md

  uv run claim_audit.py --abstract 07_manuscript/00_abstract.qmd \\
                        --results 07_manuscript/03_results.qmd \\
                        --discussion 07_manuscript/04_discussion.qmd \\
                        --out 09_qa/claim_audit.md
        """
    )

    parser.add_argument("--abstract", required=True, help="Abstract file path")
    parser.add_argument("--results", required=True, help="Results file path")
    parser.add_argument("--discussion", help="Discussion file path (optional)")
    parser.add_argument("--out", required=True, help="Output markdown report")

    args = parser.parse_args()

    abstract_path = Path(args.abstract)
    results_path = Path(args.results)
    discussion_path = Path(args.discussion) if args.discussion else None

    if not abstract_path.exists():
        raise SystemExit(f"Missing abstract file: {abstract_path}")
    if not results_path.exists():
        raise SystemExit(f"Missing results file: {results_path}")

    # Generate report
    results = generate_audit_report(abstract_path, results_path, discussion_path)

    # Format report
    report = format_audit_report(results)

    # Write output
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report)

    print(f"✅ Claim audit report written to: {out_path}")

    # Print summary
    print(f"\n📊 Summary: {results['total_issues']} issues detected")
    if results['critical_count'] > 0:
        print(f"   🔴 CRITICAL: {results['critical_count']}")
    if results['high_count'] > 0:
        print(f"   ⚠️  HIGH: {results['high_count']}")
    if results['moderate_count'] > 0:
        print(f"   ℹ️  MODERATE: {results['moderate_count']}")

    # The report is written first; then a CRITICAL or HIGH issue fails the run. It used to
    # exit 0 whatever it found, so a script or gate calling it could not tell.
    if results['critical_count'] or results['high_count']:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
