#!/usr/bin/env python3
"""Validate a project snapshot for submission and emit a QA report."""

from __future__ import annotations

import argparse
import csv
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
import sys
import zipfile

import yaml

REPO = Path(__file__).resolve().parents[2]
for directory in (
    "ma-search-bibliography/scripts", "ma-manuscript-quarto/scripts",
    "ma-publication-quality/scripts", "ma-network-meta-analysis/scripts",
):
    sys.path.insert(0, str(REPO / directory))

from claim_table_check import validate_claims
from hash_artifacts import build, render_digest, review_digest, verification_issues
from methods_gate import run as run_methods_gate
from stage_assertions import STAGES as ASSERTION_STAGES, run as run_stage_assertions
from pdf_layout_audit import audit as audit_pdf_layout
from rendered_crossrefs import describe as describe_crossrefs, unresolved_crossrefs
from prisma_flow import build_prisma_summary
from publication_readiness_score import check_author_statements, check_prisma_checklist, has_placeholder
from search_audit import audit_issues, executed_search_rounds
from validate_nma_outputs import diagnostics_issues
from validate_stage_transition import extraction_coverage, load_fulltext_decisions, load_manifest_ids

REVIEW_AREAS = ("methods", "eligibility", "extraction", "certainty", "claims", "figures", "replay", "submission")
ANALYSIS_TYPES = {"pairwise", "nma", "dta", "dta_nma", "diagnostic_accuracy", "pooled_proportion", "narrative"}


def read_json(path: Path) -> dict:
    data = json.loads(path.read_text())
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return data


def protocol_details(root: Path) -> tuple[dict, list[str]]:
    try:
        protocol = yaml.safe_load((root / "01_protocol/pico.yaml").read_text())
        if not isinstance(protocol, dict):
            raise ValueError("PICO must contain a mapping")
        registration = protocol.get("registration")
        if not isinstance(registration, dict) or registration.get("status") not in {"registered", "not_registered"}:
            raise ValueError("document prospective registration or a dated not_registered decision")
        date.fromisoformat(str(registration.get("date", "")))
        if registration["status"] == "registered" and not all(registration.get(key) for key in ("registry", "id")):
            raise ValueError("registered protocol needs a registry and ID")
    except (OSError, ValueError, yaml.YAMLError) as exc:
        return {}, [f"Protocol: {exc}"]

    issues = []
    for name in ("eligibility.md", "outcomes.md", "search-plan.md"):
        path = root / "01_protocol" / name
        if not path.is_file() or not path.read_text().strip():
            issues.append(f"Missing protocol evidence: {name}")
    return protocol, issues


def check_searches(root: Path, protocol: dict, round_name: str) -> list[str]:
    rounds, issues = executed_search_rounds(root)
    if not rounds:
        return issues + ["No active executed search rounds"]
    if round_name != "all" and (len(rounds) != 1 or rounds[0].name != round_name):
        return issues + ["Submission requires all active executed search rounds"]
    all_sources = set()
    registration_date = str(protocol.get("registration", {}).get("date", ""))
    for path in rounds:
        round_issues = audit_issues(path)
        issues.extend(round_issues)
        if round_issues:
            continue
        audit = read_json(path / "search_audit.json")
        sources = set(audit["selected_sources"])
        all_sources.update(sources)
        for entry in audit["databases"]:
            if entry["database"] not in sources:
                continue
            try:
                run_date = date.fromisoformat(entry["params"]["date"][:10])
            except ValueError:
                issues.append(f"{path.name}: invalid search date for {entry['database']}")
                continue
            if registration_date and run_date < date.fromisoformat(registration_date):
                issues.append(f"{path.name}: {entry['database']} search predates the protocol decision")
    return issues + [f"Missing completed search in {db}" for db in sorted({"pubmed", "scopus"} - all_sources)]


def check_fulltext(root: Path) -> list[str]:
    dispositions, issues = load_fulltext_decisions(root / "04_fulltext/fulltext_decisions.csv")
    manifest_ids, manifest_issue = load_manifest_ids(root / "04_fulltext/manifest.csv")
    if manifest_issue or dispositions.keys() != manifest_ids:
        issues.append(f"Full-text manifest does not reconcile with decisions ({manifest_issue or 'ID mismatch'})")
    included = {rid for rid, decision in dispositions.items() if decision == "include"}
    if not included:
        issues.append("No studies included in the review")
    return issues + extraction_coverage(root, included)[1]


