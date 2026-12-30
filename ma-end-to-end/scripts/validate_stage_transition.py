#!/usr/bin/env python3
"""Validate continuity between pipeline stages (record IDs and counts)."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple


def resolve_id_column(fieldnames) -> Optional[str]:
    """Find the record-id column whatever the project spelled it.

    Screening databases in this repo use `RecordID`; the extraction and
    manifest CSVs use `record_id`. Matching only the snake_case spelling makes
    every ID in a CamelCase file invisible, and the checks below then report
    `decisions_records: 0` -- which reads like a catastrophic data loss rather
    than a column-name mismatch. Resolve the name instead of assuming it.
    """
    if not fieldnames:
        return None
    wanted = ("record_id", "recordid", "study_id", "studyid")
    norm = {(f or "").strip().lower().replace("_", ""): f for f in fieldnames}
    for w in wanted:
        key = w.replace("_", "")
        if key in norm:
            return norm[key]
    return None


def read_bib_ids(path: Path) -> Set[str]:
    if not path.exists():
        return set()
    from bibtexparser import loads

    bib = loads(path.read_text())
    return {entry.get("ID", "").strip() for entry in bib.entries if entry.get("ID")}


def read_csv_ids(path: Path, key: str) -> Set[str]:
    if not path.exists():
        return set()
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        return {row.get(key, "").strip() for row in reader if row.get(key, "").strip()}


def read_decisions(path: Path, decision_col: str) -> Tuple[Set[str], Set[str]]:
    included = set()
    all_ids = set()
    if not path.exists():
        return included, all_ids
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        id_col = resolve_id_column(reader.fieldnames) or "record_id"
        dec_col = decision_col
        if reader.fieldnames and dec_col not in reader.fieldnames:
            lower = {(f or "").lower(): f for f in reader.fieldnames}
            dec_col = lower.get(decision_col.lower(), decision_col)
        for row in reader:
            rid = (row.get(id_col) or "").strip()
            if not rid:
                continue
            all_ids.add(rid)
            decision = (row.get(dec_col) or "").strip().lower()
            advancing = {"include"} if dec_col.casefold().startswith("ft_") else {"include", "maybe", "unclear"}
            if decision in advancing:
                included.add(rid)
    return included, all_ids


def load_manifest_ids(path: Path) -> Tuple[Set[str], Optional[str]]:
    if not path.exists():
        return set(), "missing_manifest"
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        id_col = resolve_id_column(reader.fieldnames)
        if not id_col:
            return set(), "missing_record_id_column"
        ids = [(row.get(id_col) or "").strip() for row in reader]
        if "" in ids or len(set(ids)) != len(ids):
            return set(ids) - {""}, "blank_or_duplicate_record_id"
        return set(ids), None


NO_SOURCE = "no-source"
# The manifest names a full text that is not in this checkout. Publisher PDFs are git-ignored, so
# this is every clone but the one that downloaded them: the file is absent, not replaced.
SOURCE_ABSENT = "source-file-absent"


def manifest_source_path(project: Path, file_path: str) -> Optional[Path]:
    """The full-text file a manifest row points at. `file_path` may be absolute,
    relative to the project root or relative to 04_fulltext/."""
    if not (file_path or "").strip():
        return None
    path = Path(file_path.strip())
    if path.is_absolute():
        return path
    for base in (project, project / "04_fulltext"):
        if (base / path).resolve().exists():
            return (base / path).resolve()
    return (project / "04_fulltext" / path).resolve()


def source_revision(path: Optional[Path]) -> str:
    """SHA-256 of the full text a reviewer read, NO_SOURCE when the manifest names no file, or
    SOURCE_ABSENT when it names one that is not on disk. A full-text vote is only valid for the
    revision it was made on; against an absent file it can be neither confirmed nor called stale."""
    if path is None:
        return NO_SOURCE
    if not path.is_file():
        return SOURCE_ABSENT
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _current_revisions(decisions_path: Path) -> dict[str, str]:
    """record_id -> revision of the full text now on disk, from the sibling manifest."""
    manifest = decisions_path.parent / "manifest.csv"
    if not manifest.is_file():
        return {}
    project = decisions_path.parent.parent
    with manifest.open(newline="", encoding="utf-8") as handle:
        return {
            (row.get("record_id") or "").strip(): source_revision(
                manifest_source_path(project, row.get("file_path") or ""))
            for row in csv.DictReader(handle)
        }


def load_fulltext_decisions(path: Path) -> tuple[dict[str, str], list[str]]:
    """Read finalized report dispositions, with explicit evidence for exclusions."""
    if not path.is_file():
        return {}, ["Missing full-text decisions"]
    revisions = _current_revisions(path)
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        id_col = resolve_id_column(reader.fieldnames)
        if not id_col or "FT_Final_Decision" not in (reader.fieldnames or []):
            return {}, ["Missing full-text ID or decision column"]
        decisions = {}
        issues = []
        for row in reader:
            record_id = (row.get(id_col) or "").strip()
            if not record_id or record_id in decisions:
                issues.append(f"Blank or duplicate report ID on line {reader.line_num}")
                continue
            decision = (row.get("FT_Final_Decision") or "").strip().lower()
            decisions[record_id] = decision
            if decision not in {"include", "exclude", "not_retrieved"}:
                issues.append(f"{record_id}: unresolved full-text decision")
            code = (row.get("FT_Exclusion_Code") or "").strip()
            if decision == "exclude" and code in ("", "NONE", "NOT_RETRIEVED"):
                issues.append(f"{record_id}: missing exclusion reason code")
            reviews = []
            for reviewer in (1, 2):
                vote = (row.get(f"FT_Reviewer{reviewer}_Decision") or "").strip().lower()
                reason = (row.get(f"FT_Reviewer{reviewer}_Reason") or "").strip().casefold()
                # Older versions saved provider errors as an include vote.
                reviews.append("error" if reason.startswith("ai error") else vote)
                reviewed = (row.get(f"FT_Reviewer{reviewer}_Source_SHA256") or "").strip()
                if vote and reviewed and revisions.get(record_id, SOURCE_ABSENT) not in (reviewed, SOURCE_ABSENT):
                    issues.append(
                        f"{record_id}: full text changed after reviewer {reviewer} screened it; "
                        "re-run full-text screening"
                    )
            if decision in {"include", "exclude"} and any(reviews) and reviews != [decision, decision]:
                adjudicated = (row.get("FT_Adjudicated_Decision") or "").strip().lower()
                reason = (row.get("FT_Adjudication_Reason") or "").strip()
                if adjudicated != decision or not reason:
                    issues.append(f"{record_id}: reviewer decisions require documented adjudication")
    return decisions, issues


def report_study_map(root: Path, included: set[str]) -> dict[str, set[str]]:
    """record_id -> study IDs it is linked to in 05_extraction/extraction.csv and
    study_map.csv. The one report-to-study contract, shared by the Stage 05 gate and
    the PRISMA flow: each included report belongs to exactly one study."""
    mapping: dict[str, set[str]] = {}
    for filename in ("extraction.csv", "study_map.csv"):
        path = root / "05_extraction" / filename
        if not path.is_file():
            continue
        with path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                record_id = (row.get("record_id") or "").strip()
                study_id = (row.get("study_id") or row.get("trial_id") or "").strip()
                if record_id in included and study_id:
                    mapping.setdefault(record_id, set()).add(study_id)
    return mapping


def ambiguous_report_links(root: Path, included: set[str]) -> list[str]:
    """One message per included report that is linked to more than one study."""
    return [
        f"Report {rid} is linked to more than one study ({', '.join(sorted(studies))}); "
        "keep one record_id,study_id link in 05_extraction/study_map.csv or extraction.csv"
        for rid, studies in sorted(report_study_map(root, included).items())
        if len(studies) > 1
    ]


def extraction_coverage(root: Path, included: set[str]) -> tuple[set[str], list[str]]:
    """Reconcile materialized extraction rows and explicit secondary-report links."""
    directory = root / "05_extraction"
    extraction = directory / "extraction.csv"
    if not extraction.is_file():
        return set(), ["Missing extraction.csv"]
    mapping: dict[str, set[str]] = {}
    for path in (directory / "study_map.csv", extraction):
        if not path.is_file():
            continue
        with path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                rid = (row.get("record_id") or "").strip()
                sid = (row.get("study_id") or row.get("trial_id") or "").strip()
                if sid and rid in included:
                    mapping.setdefault(sid, set()).add(rid)
    reports: set[str] = set()
    issues = ambiguous_report_links(root, included)
    with extraction.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if not set(reader.fieldnames or []) & {"record_id", "study_id", "trial_id"}:
            return set(), ["Extraction must contain record_id, study_id, or trial_id"]
        for row in reader:
            rid = (row.get("record_id") or "").strip()
            sid = (row.get("study_id") or row.get("trial_id") or "").strip()
            if rid and rid not in included:
                issues.append(f"Extraction row {reader.line_num} references ineligible report {rid}")
            if not rid and sid not in mapping:
                issues.append(f"Extraction row {reader.line_num} has no eligible report link")
            if rid in included:
                reports.add(rid)
            reports.update(mapping.get(sid, set()))
    if included - reports:
        issues.append(f"Included reports missing from extraction: {', '.join(sorted(included - reports))}")
    return reports, issues


def load_db_total(path: Path) -> Optional[int]:
    if not path.exists():
        return None
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            if (row.get("database") or "").strip().lower() == "total":
                try:
                    return int(row.get("retrieved", "0"))
                except ValueError:
                    return None
    return None


def write_report(
    out_path: Path, sections: List[str], json_out: Optional[Path], payload: dict
) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(sections) + "\n")
    if json_out:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(json.dumps(payload, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate stage transitions.")
    parser.add_argument(
        "--root", default=None, help="Project root (default: repo root)"
    )
    parser.add_argument("--round", default="round-01", help="Round name")
    parser.add_argument(
        "--from-stage", required=True, help="From stage number (e.g., 02)"
    )
    parser.add_argument("--to-stage", required=True, help="To stage number (e.g., 03)")
    parser.add_argument(
        "--check",
        action="append",
        default=None,
        choices=["record_ids_match", "counts_reconcile"],
        help="Check(s) to run",
    )
    parser.add_argument(
        "--decisions-column", default="final_decision", help="Decision column"
    )
    parser.add_argument(
        "--out", default="09_qa/stage_transition_report.md", help="Output report path"
    )
    parser.add_argument("--out-json", default=None, help="Output JSON path")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    root = Path(args.root).resolve() if args.root else repo_root

    from_stage = args.from_stage.zfill(2)
    to_stage = args.to_stage.zfill(2)
    stage_pair = f"{from_stage}->{to_stage}"

    sections = [f"# Stage Transition Validation ({stage_pair})", ""]
    payload: Dict[str, object] = {"stage_pair": stage_pair, "checks": {}, "ok": True}
    failures: List[str] = []

    round_dir = root / "02_search" / args.round
    decisions_csv = root / "03_screening" / args.round / "decisions.csv"
    included_bib = root / "03_screening" / args.round / "included.bib"
    manifest_csv = root / "04_fulltext" / "manifest.csv"
    fulltext_decisions_csv = root / "04_fulltext" / "fulltext_decisions.csv"
    extraction_csv = root / "05_extraction" / "extraction.csv"
    study_map_csv = root / "05_extraction" / "study_map.csv"

    checks = args.check or ["record_ids_match", "counts_reconcile"]

    required_inputs = {
        "02->03": [round_dir / "dedupe.bib", decisions_csv],
        "03->04": [decisions_csv, included_bib, manifest_csv],
        "04->04b": [manifest_csv, fulltext_decisions_csv],
        "04->05": [fulltext_decisions_csv, extraction_csv],
        "04b->05": [fulltext_decisions_csv, extraction_csv],
    }
    for path in required_inputs.get(stage_pair, []):
        if not path.is_file() or path.stat().st_size == 0:
            failures.append(f"missing or empty {path.relative_to(root)}")

    ft_dispositions = {}
    if stage_pair in {"04->04b", "04->05", "04b->05"}:
        ft_dispositions, ft_issues = load_fulltext_decisions(fulltext_decisions_csv)
        failures.extend(ft_issues)

    if "record_ids_match" in checks:
        check_result = {"ok": True, "notes": []}
        if stage_pair == "02->03":
            dedupe_bib = round_dir / "dedupe.bib"
            dedupe_ids = read_bib_ids(dedupe_bib)
            _, decision_ids = read_decisions(decisions_csv, args.decisions_column)
            missing_in_bib = sorted(decision_ids - dedupe_ids)
            missing_in_decisions = sorted(dedupe_ids - decision_ids)
            check_result["notes"].append(f"dedupe_records: {len(dedupe_ids)}")
            check_result["notes"].append(f"decisions_records: {len(decision_ids)}")
            if missing_in_bib or missing_in_decisions:
                check_result["ok"] = False
                if missing_in_bib:
                    check_result["notes"].append(
                        f"decision_ids_not_in_bib: {len(missing_in_bib)}"
                    )
                if missing_in_decisions:
                    check_result["notes"].append(
                        f"bib_ids_not_in_decisions: {len(missing_in_decisions)}"
                    )
        elif stage_pair == "03->04":
            included_ids, _ = read_decisions(decisions_csv, args.decisions_column)
            manifest_ids, manifest_issue = load_manifest_ids(manifest_csv)
            check_result["notes"].append(f"included_records: {len(included_ids)}")
            if manifest_issue:
                check_result["ok"] = False
                check_result["notes"].append(f"manifest_issue: {manifest_issue}")
            else:
                check_result["notes"].append(f"manifest_records: {len(manifest_ids)}")
                missing = sorted(included_ids - manifest_ids)
                extra = sorted(manifest_ids - included_ids)
                if missing or extra:
                    check_result["ok"] = False
                    if missing:
                        check_result["notes"].append(
                            f"included_missing_in_manifest: {len(missing)}"
                        )
                    if extra:
                        check_result["notes"].append(
                            f"manifest_not_in_included: {len(extra)}"
                        )
        elif stage_pair == "04->04b":
            manifest_ids, manifest_issue = load_manifest_ids(manifest_csv)
            ft_ids, ft_issue = load_manifest_ids(fulltext_decisions_csv)
            check_result["notes"].append(f"manifest_records: {len(manifest_ids)}")
            if manifest_issue:
                check_result["ok"] = False
                check_result["notes"].append(f"manifest_issue: {manifest_issue}")
            if ft_issue:
                check_result["ok"] = False
                check_result["notes"].append(f"fulltext_decisions_issue: {ft_issue}")
            else:
                check_result["notes"].append(
                    f"fulltext_decisions_records: {len(ft_ids)}"
                )
                missing = sorted(manifest_ids - ft_ids)
                extra = sorted(ft_ids - manifest_ids)
                if missing or extra:
                    check_result["ok"] = False
                    if missing:
                        check_result["notes"].append(
                            f"manifest_missing_in_ft_decisions: {len(missing)}"
                        )
                    if extra:
                        check_result["notes"].append(
                            f"ft_decisions_not_in_manifest: {len(extra)}"
                        )
        elif stage_pair in ("04->05", "04b->05"):
            source_ids = {rid for rid, decision in ft_dispositions.items() if decision == "include"}
            check_result["notes"].append(f"ft_included_records: {len(source_ids)}")
            extracted, extraction_issues = extraction_coverage(root, source_ids)
            check_result["notes"].append(f"extracted_reports: {len(extracted)}")
            check_result["notes"].extend(extraction_issues)
            check_result["ok"] = not extraction_issues
        else:
            check_result["notes"].append(
                "record_id check not defined for this stage pair."
            )
        if not check_result["ok"]:
            failures.append("record_ids_match")
        payload["checks"]["record_ids_match"] = check_result
        sections.append("## Record ID Continuity")
        sections.extend([f"- {note}" for note in check_result["notes"]])
        sections.append("")

    if "counts_reconcile" in checks:
        count_result = {"ok": True, "notes": []}
        if stage_pair == "02->03":
            dedupe_ids = read_bib_ids(round_dir / "dedupe.bib")
            _, decision_ids = read_decisions(decisions_csv, args.decisions_column)
            total_retrieved = load_db_total(round_dir / "db_counts.csv")
            count_result["notes"].append(f"dedupe_records: {len(dedupe_ids)}")
            count_result["notes"].append(f"decisions_records: {len(decision_ids)}")
            if total_retrieved is not None:
                count_result["notes"].append(f"db_total_retrieved: {total_retrieved}")
                if total_retrieved < len(dedupe_ids):
                    count_result["ok"] = False
                    count_result["notes"].append("db_total_retrieved < dedupe_records")
            if total_retrieved is None:
                count_result["ok"] = False
                count_result["notes"].append("Missing verifiable search total")
            if len(dedupe_ids) != len(decision_ids):
                count_result["ok"] = False
                count_result["notes"].append("dedupe_records != decisions_records")
        elif stage_pair == "03->04":
            included_ids, _ = read_decisions(decisions_csv, args.decisions_column)
            included_bib_ids = read_bib_ids(included_bib)
            manifest_ids, manifest_issue = load_manifest_ids(manifest_csv)
            count_result["notes"].append(f"included_decisions: {len(included_ids)}")
            count_result["notes"].append(f"included_bib: {len(included_bib_ids)}")
            if manifest_issue:
                count_result["ok"] = False
                count_result["notes"].append(f"manifest_issue: {manifest_issue}")
            else:
                count_result["notes"].append(f"manifest_records: {len(manifest_ids)}")
            if included_bib_ids != included_ids:
                count_result["ok"] = False
                count_result["notes"].append("included_bib != included_decisions")
            if manifest_ids and len(manifest_ids) != len(included_ids):
                count_result["ok"] = False
                count_result["notes"].append("manifest_records != included_decisions")
        elif stage_pair == "04->04b":
            manifest_ids, manifest_issue = load_manifest_ids(manifest_csv)
            ft_ids, ft_issue = load_manifest_ids(fulltext_decisions_csv)
            count_result["notes"].append(f"manifest_records: {len(manifest_ids)}")
            if ft_issue:
                count_result["ok"] = False
                count_result["notes"].append(f"fulltext_decisions_issue: {ft_issue}")
            else:
                count_result["notes"].append(
                    f"fulltext_decisions_records: {len(ft_ids)}"
                )
                if len(manifest_ids) != len(ft_ids):
                    count_result["ok"] = False
                    count_result["notes"].append(
                        "manifest_records != fulltext_decisions_records"
                    )
        elif stage_pair in ("04->05", "04b->05"):
            included = {rid for rid, decision in ft_dispositions.items() if decision == "include"}
            count_result["notes"].extend(
                f"ft_{status}: {sum(decision == status for decision in ft_dispositions.values())}"
                for status in ("include", "exclude", "not_retrieved")
            )
            extracted, extraction_issues = extraction_coverage(root, included)
            count_result["notes"].append(f"extracted_reports: {len(extracted)}")
            count_result["notes"].extend(extraction_issues)
            count_result["ok"] = not extraction_issues
        else:
            count_result["notes"].append(
                "count reconciliation not defined for this stage pair."
            )

        if not count_result["ok"]:
            failures.append("counts_reconcile")
        payload["checks"]["counts_reconcile"] = count_result
        sections.append("## Count Reconciliation")
        sections.extend([f"- {note}" for note in count_result["notes"]])
        sections.append("")

    # A stage pair the script has no rule for is NOT a pass. Reporting
    # "all checks passed" when nothing was checked turns an unimplemented
    # transition into a green tick, which is the one thing a QA tool must
    # never do.
    undefined = (
        all(
            any("not defined for this stage pair" in n for n in c["notes"])
            for c in payload["checks"].values()
        )
        if payload["checks"]
        else True
    )

    sections.append("## Status")
    if failures:
        payload["ok"] = False
        sections.append(f"- FAILED checks: {', '.join(sorted(set(failures)))}")
    elif undefined:
        payload["ok"] = None
        payload["not_applicable"] = True
        sections.append(
            f"- NOT CHECKED: this script defines no continuity rule for {stage_pair}. "
            "Nothing was verified; this is not a pass."
        )
    else:
        sections.append("- All requested checks passed.")

    out_path = root / args.out
    json_out = root / args.out_json if args.out_json else None
    write_report(out_path, sections, json_out, payload)

    if failures or undefined:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
