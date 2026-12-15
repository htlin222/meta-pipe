"""Release regressions for evidence handoffs and the final submission gate."""

from __future__ import annotations

import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest

import ai_screen

REPO = Path(__file__).resolve().parents[3]
END = REPO / "ma-end-to-end/scripts"
SEARCH = REPO / "ma-search-bibliography/scripts"
MANUSCRIPT = REPO / "ma-manuscript-quarto/scripts"


def put(root, relative, text):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def cli(script, *args, expected=0):
    result = subprocess.run([sys.executable, str(script), *map(str, args)], capture_output=True, text=True)
    assert result.returncode == expected, result.stdout + result.stderr
    return result.stdout


def make_search(root, round_name, records, source_counts, sources):
    directory = root / "02_search" / round_name
    biblio = lambda ids: "".join(f"@article{{{rid}, title={{Report {rid}}}}}\n" for rid in ids)
    put(directory, "dedupe.bib", biblio(records))
    put(directory, "queries.txt", "[pubmed]\nfixture\n[scopus]\nfixture\n")
    counts = ["database,retrieved"]
    offset = 0
    for source, total in zip(sources, source_counts):
        log, export = ("log.md", "results.bib") if source == "pubmed" else ("scopus.log", "scopus.bib")
        put(directory, log, f"query: fixture\ndate: 2025-01-02\nretrieved: {total}\ntotal_available: {total}\n")
        put(directory, export, biblio(records[offset:offset + total]))
        counts.append(f"{source},{total}")
        offset += total
    counts.append(f"total,{sum(source_counts)}")
    put(directory, "db_counts.csv", "\n".join(counts) + "\n")
    cli(SEARCH / "search_audit.py", "--root", root, "--round", round_name)


@pytest.fixture
def evidence(tmp_path):
    make_search(tmp_path, "round-01", ["r1", "r2", "r3"], [2, 1], ["pubmed", "scopus"])
    make_search(tmp_path, "round-02", ["r4"], [1], ["pubmed"])
    header = "RecordID,Reviewer1_Decision,Reviewer2_Decision,Final_Decision\n"
    put(tmp_path, "03_screening/round-01/decisions.csv", header + "r1,include,include,include\nr2,include,include,include\nr3,include,include,include\n")
    put(tmp_path, "03_screening/round-02/decisions.csv", header + "r4,include,include,include\n")
    put(tmp_path, "04_fulltext/manifest.csv", "record_id,file_path\nr1,a.pdf\nr2,b.pdf\nr3,c.pdf\nr4,\n")
    put(tmp_path, "04_fulltext/fulltext_decisions.csv", (
        "record_id,FT_Final_Decision,FT_Exclusion_Code\n"
        "r1,include,NONE\nr2,include,NONE\nr3,exclude,P1\nr4,not_retrieved,NOT_RETRIEVED\n"
    ))
    put(tmp_path, "05_extraction/extraction.csv", "record_id,study_id,source_locator\nr1,s1,Table 2\nr2,s1,Table 1\n")
    put(tmp_path, "08_reviews/rob2.csv", "study_id,overall\ns1,Low\n")
    put(tmp_path, "08_reviews/grade_summary.csv", "outcome,certainty,indirectness,reasons\nMortality,HIGH,no concerns,Verified against the trials\n")
    return tmp_path