def check_grade(root: Path) -> list[str]:
    path = root / "08_reviews/grade_summary.csv"
    if not path.is_file():
        return ["Missing certainty assessment"]
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        return ["Certainty assessment is empty"]
    issues = []
    for i, row in enumerate(rows, 2):
        outcome = row.get("outcome") or row.get("outcome_name") or row.get("outcome_id") or ""
        certainty = row.get("certainty") or row.get("quality_rating") or ""
        reason = row.get("reasons") or row.get("explanation") or row.get("notes") or ""
        ratings = {"high", "moderate", "low", "very low"}
        problems = []
        if not outcome.strip() or has_placeholder(outcome):
            problems.append("outcome missing")
        if certainty.strip().casefold().replace("_", " ") not in ratings:
            problems.append(f"certainty {certainty.strip()!r} is not high/moderate/low/very low"
                            if certainty.strip() else "certainty missing")
        if not reason.strip() or has_placeholder(reason):
            problems.append("justification (reasons/explanation/notes) missing")
        if problems:
            label = f" ({outcome.strip()})" if outcome.strip() else ""
            issues.append(f"GRADE row {i}{label} in {path.relative_to(root)}: " + "; ".join(problems))
    return issues


def analysis_type(protocol: dict) -> str:
    value = protocol.get("analysis_type")
    value = value.get("confirmed") if isinstance(value, dict) else value
    return value if isinstance(value, str) else ""


def check_analysis(root: Path, protocol: dict) -> list[str]:
    analysis = root / "06_analysis"
    kind = analysis_type(protocol)
    if kind not in ANALYSIS_TYPES:
        return ["Confirm the protocol analysis type before submission"]
    issues = []
    if kind == "narrative":
        return issues
    try:
        lock = read_json(analysis / "renv.lock")
        if not lock["R"]["Version"] or not lock["Packages"]:
            raise ValueError("R version and package versions are required")
    except (OSError, KeyError, ValueError, TypeError) as exc:
        issues.append(f"Analysis environment lock: {exc}")
    if not any(path.stat().st_size for path in (analysis / "tables").glob("*.csv")):
        issues.append("No statistical result tables")
    estimand = protocol.get("estimand")
    if not isinstance(estimand, dict) or not (estimand.get("summary_measure") or estimand.get("effect_measure")):
        issues.append("Prespecify the effect measure in the protocol estimand")
    tables = analysis / "tables"
    diagnostics = set(tables.glob("bayes_diagnostics_*.csv"))
    diagnostics.update(tables / f"bayes_diagnostics_{fit.stem.removeprefix('bayes_fit_')}.csv"
                       for fit in analysis.glob("bayes_fit_*.rds"))
    if kind == "dta_nma" or protocol.get("analysis_model") == "bayesian" or any(analysis.glob("bayes_summary_*.txt")):
        if not diagnostics:
            issues.append("Bayesian analysis is missing fitted-model diagnostics")
    for path in sorted(diagnostics):
        issues.extend(diagnostics_issues(path))
    scenarios = protocol.get("sensitivity_scenarios")
    if not isinstance(scenarios, dict) or not scenarios:
        issues.append("Record the prespecified sensitivity scenarios and their relative result paths in sensitivity_scenarios")
    else:
        for scenario, output in scenarios.items():
            if not isinstance(output, str) or not output.strip():
                issues.append(f"Missing result path for sensitivity scenario {scenario}")
                continue
            file = (analysis / output).resolve()
            if not file.is_relative_to(analysis.resolve()) or not file.is_file() or file.stat().st_size == 0:
                issues.append(f"Missing sensitivity result for {scenario}: {output}")
    return issues


def rendered_manuscript(root: Path, fmt: str) -> bool:
    for relative in (f"_manuscript/index.{fmt}", f"index.{fmt}", f"manuscript.{fmt}"):
        path = root / "07_manuscript" / relative
        if not path.is_file() or not path.stat().st_size:
            continue
        if fmt == "docx":
            try:
                with zipfile.ZipFile(path) as archive:
                    if "word/document.xml" in archive.namelist():
                        return True
            except zipfile.BadZipFile:
                continue
        else:
            with path.open("rb") as handle:
                prefix = handle.read(2048).lstrip().lower()
            if (fmt == "pdf" and prefix.startswith(b"%pdf-")) or (fmt == "html" and b"<html" in prefix):
                return True
    return False


def rendered_crossref_issues(root: Path, formats: list[str]) -> list[str]:
    """Literal '?@tbl-x' / '?@fig-x' in a rendered manuscript: a label Pandoc never attached (#118)."""
    issues = []
    for fmt in formats:
        for relative in (f"_manuscript/index.{fmt}", f"index.{fmt}", f"manuscript.{fmt}"):
            path = root / "07_manuscript" / relative
            if path.is_file() and path.stat().st_size:
                try:
                    refs = unresolved_crossrefs(path)
                except Exception as exc:  # unreadable output is reported, not raised
                    issues.append(f"Cross-reference check could not read {relative}: {exc}")
                    break
                if refs:
                    issues.append(describe_crossrefs(path, refs))
                break
    return issues


