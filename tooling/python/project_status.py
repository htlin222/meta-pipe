#!/usr/bin/env python3
"""Check and report meta-analysis project status."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

# Stage definitions with expected outputs
STAGES = {
    "01_protocol": {
        "name": "Protocol Development",
        "key_files": ["pico.yaml", "eligibility.md"],
        "optional_files": ["prospero_registration.md"],
        "required_files": ["pico.yaml"],
    },
    "02_search": {
        "name": "Literature Search",
        "key_files": ["round-01/dedupe.bib", "round-01/queries.txt"],
        "required_files": ["round-01/dedupe.bib"],
    },
    "03_screening": {
        "name": "Title/Abstract Screening",
        "key_files": ["round-01/decisions.csv", "round-01/agreement.md"],
        "required_files": ["round-01/decisions.csv"],
    },
    "04_fulltext": {
        "name": "Full-text Retrieval & Screening",
        "key_files": ["manifest.csv", "fulltext_decisions.csv", "ft_agreement.md"],
        "required_files": ["manifest.csv"],
    },
    "05_extraction": {
        "name": "Data Extraction",
        # The file the Stage 05 assertions, validate_extraction.py and the R templates read. The status
        # looked for round-01/extraction.csv, which no script writes: Stage 05 never showed as done.
        "key_files": ["extraction.csv", "data-dictionary.md"],
        "required_files": ["extraction.csv"],
    },
    "06_analysis": {
        "name": "Meta-Analysis",
        "key_files": ["figures/", "tables/"],
        "required_files": ["figures/", "tables/"],
    },
    "07_manuscript": {
        "name": "Manuscript Assembly",
        "key_files": ["index.qmd", "manuscript_outline.md"],
        "required_files": ["index.qmd"],
    },
    "08_reviews": {
        "name": "GRADE Assessment",
        "key_files": ["grade_summary.csv"],
        "required_files": ["grade_summary.csv"],
    },
    "09_qa": {
        "name": "Quality Assurance",
        "key_files": ["pipeline-checklist.md"],
        "required_files": [],
        # init_project.py writes this file with every box unticked: it is not QA output
        "scaffold_files": ["pipeline-checklist.md"],
    },
}


def has_content(path: Path) -> bool:
    """A required output counts only if something is in it.

    `init_project.py` creates `06_analysis/figures/` and `tables/` empty, and a script
    that fails can leave a zero-byte file: neither is a result. A directory needs at
    least one non-hidden, non-empty file; a file needs at least one byte.
    """
    if path.is_dir():
        return any(f.is_file() and not f.name.startswith(".") and f.stat().st_size > 0 for f in path.rglob("*"))
    return path.is_file() and path.stat().st_size > 0


def check_stage_status(project_root: Path, stage: str) -> Dict:
    """Check completion status of a single stage."""
    stage_dir = project_root / stage
    stage_info = STAGES[stage]

    status = {
        "stage": stage,
        "name": stage_info["name"],
        "exists": stage_dir.exists(),
        "validated": False,
        "key_files_present": [],
        "key_files_missing": [],
        "file_count": 0,
        "last_modified": None,
    }

    if not stage_dir.exists():
        return status

    # Check key files
    for key_file in stage_info["key_files"]:
        file_path = stage_dir / key_file
        if has_content(file_path):
            status["key_files_present"].append(key_file)
        else:
            status["key_files_missing"].append(key_file)

    if stage_info["required_files"]:
        status["validated"] = all(
            required in status["key_files_present"] for required in stage_info["required_files"]
        )
    else:
        # A stage with no required file is done only when it holds something the
        # project scaffold did not put there (an empty or scaffold-only folder is not QA).
        scaffold = set(stage_info.get("scaffold_files", []))
        status["validated"] = any(
            f.is_file() and not f.name.startswith(".") and f.stat().st_size > 0
            and str(f.relative_to(stage_dir)) not in scaffold
            for f in stage_dir.rglob("*")
        )

    # Count files (excluding hidden files)
    status["file_count"] = sum(
        1 for f in stage_dir.rglob("*")
        if f.is_file() and not f.name.startswith(".")
    )

    # Last modified time
    all_files = [f for f in stage_dir.rglob("*") if f.is_file()]
    if all_files:
        latest_file = max(all_files, key=lambda f: f.stat().st_mtime)
        status["last_modified"] = datetime.fromtimestamp(
            latest_file.stat().st_mtime
        ).isoformat()

    return status


def get_project_status(project_root: Path) -> Dict:
    """Get comprehensive project status."""
    status = {
        "project_name": project_root.name,
        "project_root": str(project_root),
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "stages": {},
        "current_stage": None,
        "completion_percentage": 0,
        "next_action": None,
    }

    # Check all stages
    completed_stages = 0
    last_completed_stage = None

    for stage in STAGES.keys():
        stage_status = check_stage_status(project_root, stage)
        status["stages"][stage] = stage_status

        if stage_status["validated"]:
            completed_stages += 1
            last_completed_stage = stage

    # Calculate completion percentage
    status["completion_percentage"] = int((completed_stages / len(STAGES)) * 100)

    # Determine current stage (next incomplete stage)
    for stage in STAGES.keys():
        if not status["stages"][stage]["validated"]:
            status["current_stage"] = stage
            break

    # If all complete
    if not status["current_stage"]:
        status["current_stage"] = "09_qa"
        status["next_action"] = "Project complete! Run final QA report."
    else:
        stage_name = STAGES[status["current_stage"]]["name"]
        status["next_action"] = f"Complete {status['current_stage']} ({stage_name})"

    return status


def print_status_report(status: Dict, verbose: bool = False) -> None:
    """Print human-readable status report."""
    print(f"\n{'='*60}")
    print(f"📊 PROJECT STATUS: {status['project_name']}")
    print(f"{'='*60}\n")

    print(f"📁 Location: {status['project_root']}")
    print(f"⏰ Checked: {status['timestamp']}")
    print(f"✅ Completion: {status['completion_percentage']}%")
    print(f"🎯 Current Stage: {status['current_stage']}")
    print(f"➡️  Next Action: {status['next_action']}\n")

    print(f"{'─'*60}")
    print("STAGE PROGRESS:")
    print(f"{'─'*60}\n")

    for stage, stage_status in status["stages"].items():
        stage_name = stage_status["name"]

        if stage_status["validated"]:
            icon = "✅"
        elif stage_status["exists"]:
            icon = "🔄"
        else:
            icon = "⬜"

        print(f"{icon} {stage} - {stage_name}")

        if verbose and stage_status["exists"]:
            print(f"   Files: {stage_status['file_count']}")
            if stage_status["last_modified"]:
                print(f"   Last Modified: {stage_status['last_modified']}")
            if stage_status["key_files_present"]:
                print(f"   ✓ Present: {', '.join(stage_status['key_files_present'])}")
            if stage_status["key_files_missing"]:
                print(f"   ✗ Missing: {', '.join(stage_status['key_files_missing'])}")
        print()

    print(f"{'─'*60}\n")


def save_status_json(status: Dict, output_path: Path) -> None:
    """Save status as JSON for programmatic access."""
    output_path.write_text(json.dumps(status, indent=2))
    print(f"💾 Status saved to: {output_path}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Check meta-analysis project status."
    )
    parser.add_argument(
        "--project",
        required=True,
        help="Project name (in projects/<name>/) or full path",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Show detailed file information",
    )
    parser.add_argument(
        "--json",
        help="Save status as JSON to this path",
    )
    args = parser.parse_args()

    # Determine project root
    project_path = Path(args.project)
    if not project_path.is_absolute():
        # Assume it's a project name in projects/
        script_dir = Path(__file__).resolve().parent
        repo_root = script_dir.parent.parent
        project_path = repo_root / "projects" / args.project

    if not project_path.exists():
        print(f"❌ Error: Project not found at {project_path}", file=sys.stderr)
        sys.exit(1)

    # Get status
    status = get_project_status(project_path)

    # Print report
    print_status_report(status, verbose=args.verbose)

    # Save JSON if requested
    if args.json:
        json_path = Path(args.json)
        save_status_json(status, json_path)


if __name__ == "__main__":
    main()