def test_fulltext_retries_and_requires_adjudication(tmp_path, monkeypatch):
    put(tmp_path, "01_protocol/eligibility.md", "Adults meeting protocol criteria")
    put(tmp_path, "04_fulltext/manifest.csv", "record_id,title,retrieval_status\nr1,Study 1,retrieved\nr2,Study 2,retrieved\nr3,Study 3,retrieved\n")

    def screen(_title, rid, *args, **kwargs):
        if rid == "r1":
            raise RuntimeError("simulated provider error")
        decision = "unclear" if rid == "r3" else ("include" if args_state.reviewer == 1 else "exclude")
        return {"decision": decision, "confidence": "test", "reason": "fixture", "exclusion_code": "P1"}

    monkeypatch.setattr(ai_screen, "screen_fulltext_one", screen)
    monkeypatch.setattr(ai_screen.llm_backend, "record_use", lambda *args, **kwargs: None)
    args_state = SimpleNamespace(project="fixture", reviewer=1, workers=1)
    ai_screen.run_fulltext_screening(args_state, tmp_path)
    args_state.reviewer = 2
    ai_screen.run_fulltext_screening(args_state, tmp_path)
    decisions_path = tmp_path / "04_fulltext/fulltext_decisions.csv"
    with decisions_path.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [row["FT_Final_Decision"] for row in rows] == ["pending"] * 3
    assert rows[0]["FT_Reviewer2_Decision"] == "error"
    rows[1].update(FT_Adjudicated_Decision="include", FT_Adjudication_Reason="Verified against the full report")
    with decisions_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)

    monkeypatch.setattr(ai_screen, "screen_fulltext_one", lambda *a, **k: {
        "decision": "include", "confidence": "test", "reason": "retried", "exclusion_code": "NONE",
    })
    for reviewer in (1, 2):
        args_state.reviewer = reviewer
        ai_screen.run_fulltext_screening(args_state, tmp_path)
    with decisions_path.open(newline="") as handle:
        assert [row["FT_Final_Decision"] for row in csv.DictReader(handle)] == ["include", "include", "pending"]


def test_incomplete_inputs_cannot_validate(tmp_path):
    cli(SEARCH / "search_audit.py", "--root", tmp_path, expected=1)
    manifest = put(tmp_path, "empty.json", "{}")
    cli(END / "hash_artifacts.py", "--root", tmp_path, "--verify", manifest, expected=1)
    for previous, following in (("02", "03"), ("04b", "05"), ("06", "07")):
        cli(END / "validate_stage_transition.py", "--root", tmp_path, "--from-stage", previous,
            "--to-stage", following, expected=2)
    extraction = put(tmp_path, "extraction.csv", "wrong\na\n")
    cli(REPO / "tooling/python/validate_extraction.py", "--csv", extraction,
        "--out-md", tmp_path / "report.md", expected=2)
    put(tmp_path, "projects/validation-bcg/06_analysis/results/summary.csv", "unknown\n123\n")
    cli(REPO / "tooling/python/metadat_integration/validate_pipeline.py", "--project", "validation-bcg",
        "--root", tmp_path, expected=1)


def test_prisma_counts_reports_and_studies_separately(evidence):
    flow = evidence / "flow.md"
    cli(MANUSCRIPT / "prisma_flow.py", "--strict", "--root", evidence, "--out", flow)
    text = flow.read_text()
    assert "- Reports not retrieved: 1" in text
    assert "- Reports assessed for eligibility: 3" in text
    assert "- Reports excluded: 1" in text
    assert "- Reports included: 2" in text
    assert "- Studies included: 1" in text


def test_prisma_accepts_declared_other_source_reports(evidence):
    """#120: a hand-searched report enters at full text; declared, it reconciles instead of failing."""
    decisions = evidence / "04_fulltext/fulltext_decisions.csv"
    decisions.write_text(decisions.read_text() + "r5,include,NONE\n")
    manifest = evidence / "04_fulltext/manifest.csv"
    manifest.write_text(manifest.read_text() + "r5,e.pdf\n")
    extraction = evidence / "05_extraction/extraction.csv"
    extraction.write_text(extraction.read_text() + "r5,s2\n")
    flow = evidence / "flow.md"
    result = subprocess.run([sys.executable, str(MANUSCRIPT / "prisma_flow.py"), "--strict", "--root", str(evidence),
                             "--out", str(flow)], capture_output=True, text=True)
    assert result.returncode != 0 and "in fulltext_decisions.csv only: r5" in result.stdout + result.stderr
    put(evidence, "04_fulltext/other_sources.csv", "record_id,source\nr5,Reference list of a previous NMA\n")
    cli(MANUSCRIPT / "prisma_flow.py", "--strict", "--root", evidence, "--out", flow)
    text = flow.read_text()
    assert "- Reports from other sources (hand-search, citations...): 1" in text
    assert "- Reference list of a previous NMA: 1" in text
    assert "- Studies included: 2" in text
    put(evidence, "04_fulltext/other_sources.csv", "record_id,source\nr5,Hand search\nr1,Hand search\n")
    result = subprocess.run([sys.executable, str(MANUSCRIPT / "prisma_flow.py"), "--strict", "--root", str(evidence),
                             "--out", str(flow)], capture_output=True, text=True)
    assert result.returncode != 0 and "Also found by the database search" in result.stdout + result.stderr