def pdf_layout_issues(root: Path) -> list[str]:
    """Overprinted tables, off-page or past-footer text in the rendered PDF (pdf_layout_audit.py)."""
    for relative in ("_manuscript/index.pdf", "index.pdf", "manuscript.pdf"):
        path = root / "07_manuscript" / relative
        if path.is_file() and path.stat().st_size:
            try:
                report = audit_pdf_layout(path)
            except Exception as exc:  # unreadable PDF is reported, not raised
                return [f"PDF layout audit could not read {relative}: {exc}"]
            return ([f"PDF layout ({relative}): {issue}" for issue in report.get("document_issues", [])]
                    + [f"PDF layout p{page['page']}: {issue}" for page in report["pages"] for issue in page["issues"]])
    return []


def check_review(root: Path) -> tuple[dict, list[str]]:
    try:
        review = read_json(root / "09_qa/submission_review.json")
        current = review_digest(build(root))
    except (OSError, ValueError) as exc:
        return {}, [f"Submission review: {exc}"]
    issues = []
    if review.get("reviewed_inputs_sha256") != current:
        issues.append(f"Submission reviews do not cover the current snapshot ({current})")
    if not re.fullmatch(r"[0-9a-f]{40}", str(review.get("pipeline_commit", ""))):
        issues.append("Record the full pipeline commit used to build the submission")
    checks = review.get("reviews", {})
    for area in REVIEW_AREAS:
        item = checks.get(area, {}) if isinstance(checks, dict) else {}
        if not isinstance(item, dict) or item.get("verdict") != "pass":
            issues.append(f"Missing passing {area} review")
            continue
        if not all(isinstance(item.get(key), str) and item[key].strip() and not has_placeholder(item[key])
                   for key in ("reviewer", "evidence")):
            issues.append(f"{area}: reviewer name and evidence are required")
        try:
            date.fromisoformat(str(item.get("date", "")))
        except ValueError:
            issues.append(f"{area}: dated review is required")
    journal = review.get("journal")
    if not isinstance(journal, str) or not journal.strip() or has_placeholder(journal):
        issues.append("Target journal is required")
    return review, issues


def prerequisites(root: Path, manifest: Path) -> dict[str, list[tuple[Path, str]]]:
    """Generated files each check reads, with the step that writes them (#113).

    A check whose input is not generated yet is reported PENDING, not FAIL, so a reader can
    tell an ordering problem from a content failure.
    """
    rounds, _ = executed_search_rounds(root)
    return {
        "Search evidence": [(path / "search_audit.json",
                             "uv run ma-search-bibliography/scripts/search_audit.py --root <project> --round "
                             + path.name) for path in rounds],
        "Certainty assessment": [(root / "08_reviews/grade_summary.csv", "Stage 08 GRADE (/ma-peer-review)")],
        "Artifact manifest": [(manifest, "uv run ma-end-to-end/scripts/hash_artifacts.py --root <project>")],
        "Dated review and replay evidence": [(root / "09_qa/submission_review.json",
                                              "Stage 10 step 6 (hash_artifacts.py --review-digest, then record reviews)")],
        "Journal renders": [(root / "09_qa/render_validation.json", "render and validate the manuscript (Stage 07)")],
    }


def missing_prerequisites(root: Path, manifest: Path) -> dict[str, list[str]]:
    missing = {}
    for check, needs in prerequisites(root, manifest).items():
        absent = [f"{path.relative_to(root) if path.is_relative_to(root) else path} (run: {step})"
                  for path, step in needs if not path.is_file()]
        if absent:
            missing[check] = absent
    return missing


