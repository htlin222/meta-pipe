"""Regression tests for round 4 of the audit: GRADE suggestions, QA scripts, build and gates.

Each test reproduces one finding: a script that finished without an error while its result
was wrong, was never computed, or a check that passed on input it should have refused.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
AUTO_GRADE = REPO / "ma-peer-review" / "scripts" / "auto_grade_suggestion.py"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _run(script: Path, *args: str, **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *map(str, args)], capture_output=True, text=True,
                          timeout=120, **kwargs)


def _put(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# ------------------------------------------------------------------ 1-3. GRADE suggestions

grade = _load("auto_grade_suggestion_r4", AUTO_GRADE)
ROB_ALL_SOME = {"n_studies": 5, "n_high_risk": 0, "n_some_concerns": 5, "n_low_risk": 0, "pct_high_risk": 0}


def _grade_row(tmp_path: Path, outcome: dict, rob: dict) -> dict:
    sheet = _put(tmp_path, "grade.csv", "outcome_id,outcome_name,design,risk_of_bias,indirectness\n"
                                        "os,Overall survival,RCT,,\n")
    stats = _put(tmp_path, "stats.json", json.dumps({"outcomes": {"os": outcome}, "rob2_summary": rob}))
    done = _run(AUTO_GRADE, "--grade", sheet, "--stats", stats, "--out-csv", tmp_path / "o.csv",
                "--out-md", tmp_path / "o.md", "--out-detailed-md", tmp_path / "d.md")
    assert done.returncode == 0, done.stderr
    return next(csv.DictReader((tmp_path / "o.csv").open(encoding="utf-8")))


def test_grade_domain_nobody_assessed_is_not_written_as_not_serious(tmp_path):
    """Indirectness is never computed, yet the sheet got indirectness = 'Not serious'.

    So did publication bias with 5 studies ('NOT ASSESSED by test') and a missing interval.
    The suggested level counted those domains as clean: it is now marked as an upper bound.
    """
    outcome = {"effect_measure": "HR", "ci_lower": 0.6, "ci_upper": 0.9, "total_events": 500,
               "i_squared": 10.0, "egger_p": 0.01, "k_studies": 5}
    rob = {"n_studies": 5, "n_high_risk": 0, "n_some_concerns": 1, "n_low_risk": 4, "pct_high_risk": 0}
    row = _grade_row(tmp_path, outcome, rob)
    assert row["indirectness"] == "Not assessed" and row["indirectness_downgrade"] == "Not assessed"
    assert row["publication_bias_downgrade"] == "Not assessed"
    assert row["risk_of_bias"] == "Not serious" and row["imprecision_downgrade"] == "Not serious"
    assert row["suggested_certainty"] == "High (upper bound)"
    assert "NOT ASSESSED" in row["suggested_notes"] and "indirectness, publication_bias" in row["suggested_notes"]
    assert "upper bound; not assessed: indirectness, publication_bias" in (tmp_path / "d.md").read_text(encoding="utf-8")

    assert grade._suggest_indirectness().label == "Not assessed"
    assert grade._suggest_imprecision({"effect_measure": "RR"}).label == "Not assessed"
    assert grade._suggest_inconsistency({}).label == "Not assessed"
    assert grade._suggest_risk_of_bias({}).label == "Not assessed"
    # a downgrade is still a downgrade
    assert grade._suggest_publication_bias({"egger_p": 0.01, "k_studies": 12}).label == "Serious"


def test_grade_all_some_concerns_is_not_called_low_risk_of_bias(tmp_path):
    """0/5 high, 5/5 some concerns, 0/5 low gave 'Majority of studies at low risk of bias'."""
    s = grade._suggest_risk_of_bias(ROB_ALL_SOME)
    assert "Majority of studies at low risk" not in s.rationale
    assert s.rationale.startswith("NOT DECIDED") and "only 0/5 at low risk" in s.rationale
    assert s.downgrade == 0 and s.label == "Not assessed"
    # 2 low of 5 is not a majority either; 3 of 5 is
    two = dict(ROB_ALL_SOME, n_some_concerns=3, n_low_risk=2)
    assert grade._suggest_risk_of_bias(two).label == "Not assessed"
    three = dict(ROB_ALL_SOME, n_some_concerns=2, n_low_risk=3)
    ok = grade._suggest_risk_of_bias(three)
    assert ok.label == "Not serious" and "Majority of studies at low risk of bias (3/5)" in ok.rationale
    # the rules for high-risk studies are unchanged
    high = {"n_studies": 5, "n_high_risk": 2, "n_some_concerns": 3, "n_low_risk": 0, "pct_high_risk": 40.0}
    assert grade._suggest_risk_of_bias(high).downgrade == -1
    assert grade._suggest_risk_of_bias(dict(ROB_ALL_SOME, n_studies=0, n_some_concerns=0)).label == "Not assessed"

    outcome = {"effect_measure": "HR", "ci_lower": 0.6, "ci_upper": 0.9, "total_events": 500, "i_squared": 10.0}
    row = _grade_row(tmp_path, outcome, ROB_ALL_SOME)
    assert row["risk_of_bias"] == "Not assessed" and "risk_of_bias" in row["suggested_notes"]


def test_grade_egger_p_value_is_not_read_when_the_study_count_is_unknown():
    """egger_p = 0.01 with no k_studies downgraded as if 10 or more studies were present."""
    unknown = grade._suggest_publication_bias({"egger_p": 0.01})
    assert unknown.downgrade == 0 and unknown.label == "Not assessed"
    assert "number of studies is unknown" in unknown.rationale
    # and a non-significant P value is no reassurance either
    calm = grade._suggest_publication_bias({"egger_p": 0.71})
    assert calm.label == "Not assessed" and "No funnel-plot asymmetry detected" not in calm.rationale
    # with the count the rules are as before
    assert grade._suggest_publication_bias({"egger_p": 0.01, "k_studies": 12}).downgrade == -1
    assert grade._suggest_publication_bias({"egger_p": 0.71, "k_studies": 12}).label == "Not serious"
    assert grade._suggest_publication_bias({"egger_p": 0.01, "k_studies": 5}).downgrade == 0


# ------------------------------------------------------------------ 4. methods gate, Stage 08

METHODS_GATE = REPO / "ma-end-to-end" / "scripts" / "methods_gate.py"


@pytest.mark.parametrize("table, expected", [
    ("outcome,comparison,certainty,indirectness\n", "has no rows"),
    ("outcome,comparison,certainty,indirectness\n,,,\n", "has no rows"),
    ("outcome,comparison,certainty,indirectness\nOS,A vs B,High,Not assessed\n", "indirectness not rated"),
    ("outcome,comparison,certainty,indirectness\nOS,A vs B,High,TBD\n", "indirectness not rated"),
])
def test_methods_gate_fails_a_grade_table_with_nothing_rated(tmp_path, table, expected):
    """A header-only grade_summary.csv passed Stage 08: there was no row to find fault with.

    'Not assessed' (what auto_grade_suggestion.py writes for indirectness) counted as a rating.
    """
    _put(tmp_path, "01_protocol/pico.yaml", "pico:\n  population: adults\n")
    _put(tmp_path, "08_reviews/grade_summary.csv", table)
    done = _run(METHODS_GATE, "--root", tmp_path, "--stage", "08")
    assert done.returncode == 1, done.stdout + done.stderr
    assert "Certainty ratings — FAIL" in done.stdout and expected in done.stdout


def test_methods_gate_still_passes_a_rated_grade_table(tmp_path):
    _put(tmp_path, "01_protocol/pico.yaml", "pico:\n  population: adults\n")
    _put(tmp_path, "08_reviews/grade_summary.csv",
         "outcome,comparison,certainty,indirectness\nOS,A vs B,High,Not serious\n")
    done = _run(METHODS_GATE, "--root", tmp_path, "--stage", "08")
    assert done.returncode == 0 and "Certainty ratings — PASS" in done.stdout


# ------------------------------------------------------------------ 5. reporting checklist

CHECKLIST = REPO / "ma-publication-quality" / "scripts" / "check_reporting_completion.py"
CHECKLIST_HEAD = "# PRISMA\n\n| Item # | Checklist Item | Manuscript Location | Status | Notes |\n| --- | --- | --- | --- | --- |\n"


def _checklist(rows: dict[int, tuple[str, str, str]] | None = None, items=range(1, 28)) -> str:
    rows = rows or {}
    lines = []
    for n in items:
        location, status, notes = rows.get(n, ("Methods, paragraph 2", "✅", ""))
        lines.append(f"| {n} | Item {n} | {location} | {status} | {notes} |")
    return CHECKLIST_HEAD + "\n".join(lines) + "\n"


@pytest.mark.parametrize("text, expected", [
    (_checklist({1: ("TBD", "No", ""), 2: ("TODO", "Not reported", "")}), "PRISMA incomplete rows: 1 (status 'No'), 2 (status 'Not reported')"),
    (_checklist({5: ("TBD", "✅", "")}), "5 (no manuscript location (TBD))"),
    (_checklist({7: ("", "N/A", "")}), "7 (N/A without a reason)"),
    (_checklist({27: ("Statements", "⚠️", "")}), "27 (status '⚠️')"),
    (_checklist(items=range(1, 20)), "PRISMA items not in the checklist: 20, 21, 22, 23, 24, 25, 26, 27"),
    ("# PRISMA checklist\n\nto do\n", "no table with Status and Location columns"),
    (CHECKLIST_HEAD, "no checklist items"),
])
def test_reporting_checklist_is_not_complete_on_placeholders_or_an_empty_file(tmp_path, text, expected):
    """Any non-empty cell passed ('TBD', 'No'), and a file without a table was 'complete'."""
    prisma = _put(tmp_path, "prisma_checklist.md", text)
    out = tmp_path / "audit.md"
    done = _run(CHECKLIST, "--prisma", prisma, "--out", out)
    assert done.returncode == 2, done.stdout + done.stderr
    report = out.read_text(encoding="utf-8")
    assert expected in report and "All reporting checklists complete" not in report


def test_reporting_checklist_passes_when_every_item_is_located(tmp_path):
    prisma = _put(tmp_path, "prisma_checklist.md",
                  _checklist({12: ("", "N/A", "No effect measure for a qualitative outcome"), 3: ("Introduction", "Yes", "")}))
    moose = _put(tmp_path, "moose.md", _checklist(items=range(1, 6)))
    out = tmp_path / "audit.md"
    done = _run(CHECKLIST, "--prisma", prisma, "--moose", moose, "--out", out)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "All reporting checklists complete" in out.read_text(encoding="utf-8")
    # an incomplete MOOSE checklist fails on its own
    _put(tmp_path, "moose.md", _checklist({2: ("Methods", "Partial", "")}, items=range(1, 6)))
    assert _run(CHECKLIST, "--prisma", prisma, "--moose", moose, "--out", out).returncode == 2


# ------------------------------------------------------------------ 6. claim audit

CLAIM_AUDIT = REPO / "ma-publication-quality" / "scripts" / "claim_audit.py"
claim_audit = _load("claim_audit_r4", CLAIM_AUDIT)


@pytest.mark.parametrize("rating, level", [
    ("(⊕⊕◯◯)", 2), ("⊕○○○", 1), ("⊕⊕⊕⊝", 3), ("⊕⊕⊖⊖", 2),
    ("low-certainty evidence", 2), ("Very low certainty", 1), ("the certainty of evidence was low", 2),
    ("quality of the evidence was rated as very low", 1), ("GRADE: moderate", 3), ("certainty (low)", 2),
])
def test_claim_audit_reads_certainty_written_as_other_glyphs_or_in_words(rating, level):
    """Only ⊕ followed by ⊖ was a rating: '⊕⊕◯◯ ... conclusive and robust' raised nothing."""
    assert [found[1] for found in claim_audit.find_grade_ratings(rating)] == [level]
    text = f"Survival improved; {rating}. These findings are conclusive.\n"
    issues = claim_audit.check_grade_consistency(text, "", "")
    assert [i["type"] for i in issues] == ["GRADE_INCONSISTENCY"] and issues[0]["location"] == "Abstract"


@pytest.mark.parametrize("text", [
    "High-certainty evidence (⊕⊕⊕⊕) gives conclusive and robust results.",
    "Risk of bias was low and heterogeneity was low; the certainty was high. Results were robust.",
    "The confidence interval was moderate in width; conclusive trials are needed.",
])
def test_claim_audit_does_not_take_other_words_for_a_low_rating(text):
    assert claim_audit.find_grade_ratings(text) == []
    assert claim_audit.check_grade_consistency(text, "", "") == []


def test_claim_audit_exits_non_zero_on_critical_or_high_issues(tmp_path):
    """'This proves ...' (CRITICAL) was written to the report and the script exited 0."""
    abstract = _put(tmp_path, "a.qmd", "Survival improved (HR 0.80). Certainty was low (⊕⊕◯◯) but the results are robust.\n")
    results = _put(tmp_path, "r.qmd", "Survival improved (HR 0.80).\n")
    out = tmp_path / "audit.md"
    done = _run(CLAIM_AUDIT, "--abstract", abstract, "--results", results, "--out", out)
    assert done.returncode == 1, done.stdout + done.stderr
    report = out.read_text(encoding="utf-8")
    # "low (⊕⊕◯◯)" is one rating written twice: one issue, not two
    assert report.count("GRADE_INCONSISTENCY") == 1 and "**High**: 1" in report

    _put(tmp_path, "r.qmd", "Survival improved (HR 0.80). This proves the benefit.\n")
    _put(tmp_path, "a.qmd", "Survival improved (HR 0.80).\n")
    done = _run(CLAIM_AUDIT, "--abstract", abstract, "--results", results, "--out", out)
    assert done.returncode == 1 and "**Critical**: 1" in out.read_text(encoding="utf-8")

    # nothing above MODERATE: exit 0
    _put(tmp_path, "r.qmd", "Survival improved (HR 0.80), which led to a label change.\n")
    done = _run(CLAIM_AUDIT, "--abstract", abstract, "--results", results, "--out", out)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "**Moderate**: 1" in out.read_text(encoding="utf-8")


# ------------------------------------------------------------------ 8. manuscript build, step 1

BUILD_INDEX = """---
title: "Fixture review"
bibliography: references.bib
---

