#!/usr/bin/env python3
"""Generate project-specific quickstart guides from templates.

This script reads template files and replaces {{PLACEHOLDERS}} with
project-specific data from pico.yaml, CSV files, and other sources.

Usage:
    uv run generate_quickstart_guide.py --project my-project --stage screening
    uv run generate_quickstart_guide.py --project my-project --stage fulltext
    uv run generate_quickstart_guide.py --project my-project --stage analysis
    uv run generate_quickstart_guide.py --project my-project --stage manuscript
"""

from __future__ import annotations

import argparse
import csv
import re
from datetime import datetime
from pathlib import Path

import bibtexparser
import yaml


def load_template(template_path: Path) -> str:
    """Load template file content."""
    if not template_path.exists():
        raise FileNotFoundError(f"Template not found: {template_path}")
    return template_path.read_text()


def replace_placeholders(template: str, replacements: dict[str, str]) -> str:
    """Replace {{PLACEHOLDERS}} in template with actual values."""
    return re.sub(
        r"\{\{([A-Z0-9_]+)\}\}",
        lambda match: replacements.get(match[1], match[0]),
        template,
    )


def round_artifact(stage: Path, *names: str) -> Path | None:
    """Choose the latest completed round, including legacy flat filenames."""
    numbered = []
    for priority, name in enumerate(names):
        paths = (*stage.glob(f"round-[0-9]*/{name}"), *stage.glob(f"round-[0-9]*_{name}"))
        for path in paths:
            match = re.fullmatch(
                r"round-(\d+)[/_]" + re.escape(name), path.relative_to(stage).as_posix()
            )
            if match and path.is_file():
                numbered.append((int(match[1]), path.parent != stage, -priority, path))
    if numbered:
        return max(numbered)[-1]
    return next((stage / name for name in names if (stage / name).is_file()), None)


def outcome_names(value) -> list[str]:
    if isinstance(value, list):
        return [name for item in value for name in outcome_names(item)]
    if isinstance(value, dict):
        if "name" in value:
            return outcome_names(value["name"])
        return [name for item in value.values() for name in outcome_names(item)]
    return [value] if isinstance(value, str) and value.strip() else []


def project_replacements(project_root: Path, stage: str) -> dict[str, str]:
    protocol = project_root / "01_protocol" / "pico.yaml"
    pico = {}
    if protocol.is_file():
        pico = yaml.safe_load(protocol.read_text(encoding="utf-8")) or {}
    values = {"PROJECT_NAME": project_root.name, "DATE": datetime.now().strftime("%Y-%m-%d")}

    for label, source in {
        "POPULATION": "population",
        "INTERVENTION": "intervention",
        "COMPARATOR": "comparator",
    }.items():
        component = pico.get(source) or (pico.get("comparison") if source == "comparator" else "")
        if isinstance(component, dict):
            component = component.get("description")
        if isinstance(component, str) and component.strip():
            values[label] = component

    outcomes = pico.get("outcomes") or {}
    primary = outcome_names(outcomes.get("primary"))
    secondary = outcome_names(outcomes.get("secondary"))
    for label, names in (
        ("PRIMARY_OUTCOME", primary),
        ("SECONDARY_OUTCOME", secondary),
        ("OUTCOMES", primary + secondary),
    ):
        if names:
            values[label] = "; ".join(names)

    if stage == "screening":
        bibliography = round_artifact(project_root / "02_search", "dedupe.bib")
        if bibliography:
            with bibliography.open(encoding="utf-8-sig") as stream:
                values["RECORD_COUNT"] = str(len(bibtexparser.load(stream).entries))
        design = pico.get("study_design")
        if isinstance(design, dict):
            minimum = design.get("min_sample_size")
            if isinstance(minimum, int):
                values["MIN_SAMPLE_SIZE"] = str(minimum)
            design = (design.get("eligibility") or {}).get("required") or design.get("description")
        if names := outcome_names(design):
            values["STUDY_DESIGN"] = "; ".join(names)

    if stage == "fulltext":
        decisions = round_artifact(
            project_root / "03_screening", "decisions_screened.csv", "decisions.csv"
        )
        if decisions:
            with decisions.open(encoding="utf-8-sig", newline="") as stream:
                counts = {"include": 0, "maybe": 0, "exclude": 0}
                reader = csv.DictReader(stream)
                column = next(
                    (name for name in reader.fieldnames or [] if name.lower() == "final_decision"),
                    None,
                )
                decisions = [(row.get(column) or "").strip().lower() for row in reader]
                if column and all(decision in counts for decision in decisions):
                    for decision in decisions:
                        counts[decision] += 1
                    values.update(
                        FULLTEXT_COUNT=str(counts["include"] + counts["maybe"]),
                        INCLUDE_COUNT=str(counts["include"]),
                        MAYBE_COUNT=str(counts["maybe"]),
                        TOTAL_RECORDS=str(sum(counts.values())),
                    )

    if stage == "manuscript":
        metadata = pico.get("metadata") or {}
        journal = metadata.get("target_journal") or pico.get("target_journal")
        if isinstance(journal, str) and journal.strip():
            values["TARGET_JOURNAL"] = journal

    return values


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate project-specific quickstart guides from templates"
    )
    parser.add_argument("--project", required=True, help="Project name")
    parser.add_argument("--root", type=Path, help="Override the project directory")
    parser.add_argument(
        "--stage",
        required=True,
        choices=["screening", "fulltext", "analysis", "manuscript"],
        help="Pipeline stage",
    )
    parser.add_argument(
        "--out", help="Output file path (default: auto-generated in project directory)"
    )
    args = parser.parse_args()

    # Determine paths
    script_dir = Path(__file__).resolve().parent
    repo_root = script_dir.parent.parent
    project_root = args.root or repo_root / "projects" / args.project

    if not project_root.is_dir():
        parser.error(f"Project directory not found: {project_root}")

    # Map stage to template and output
    stage_config = {
        "screening": {
            "template": repo_root
            / "ma-screening-quality/references/screening-quickstart-template.md",
            "output": project_root / "03_screening/SCREENING_QUICKSTART.md",
        },
        "fulltext": {
            "template": repo_root
            / "ma-fulltext-management/references/fulltext-quickstart-template.md",
            "output": project_root / "04_fulltext/FULLTEXT_QUICKSTART.md",
        },
        "analysis": {
            "template": repo_root
            / "ma-meta-analysis/references/analysis-progress-template.md",
            "output": project_root / "06_analysis/ANALYSIS_PROGRESS.md",
        },
        "manuscript": {
            "template": repo_root
            / "ma-manuscript-quarto/references/manuscript-completion-template.md",
            "output": project_root / "07_manuscript/COMPLETION_SUMMARY.md",
        },
    }

    config = stage_config[args.stage]
    template_path = config["template"]
    output_path = Path(args.out) if args.out else config["output"]

    # Load template
    print(f"📖 Loading template: {template_path.name}")
    template = load_template(template_path)

    # Get replacements
    print(f"🔧 Generating replacements for {args.project}")
    replacements = project_replacements(project_root, args.stage)
    replacements["PROJECT_NAME"] = args.project

    # Replace placeholders
    print(f"✏️  Replacing {{PLACEHOLDERS}}")
    result = replace_placeholders(template, replacements)

    # Write output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(result)

    print(f"✅ Generated: {output_path}")
    print("\nNext steps:")
    print(f"1. Review and customize {output_path.name}")
    print(f"2. Replace remaining {{PLACEHOLDERS}} with project-specific values")
    print(f"3. Use as guide for {args.stage} stage")


if __name__ == "__main__":
    main()
