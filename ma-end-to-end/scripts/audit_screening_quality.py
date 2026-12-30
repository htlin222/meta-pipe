#!/usr/bin/env python3
"""Audit full-text screening reasons for 'defaulting' and other low-confidence indicators."""

import argparse
import csv
from pathlib import Path

LOW_CONFIDENCE = ("defaulting", "unable to determine", "ai error")
REASON_COLUMNS = ("FT_Reviewer1_Reason", "FT_Reviewer2_Reason")


def audit_decisions(path: Path) -> list[str]:
    issues = []
    if not path.exists():
        raise SystemExit(f"Missing decision file: {path}: nothing audited")

    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        absent = [c for c in REASON_COLUMNS if c not in (reader.fieldnames or [])]
        if absent:   # without the columns every reason reads as empty, which is not "no issues"
            raise SystemExit(f"{path} has no column {', '.join(absent)}: nothing audited")
        for row in reader:
            rid = row.get("record_id", "unknown")
            r1_reason = row.get("FT_Reviewer1_Reason", "")
            r2_reason = row.get("FT_Reviewer2_Reason", "")
            
            for who, reason in (("R1", r1_reason), ("R2", r2_reason)):
                # "AI error": the vote ai_screen.py records when the model call failed. It was not
                # looked for, so a file in which every second-reviewer vote had failed read
                # "No low-confidence reasons found".
                if any(mark in (reason or "").lower() for mark in LOW_CONFIDENCE):
                    issues.append(f"Low confidence ({who}) for {rid}: {reason}")

    return issues

def main():
    parser = argparse.ArgumentParser(description="Audit screening for quality.")
    parser.add_argument("--project", required=True)
    args = parser.parse_args()
    
    project_path = Path(__file__).resolve().parents[2] / "projects" / args.project   # not the working directory
    ft_decisions = project_path / "04_fulltext" / "fulltext_decisions.csv"
    
    issues = audit_decisions(ft_decisions)
    if issues:
        print("⚠️  Quality issues found in full-text screening:")
        for issue in issues:
            print(f"  - {issue}")
        print("\nRecommendation: Manually verify these studies as the AI could not retrieve or read the full text.")
        raise SystemExit(1)
    else:
        print("✅ No 'defaulting' or low-confidence reasons found in full-text screening.")

if __name__ == "__main__":
    main()