## Methods

We followed PRISMA 2020 [@Page2021].

{{< include _generated/results_snippets.md >}}
"""
BUILD_BIB = """@article{Page2021,
  author = {Page, Matthew J.},
  title = {The PRISMA 2020 statement},
  journal = {BMJ},
  year = {2021},
  doi = {10.1136/bmj.n71}
}
"""


def _build_fixture(tmp_path: Path):
    """A one-project repository whose module folders are links to this checkout."""
    repo = tmp_path / "repo"
    repo.mkdir()
    for name in ("ma-manuscript-quarto", "ma-end-to-end", "ma-publication-quality", "tooling"):
        (repo / name).symlink_to(REPO / name, target_is_directory=True)
    project = repo / "projects/fixture"
    manuscript = project / "07_manuscript"
    _put(manuscript, "index.qmd", BUILD_INDEX)
    _put(manuscript, "references.bib", BUILD_BIB)
    snippet = _put(project, "06_analysis/manuscript_snippets/robustness_main_results.md", "The pooled RR was 0.80.\n")
    # MA_PIPE_ROOT: collect_snippets.py resolves the links and would look in this checkout
    # lengths are not under test: the check runs (a missing benchmark fails the build) against a range any text meets
    _put(manuscript, "01_introduction.qmd", "# Introduction\n\nA sentence of the introduction.\n")
    bench = _put(tmp_path, "length-benchmark.json", '{"label": "fixture", "papers": [], "summary": {"main_text": [0, 100000]}}')
    env = {**os.environ, "MA_PIPE_ROOT": str(repo), "LENGTH_BENCHMARK": str(bench)}
    script = repo / "ma-manuscript-quarto/scripts/build_manuscript.sh"

    def run():
        return subprocess.run(["bash", str(script), "--project", "fixture"], capture_output=True, text=True,
                              env=env, timeout=300)

    return project, run


def test_build_fails_without_a_manuscript_source(tmp_path):
    """07_manuscript without index.qmd: every check found nothing to fault, ALL CHECKS PASSED."""
    project, run = _build_fixture(tmp_path)
    first = run()
    assert first.returncode == 0 and "ALL CHECKS PASSED" in first.stdout, first.stdout + first.stderr

    (project / "07_manuscript/index.qmd").rename(project / "07_manuscript/_index.qmd")
    second = run()
    assert second.returncode != 0, second.stdout
    assert "ALL CHECKS PASSED" not in second.stdout and "index.qmd not found" in second.stdout


def test_build_fails_when_the_analysis_snippets_cannot_be_collected(tmp_path):
    """collect_snippets.py's exit status was thrown away: the build passed on stale includes.

    A snippet that cannot be read (here Latin-1 bytes, as R writes them in a non-UTF-8 locale)
    stops the collector with a traceback. The build printed the traceback, kept the
    _generated/*.md of the previous build (old numbers) and ended with ALL CHECKS PASSED.
    """
    project, run = _build_fixture(tmp_path)
    manuscript = project / "07_manuscript"
    snippet = project / "06_analysis/manuscript_snippets/robustness_main_results.md"

    first = run()
    assert first.returncode == 0 and "ALL CHECKS PASSED" in first.stdout, first.stdout + first.stderr
    generated = manuscript / "_generated/results_snippets.md"
    assert "RR was 0.80" in generated.read_text(encoding="utf-8")

    snippet.write_bytes("The pooled RR was 0.95 (I\u00b2 = 71%).\n".encode("latin-1"))
    second = run()
    assert "RR was 0.80" in generated.read_text(encoding="utf-8")  # the include is stale
    assert second.returncode != 0, second.stdout
    assert "ALL CHECKS PASSED" not in second.stdout
    assert "collect_snippets.py failed" in second.stdout


# ------------------------------------------------------------------ 10. artifact manifest

HASH_ARTIFACTS = REPO / "ma-end-to-end" / "scripts" / "hash_artifacts.py"


@pytest.mark.parametrize("relative, before, after", [
    ("06_analysis/prisma_spec.yaml", "identified: 120\nincluded: 5\n", "identified: 120\nincluded: 9\n"),
    ("06_analysis/run_analysis.py", "x = 1\n", "x = 2\n"),
    ("06_analysis/settings.json", '{"model": "random"}\n', '{"model": "common"}\n'),
    ("05_extraction/timepoints/timepoint_summary.json", '{"unread": 0}\n', '{"unread": 7}\n'),
    ("08_reviews/analysis_stats.json", '{"outcomes": {"os": {"k_studies": 12}}}\n', '{"outcomes": {"os": {"k_studies": 5}}}\n'),
])
def test_review_digest_changes_when_a_yaml_json_or_python_input_changes(tmp_path, relative, before, after):
    """These files were not in the manifest: they could change after sign-off, same digest, verify 0."""
    _put(tmp_path, "05_extraction/extraction.csv", "study_id,events\ns1,10\n")
    target = _put(tmp_path, relative, before)
    digest = lambda: _run(HASH_ARTIFACTS, "--root", tmp_path, "--review-digest").stdout.strip()
    assert _run(HASH_ARTIFACTS, "--root", tmp_path).returncode == 0
    recorded = digest()
    manifest = json.loads((tmp_path / "09_qa/artifact_hashes.json").read_text(encoding="utf-8"))
    assert relative in {name for files in manifest["files"].values() for name in files}

    target.write_text(after, encoding="utf-8")
    assert len(recorded) == 64 and digest() != recorded
    verify = _run(HASH_ARTIFACTS, "--root", tmp_path, "--verify", tmp_path / "09_qa/artifact_hashes.json")
    assert verify.returncode == 1 and f"Changed artifact: {relative}" in verify.stdout


# ------------------------------------------------------------------ 11. length linter

LENGTH_LINT = REPO / "ma-manuscript-quarto" / "scripts" / "length_lint.py"


def test_length_lint_counts_the_text_of_included_files(tmp_path):
    """`{{< include _generated/results_snippets.md >}}` was skipped: its words were never counted.

    The scaffold's Methods and Results include the paragraphs the analysis scripts write. Here
    the Results hold 40 words in the .qmd and 300 in the include: the linter reported 40.
    """
    words = lambda n: " ".join(["word"] * n) + "."
    for name, title in (("01_introduction.qmd", "Introduction"), ("02_methods.qmd", "Methods"),
                        ("04_discussion.qmd", "Discussion")):
        _put(tmp_path, name, f"# {title}\n\n{words(50)}\n")
    _put(tmp_path, "03_results.qmd", f"# Results\n\n{words(40)}\n\n{{{{< include _generated/results_snippets.md >}}}}\n")
    _put(tmp_path, "_generated/results_snippets.md",
         "<!-- generated by collect_snippets.py -->\n\n### Robustness\n\n" + words(100) + "\n\n" + words(200) + "\n")
    out = tmp_path / "lint.json"
    done = _run(LENGTH_LINT, "--dir", tmp_path, "--json", out)
    assert done.returncode in (0, 1), done.stderr      # 1: these short sections are outside the range
    measured = json.loads(out.read_text(encoding="utf-8"))["paragraphs"]
    assert measured["Results"] == [40, 100, 200]
    assert measured["Methods"] == [50]
    rows = {line.split("|")[1].strip(): line.split("|")[2].strip() for line in done.stdout.splitlines()
            if line.startswith("| ")}
    assert rows["Results words"] == "340" and rows["Main text words (Introduction to Discussion)"] == "490"

    # an include that does not exist is an error, not zero words
    _put(tmp_path, "03_results.qmd", "# Results\n\n" + words(40) + "\n\n{{< include _generated/missing.md >}}\n")
    done = _run(LENGTH_LINT, "--dir", tmp_path, "--json", out)
    assert done.returncode == 2 and "missing.md" in done.stderr


# ------------------------------------------------------------------ 12. PDF layout audit

PDF_AUDIT = REPO / "ma-publication-quality" / "scripts" / "pdf_layout_audit.py"


def test_pdf_layout_audit_does_not_pass_a_pdf_without_text(tmp_path):
    """Every check reads glyph boxes. A PDF of page images has none, and was reported as PASS."""
    from PIL import Image, ImageDraw

    page = Image.new("RGB", (612, 792), "white")
    ImageDraw.Draw(page).text((40, 40), "Table 1 (a picture of text)", fill="black")
    pdf = tmp_path / "index.pdf"
    page.save(pdf, save_all=True, append_images=[page.copy()])
    report = tmp_path / "audit.json"
    done = _run(PDF_AUDIT, "--pdf", pdf, "--json", report)
    assert done.returncode == 1, done.stdout + done.stderr
    assert "PDF layout audit: FAIL" in done.stdout and "no text" in done.stdout
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["status"] == "FAIL" and data["fail"] >= 1

    # the Stage 10 report reads the same audit
    sys.path.insert(0, str(REPO / "ma-end-to-end" / "scripts"))
    sys.path.insert(0, str(REPO / "ma-publication-quality" / "scripts"))
    import final_qa_report

    project = tmp_path / "project"
    (project / "07_manuscript").mkdir(parents=True)
    pdf.rename(project / "07_manuscript/index.pdf")
    issues = final_qa_report.pdf_layout_issues(project)
    assert len(issues) == 1 and "no text could be read" in issues[0]