def evaluate(root: Path, round_name: str, manifest: Path) -> dict[str, list[str]]:
    checks = {}
    meta_path = root / ".ma_meta.json"
    try:
        meta = read_json(meta_path) if meta_path.exists() else {}
        checks["Publication mode"] = [] if meta.get("quality_mode", "strict") == "strict" else ["Project must be in strict mode"]
    except (OSError, ValueError) as exc:
        checks["Publication mode"] = [f"Invalid project metadata: {exc}"]
    protocol, checks["Protocol"] = protocol_details(root)
    checks["Search evidence"] = check_searches(root, protocol, round_name)
    checks["Full-text decisions"] = check_fulltext(root)
    try:
        build_prisma_summary(root, None, "final_decision", None, strict=True)
        checks["PRISMA flow"] = []
    except SystemExit as exc:
        checks["PRISMA flow"] = [str(exc)]
    checks["Certainty assessment"] = check_grade(root)
    checks["Methods gate"] = [f"[{st}] {issue}" for st, r in run_methods_gate(root, ["01", "05", "06", "07", "08"], skip_unreached=True).items()
                              for issue in r["issues"]]
    checks["Stage assertions"] = [f"[{st}] {issue}" for st, r in run_stage_assertions(root, list(ASSERTION_STAGES), skip_unreached=True).items()
                                  for issue in r["issues"]]
    checks["Analysis and sensitivity evidence"] = check_analysis(root, protocol)
    checks["PRISMA 2020 checklist"] = check_prisma_checklist(root, "pairwise", require_subitems=True)[2]
    if analysis_type(protocol) == "nma":
        checks["PRISMA-NMA checklist"] = check_prisma_checklist(root, "nma")[2]
    checks["Author statements"] = check_author_statements(root)[2]
    manuscript = root / "07_manuscript"
    if analysis_type(protocol) != "narrative" or (manuscript / "result_claims.csv").exists():
        checks["Claim-to-source consistency"] = validate_claims(
            manuscript / "03_results.qmd", root / "06_analysis/tables", manuscript / "result_claims.csv"
        )
    checks["Artifact manifest"] = verification_issues(root, manifest)
    review, checks["Dated review and replay evidence"] = check_review(root)
    formats = review.get("formats")
    if not isinstance(formats, list) or not formats or any(fmt not in ("pdf", "docx", "html") for fmt in formats):
        checks["Journal renders"] = ["Declare the required journal formats (pdf, docx, html) in the submission review"]
    else:
        checks["Journal renders"] = [f"Missing or invalid {fmt} render" for fmt in formats if not rendered_manuscript(root, fmt)]
        checks["Journal renders"] += rendered_crossref_issues(root, formats)
        if "pdf" in formats:
            checks["Journal renders"] += pdf_layout_issues(root)
        try:
            receipt = read_json(root / "09_qa/render_validation.json")
            if (receipt.get("sha256") != render_digest(build(root))
                    or not isinstance(receipt.get("formats"), list)
                    or not all(fmt in receipt["formats"] for fmt in formats)
                    or not receipt.get("quarto")):
                checks["Journal renders"].append("Render validation does not cover current sources and journal formats")
        except (OSError, ValueError) as exc:
            checks["Journal renders"].append(f"Render validation: {exc}")
    return checks


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Project root")
    parser.add_argument("--round", default="all", help="Check all executed rounds (default), or name the only round")
    parser.add_argument("--out", default="09_qa/final_qa_report.md", help="Output report path")
    parser.add_argument("--out-json", help="Machine-readable output report path")
    parser.add_argument("--hashes", default="09_qa/artifact_hashes.json", help="Artifact manifest path")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    if not root.is_dir():
        parser.error(f"Missing project: {root}")
    manifest = root / args.hashes
    checks = evaluate(root, args.round, manifest)
    pending = {name: files for name, files in missing_prerequisites(root, manifest).items()
               if checks.get(name)}
    issues = [issue for check in checks.values() for issue in check]
    failed = [name for name, results in checks.items() if results and name not in pending]
    status = "PASS" if not issues else ("BLOCKED" if failed else "INCOMPLETE")
    generated = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    lines = ["# Submission QA report", "", f"Status: {status}", f"Generated: {generated}", ""]
    if status == "INCOMPLETE":
        lines += ["Nothing failed on content, but some inputs are not generated yet. Generate them "
                  "(steps below), then rerun this gate.", ""]
    elif pending:
        lines += [f"{len(failed)} check(s) failed on content; {len(pending)} more are PENDING because "
                  "their inputs are not generated yet.", ""]
    for name, results in checks.items():
        label = "PASS" if not results else ("PENDING" if name in pending else "FAIL")
        lines.append(f"- {label} · {name}")
        if name in pending:
            lines.extend(f"  - not generated yet: {item}" for item in pending[name])
        lines.extend(f"  - {issue}" for issue in results)
    output = root / args.out
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n")
    if args.out_json:
        output_json = root / args.out_json
        output_json.parent.mkdir(parents=True, exist_ok=True)
        output_json.write_text(json.dumps({
            "passed": not issues, "status": status.lower(), "generated_at": generated,
            "checks": checks, "pending": pending, "failed": failed, "issues": issues,
        }, indent=2) + "\n")
    print(f"{status} · {output}")
    if issues:
        for name in checks:
            if name in pending:
                print(f"  - PENDING {name}: not generated yet: " + "; ".join(pending[name]))
            elif checks[name]:
                for issue in checks[name]:
                    print(f"  - {issue}")
    return 2 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