def test_legacy_provider_error_requires_adjudication(evidence):
    put(evidence, "04_fulltext/fulltext_decisions.csv",
        "record_id,FT_Final_Decision,FT_Reviewer1_Decision,FT_Reviewer1_Reason\n"
        "r1,include,include,AI error (defaulting to include)\n")
    cli(END / "validate_stage_transition.py", "--root", evidence, "--from-stage", "04b",
        "--to-stage", "05", expected=2)
    assert "reviewer decisions require documented adjudication" in (
        evidence / "09_qa/stage_transition_report.md"
    ).read_text()


def test_robustness_preserves_grade_and_accepts_round_argument(evidence):
    grade = evidence / "08_reviews/grade_summary.csv"
    before = grade.read_bytes()
    cli(END / "run_robustness_checks.py", "--root", evidence, "--round", "round-01")
    assert grade.read_bytes() == before
    assert (evidence / "09_qa/artifact_hashes.json").is_file()


def test_sensitivity_batch_propagates_failed_children(tmp_path):
    stub = put(tmp_path, "Rscript", "#!/bin/sh\nexit 42\n")
    stub.chmod(0o755)
    script = REPO / "ma-network-meta-analysis/assets/r/nma_15_run_sensitivity.sh"
    run = subprocess.run(["bash", str(script)], cwd=tmp_path, capture_output=True, text=True,
                         env={**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}", "JOBS": "2"})
    assert run.returncode == 1, run.stdout + run.stderr
    assert "FAIL fixed" in run.stderr and "FAIL hn05" in run.stderr


def test_submission_gate_current_snapshot(evidence):
    put(evidence, ".ma_meta.json", '{"quality_mode":"strict"}')
    put(evidence, "01_protocol/pico.yaml", """registration:
  status: not_registered
  date: 2025-01-01
analysis_type:
  confirmed: pairwise
estimand:
  summary_measure: RR
sensitivity_scenarios:
  alternative: tables/effects.csv
superseded_search_rounds:
  round-00:
    replacement: round-01
    reason: The original PubMed export was incomplete.
analysis_plan:
  outcomes:
    - name: Mortality
      measure: RR
      mid: none
      mid_reason: Fixture without a prespecified MID
  timepoints:
    applicable: false
    reason: Single assessment
  harms_outcomes: none
  harms_reason: Fixture without harms outcomes
  restrictions: []
  software: R 4.5.1, meta 8.2-1
""")
    put(evidence, "02_search/round-00/log.md", "Failed query retained for provenance")
    put(evidence, "02_search/round-03/queries.txt", "Unexecuted update plan")
    for name in ("eligibility", "search-plan", "outcomes"):
        put(evidence, f"01_protocol/{name}.md", f"Prespecified {name}\n")
    put(evidence, "06_analysis/renv.lock", '{"R":{"Version":"4.5.1"},"Packages":{"meta":{"Version":"8.2-1"}}}')
    table = put(evidence, "06_analysis/tables/effects.csv", "outcome,RR,lo,hi\nMortality,0.75,0.60,0.90\nOther,1.25,1.1,1.4\n")
    extraction_md5 = hashlib.md5((evidence / "05_extraction/extraction.csv").read_bytes()).hexdigest()
    put(evidence, "06_analysis/analysis_inputs.csv",  # what mp_record_inputs.R writes (stage assertion A06.1)
        f"run,input,md5,recorded_at\nfit.R,05_extraction/extraction.csv,{extraction_md5},2025-01-03T10:00:00+0000\n")
    results = put(evidence, "07_manuscript/03_results.qmd", "<!-- claim:C01 -->\n\nMortality RR was 0.75 (95% CI 0.60 to 0.90).\n\nAnalyses used R 4.5.1 and the meta package version 8.2-1.\n")
    claim = put(evidence, "07_manuscript/result_claims.csv", "")
    row = dict(claim_id="C01", outcome="Mortality", effect_measure="RR", effect_estimate="0.75", ci="0.60 to 0.90",
               source_row='{"outcome":"Mortality"}', source_columns='{"estimate":"RR","lower":"lo","upper":"hi"}',
               table_ref="../06_analysis/tables/effects.csv")
    with claim.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=row)
        writer.writeheader()
        writer.writerow(row)
    put(evidence, "07_manuscript/author_statements.md", "\n\n".join(
        f"## {name}\nCompleted statement." for name in
        ("Author Contributions", "Funding", "Conflicts of Interest")
    ) + "\n\n## Data Availability\nData and code are available at https://github.com/example/fixture.")
    subitems = {10: "ab", 13: "abcdef", 16: "ab", 20: "abcd", 23: "abcd", 24: "abc"}
    put(evidence, "07_manuscript/prisma_checklist.md", "| Item | Status | Location |\n" + "".join(
        f"| {n}{suffix} | Reported | Manuscript section {n} |\n"
        for n in range(1, 28) for suffix in subitems.get(n, ("",))
    ))
    index = put(evidence, "07_manuscript/index.qmd", (
        "---\ntitle: Submission fixture\nformat: html\n---\n\n"
        "{{< include 03_results.qmd >}}\n"
    ))
    quarto = shutil.which("quarto")
    if quarto is None:
        pytest.skip("Quarto is required to exercise the clean submission render")
    render = subprocess.run([quarto, "render", index.name, "--to", "html"], cwd=index.parent,
                            capture_output=True, text=True, timeout=90)
    assert render.returncode == 0, render.stdout + render.stderr
    digest = cli(END / "hash_artifacts.py", "--root", evidence, "--render-digest").strip()
    put(evidence, "09_qa/render_validation.json", json.dumps({"sha256": digest, "formats": ["html"], "quarto": "fixture"}))
    digest = cli(END / "hash_artifacts.py", "--root", evidence, "--review-digest").strip()
    review = {"reviewed_inputs_sha256": digest, "pipeline_commit": "a" * 40, "journal": "Fixture Journal",
              "formats": ["html"], "reviews": {}}
    for area in ("methods", "eligibility", "extraction", "certainty", "claims", "figures", "replay", "submission"):
        review["reviews"][area] = {"reviewer": "Fixture Reviewer", "date": "2025-01-03", "verdict": "pass", "evidence": "Fixture review"}
    put(evidence, "09_qa/submission_review.json", json.dumps(review))
    cli(END / "hash_artifacts.py", "--root", evidence)
    args = ["--root", evidence, "--out-json", "09_qa/verdict.json"]
    cli(END / "final_qa_report.py", *args)
    cli(END / "final_qa_report.py", *args)
    assert json.loads((evidence / "09_qa/verdict.json").read_text())["passed"]

    results.write_text(results.read_text().replace("0.75", "1.25"))
    table.write_text(table.read_text().replace("1.25", "1.24"))
    cli(END / "final_qa_report.py", *args, expected=2)
    checks = json.loads((evidence / "09_qa/verdict.json").read_text())["checks"]
    for label in ("Claim-to-source consistency", "Artifact manifest", "Dated review and replay evidence", "Journal renders"):
        assert checks[label], label
