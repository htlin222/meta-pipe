"""Stage assertions: a clean project passes, and every assertion fires on its seeded defect.

`test_every_assertion_has_a_defect` fails when an assertion is added to the catalogue
without a defect here, so no check can exist untested or silently stop firing.
"""

from __future__ import annotations

import csv
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
END = REPO / "ma-end-to-end/scripts"
SEARCH = REPO / "ma-search-bibliography/scripts"
sys.path.insert(0, str(END))

import stage_assertions as sa  # noqa: E402


def put(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def edit_csv(path, change):
    with path.open(newline="") as handle:
        reader = csv.DictReader(handle)
        fields, rows = list(reader.fieldnames), list(reader)
    rows = change(rows) or rows
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


RECORDS = ["r1", "r2", "r3", "r4", "r5", "r6"]


@pytest.fixture
def project(tmp_path):
    root = tmp_path
    put(root, "01_protocol/pico.yaml", "analysis_type:\n  confirmed: pairwise\n")
    d = root / "02_search/round-01"
    bib = lambda ids: "".join(f"@article{{{r}, title={{Report {r}}}}}\n" for r in ids)
    put(d, "dedupe.bib", bib(RECORDS))
    put(d, "queries.txt", "[pubmed]\nfixture\n[scopus]\nfixture\n")
    put(d, "log.md", "query: fixture\ndate: 2025-01-02\nretrieved: 4\ntotal_available: 4\n")
    put(d, "results.bib", bib(RECORDS[:4]))
    put(d, "scopus.log", "query: fixture\ndate: 2025-01-02\nretrieved: 3\ntotal_available: 3\n")
    put(d, "scopus.bib", bib(RECORDS[3:]))
    put(d, "db_counts.csv", "database,retrieved\npubmed,4\nscopus,3\ntotal,7\n")
    subprocess.run([sys.executable, str(SEARCH / "search_audit.py"), "--root", str(root), "--round", "round-01"],
                   check=True, capture_output=True)
    put(root, "03_screening/round-01/decisions.csv",
        "record_id,Reviewer1_Decision,Reviewer2_Decision,Final_Decision\n"
        "r1,include,include,include\nr2,include,include,include\nr3,exclude,exclude,exclude\n"
        "r4,exclude,exclude,exclude\nr5,exclude,include,exclude\nr6,exclude,exclude,exclude\n")
    put(root, "04_fulltext/manifest.csv", "record_id,file_path\nr1,a.pdf\nr2,b.pdf\n")
    put(root, "04_fulltext/fulltext_decisions.csv",
        "record_id,FT_Final_Decision,FT_Exclusion_Code\nr1,include,NONE\nr2,include,NONE\n")
    put(root, "05_extraction/extraction.csv",
        "record_id,study_id,arm,n_randomized,events,hr,hr_lower,hr_upper,source_locator\n"
        "r1,s1,A,100,30,0.80,0.60,0.95,Table 2\nr1,s1,B,100,40,,,,Table 2\n"
        "r2,s2,A,50,10,1.10,0.70,1.60,Figure 3\nr2,s2,B,50,9,,,,Figure 3\n")
    put(root, "08_reviews/grade_summary.csv", "outcome,certainty,reasons\nMortality,moderate,Imprecision\n")
    put(root, "08_reviews/rob2.csv", "study_id,overall\ns1,Low\ns2,Some concerns\n")
    put(root, "07_manuscript/prisma_checklist.md", "| Item | Status | Location |\n|---|---|---|\n"
        + "".join(f"| {n} | Reported | Section {n} |\n" for n in range(1, 28)))
    put(root, "09_qa/readiness.md", "fixture\n")
    return root


def fired(root):
    result = sa.run(root, list(sa.STAGES), skip_unreached=False)
    return {issue.split(" ", 1)[0] for r in result.values() for issue in r["issues"]}, result


def test_clean_project_passes(project):
    ids, result = fired(project)
    assert ids == set(), {st: r["issues"] for st, r in result.items() if r["issues"]}


def _drop_row(path, rid):
    edit_csv(path, lambda rows: [r for r in rows if r["record_id"] != rid])


def _set(path, rid, **values):
    def change(rows):
        for r in rows:
            if r["record_id"] == rid:
                r.update(values)
    edit_csv(path, change)


SCREEN = "03_screening/round-01/decisions.csv"
FT = "04_fulltext/fulltext_decisions.csv"
EXTRACT = "05_extraction/extraction.csv"

DEFECTS = {
    "A02.1": lambda r: (r / "02_search/round-01/search_audit.json").unlink(),
    "A02.2": lambda r: put(r, "02_search/round-01/dedupe.bib",
                           "".join(f"@article{{x{i}, title={{X}}}}\n" for i in range(9))),
    "A03.1": lambda r: _drop_row(r / SCREEN, "r6"),
    "A03.2": lambda r: _set(r / SCREEN, "r4", Reviewer2_Decision=""),
    "A03.3": lambda r: edit_csv(r / SCREEN, lambda rows: [x.update(Reviewer2_Decision="include" if x["Reviewer1_Decision"] == "exclude" else "exclude") for x in rows] and None),
    "A03.4": lambda r: put(r, SCREEN, (r / SCREEN).read_text().replace("Final_Decision\n", "Final_Decision,Resolution\n", 1)),
    "A04.1": lambda r: (put(r, FT, (r / FT).read_text() + "r3,exclude,P1\n"),
                        put(r, "04_fulltext/manifest.csv", (r / "04_fulltext/manifest.csv").read_text() + "r3,c.pdf\n")),
    "A04.2": lambda r: _set(r / FT, "r2", FT_Final_Decision="exclude", FT_Exclusion_Code=""),
    "A04.3": lambda r: edit_csv(r / FT, lambda rows: [x.update(FT_Final_Decision="exclude", FT_Exclusion_Code="P1") for x in rows] and None),
    "A05.1": lambda r: _drop_row(r / EXTRACT, "r2"),
    "A05.2": lambda r: _set(r / EXTRACT, "r1", events="130"),
    "A05.3": lambda r: _set(r / EXTRACT, "r2", source_locator=""),
    "A08.1": lambda r: put(r, "08_reviews/grade_summary.csv", "outcome,certainty,reasons\nMortality,moderate,\n"),
    "A08.2": lambda r: (r / "08_reviews/rob2.csv").unlink(),
    "A09.1": lambda r: (r / "07_manuscript/prisma_checklist.md").unlink(),
    "A09.2": lambda r: put(r, "02_search/round-01/db_counts.csv", "database,retrieved\n"),
}


def test_every_assertion_has_a_defect():
    assert set(DEFECTS) == set(sa.ASSERTIONS)


@pytest.mark.parametrize("aid", sorted(DEFECTS))
def test_defect_fires_its_assertion(project, aid):
    DEFECTS[aid](project)
    ids, result = fired(project)
    assert aid in ids, {st: r["issues"] for st, r in result.items()}
    assert result[sa.ASSERTIONS[aid][0]]["status"] == "FAIL"


@pytest.mark.parametrize("cells,expected", [
    ({"n_randomized": "-3"}, "non-negative"),
    ({"n_randomized": "12.5"}, "whole number"),
    ({"hr": "0.5"}, "outside its CI"),
    ({"hr_lower": "0.99", "hr_upper": "0.70"}, "is above"),
    ({"hr": "-1", "hr_lower": "", "hr_upper": ""}, "must be positive"),
])
def test_numeric_sanity(cells, expected):
    row = {"study_id": "s1", "n_randomized": "100", "events": "30", "hr": "0.8", "hr_lower": "0.6", "hr_upper": "0.95"}
    row.update(cells)
    issues = sa.numeric_issues(list(row), [row])
    assert any(expected in i for i in issues), issues


def test_numeric_sanity_ignores_missing_and_text():
    row = {"study_id": "s1", "n_randomized": "NR", "events": "", "hr": "NA", "p_value": "<0.001"}
    assert sa.numeric_issues(list(row), [row]) == []


def test_unreached_stages_are_not_failed(tmp_path):
    put(tmp_path, "01_protocol/pico.yaml", "analysis_type:\n  confirmed: pairwise\n")
    result = sa.run(tmp_path, list(sa.STAGES), skip_unreached=True)
    assert {r["status"] for r in result.values()} == {"not reached"}


def test_advance_only_blocks_only_when_work_moved_on(project):
    _set(project / EXTRACT, "r1", events="130")  # stage 05 fails
    result = sa.run(project, list(sa.STAGES), skip_unreached=True)
    assert "05" in sa.blocking_stages(result)
    result["08"]["status"] = result["09"]["status"] = "not reached"
    assert sa.blocking_stages(result) == []


def test_catalogue_document_is_current():
    doc = (REPO / "ma-end-to-end/references/assertion-catalogue.md").read_text()
    assert sa.catalogue() in doc, "regenerate: uv run stage_assertions.py --catalogue"


CHECK_STAGE = REPO / "tooling/hooks/check-stage.sh"
HOOK = REPO / "tooling/hooks/methods-gate.sh"


@pytest.fixture
def linked(project):
    link = REPO / "projects" / "zz-stage-assertions-fixture"
    link.symlink_to(project, target_is_directory=True)
    yield link
    link.unlink()


def _bash(*args, stdin=None):
    return subprocess.run(["bash", *map(str, args)], input=stdin, capture_output=True, text=True)


def test_check_stage_enforces_only_for_gate_version_2(project, linked):
    _set(project / EXTRACT, "r1", events="130")
    legacy = _bash(CHECK_STAGE, "--project", linked.name, "05")
    assert legacy.returncode == 0 and "A05.2" in legacy.stderr and "warning" in legacy.stderr
    put(project, ".ma_meta.json", '{"gate_version": 2}')
    enforced = _bash(CHECK_STAGE, "--project", linked.name, "05")
    assert enforced.returncode == 2 and "A05.2" in enforced.stdout


def test_stop_hook_blocks_once_when_work_moved_past_a_failing_stage(project, linked):
    put(project, ".ma_meta.json", '{"gate_version": 2}')
    _drop_row(project / SCREEN, "r6")          # stage 03 fails while 04-09 exist
    first = _bash(HOOK, "--project", linked.name, "--stdin", "--format", "claude-json",
                  stdin='{"stop_hook_active": false}')
    again = _bash(HOOK, "--project", linked.name, "--stdin", "--format", "claude-json",
                  stdin='{"stop_hook_active": true}')
    assert first.returncode == 2 and "A03.1" in first.stderr
    assert again.returncode == 0 and "A03.1" in again.stderr


def test_new_projects_get_current_gate_version(tmp_path):
    sys.path.insert(0, str(REPO / "tooling/python"))
    from project_meta import load_project_meta, write_project_meta
    write_project_meta(tmp_path, "fixture", "strict")
    assert load_project_meta(tmp_path)["gate_version"] == 3
    old = tmp_path / "old"
    put(old, ".ma_meta.json", '{"project_name": "old", "quality_mode": "strict"}')
    write_project_meta(old, "old", "strict")
    assert "gate_version" not in load_project_meta(old)
