"""Stage assertions: a clean project passes, and every assertion fires on its seeded defect.

`test_every_assertion_has_a_defect` fails when an assertion is added to the catalogue
without a defect here, so no check can exist untested or silently stop firing.
"""

from __future__ import annotations

import csv
import hashlib
import os
import re
import shutil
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
    record_inputs(root, "02_effect_sizes.R", "05_extraction/extraction.csv")
    put(root, "06_analysis/tables/effects.csv", "outcome,hr\nMortality,0.9\n")
    return root


def record_inputs(root, run, *inputs):
    """What tooling/r/mp_record_inputs.R writes after a run (tested against R below)."""
    rows = "".join(f'"{run}","{rel}","{hashlib.md5((root / rel).read_bytes()).hexdigest()}","2025-01-03T10:00:00+0000"\n'
                   for rel in inputs)
    put(root, "06_analysis/analysis_inputs.csv", '"run","input","md5","recorded_at"\n' + rows)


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
    "A05.4": lambda r: put(r, EXTRACT, (r / EXTRACT).read_text().replace("source_locator\n", "source_locator,pcr_ct\n", 1)
                           .replace("Table 2\n", "Table 2,12\n").replace("Figure 3\n", "Figure 3,4\n")),
    "A06.1": lambda r: _set(r / EXTRACT, "r2", hr="1.20"),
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
    result["06"]["status"] = result["08"]["status"] = result["09"]["status"] = "not reached"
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


def test_new_projects_get_gate_version_2(tmp_path):
    sys.path.insert(0, str(REPO / "tooling/python"))
    from project_meta import load_project_meta, write_project_meta
    write_project_meta(tmp_path, "fixture", "strict")
    assert load_project_meta(tmp_path)["gate_version"] == 2
    old = tmp_path / "old"
    put(old, ".ma_meta.json", '{"project_name": "old", "quality_mode": "strict"}')
    write_project_meta(old, "old", "strict")
    assert "gate_version" not in load_project_meta(old)


# ---------------------------------------------------------------- column roles (A05.2 / A05.4)

@pytest.mark.parametrize("column,role", [
    ("eI", "events"), ("nC", "arm_n"), ("event1", "events"), ("n2", "arm_n"), ("events_a", "events"),
    ("n_randomized", "arm_n"), ("TE", "free"), ("seTE", "spread"), ("log_hr", "free"), ("logrr", "free"),
    ("hr", "ratio"), ("or_95", "ratio"), ("pct_response", "percent"), ("p_value", "pvalue"),
    ("median_followup_months", "free"), ("pmid", "free"), ("year", "free"),
])
def test_name_rules(column, role):
    assert sa.classify([column])[column]["role"] == role


def test_ci_bounds_pair_with_their_estimate_and_events_with_their_arm():
    roles = sa.classify(["hr", "hr_lower", "hr_upper", "events_a", "n_a", "events_b", "n_b"])
    assert roles["hr_lower"] == {"role": "ci_lower", "of": "hr"}
    assert roles["events_a"]["denominator"] == "n_a" and roles["events_b"]["denominator"] == "n_b"
    row = {"hr": "0.8", "hr_lower": "-0.1", "hr_upper": "0.9", "events_a": "40", "n_a": "30", "events_b": "5", "n_b": "80"}
    issues = sa.numeric_issues(list(row), [row])
    assert any("events_a=40 exceeds the arm size 30" in i for i in issues), issues   # 40 < n_b: max() missed it
    assert any("hr_lower=-0.1 is a ratio" in i for i in issues), issues


def test_unusual_column_is_reported_not_skipped(project):
    DEFECTS["A05.4"](project)
    issues = [i for i in sa.run(project, ["05"], False)["05"]["issues"] if i.startswith("A05.4")]
    assert issues and "pcr_ct" in issues[0]


def test_declared_role_brings_column_under_the_checks(project):
    DEFECTS["A05.4"](project)
    put(project, "05_extraction/column_roles.yaml", "columns:\n  pcr_ct: {role: events, denominator: n_randomized}\n")
    assert sa.run(project, ["05"], False)["05"]["status"] == "PASS"
    _set(project / EXTRACT, "r2", pcr_ct="51")
    assert any("pcr_ct=51 exceeds the arm size 50" in i for i in sa.run(project, ["05"], False)["05"]["issues"])


def test_bad_declaration_fails(project):
    put(project, "05_extraction/column_roles.yaml", "columns:\n  hr: hazard\n")
    assert any(i.startswith("A05.4") and "role must be one of" in i for i in sa.run(project, ["05"], False)["05"]["issues"])


# ---------------------------------------------------------------- risk of bias by study (A08.2)

def _rob(project, body):
    put(project, "08_reviews/rob2.csv", "study_id,overall\n" + body)
    return sa.run(project, ["08"], False)["08"]["issues"]


def test_rob_matches_names_written_differently(project):
    _set(project / EXTRACT, "r1", study_id="KEYNOTE-522")
    assert _rob(project, "Keynote 522 (Schmid 2020),Low\nS2,High\n") == []


def test_rob_reports_which_study_is_missing_and_which_row_is_unknown(project):
    issues = _rob(project, "s1,Low\ns9,Low\n")
    assert any("'s9' is not an included study" in i for i in issues), issues
    assert any("no risk-of-bias judgement for 1 of 2 included studies: s2" in i for i in issues), issues


def test_rob_count_alone_no_longer_passes(project):
    assert _rob(project, "s1,Low\ns1-duplicate-label,Low\nother,Low\n")  # 3 rows for 2 studies, s2 missing


def test_rob_alias_from_study_map(project):
    put(project, "05_extraction/study_map.csv", "study_id,alias\ns2,GeparNuevo\n")
    assert _rob(project, "s1,Low\nGeparNuevo,Some concerns\n") == []


# ---------------------------------------------------------------- analysis staleness (A06.1)

def test_analysis_without_input_record_fails(project):
    (project / "06_analysis/analysis_inputs.csv").unlink()
    assert sa.run(project, ["06"], True)["06"]["status"] == "FAIL"


def test_analysis_must_read_extraction_data(project):
    record_inputs(project, "x.R", "08_reviews/rob2.csv")
    assert any("no recorded run read a 05_extraction file" in i for i in sa.run(project, ["06"], False)["06"]["issues"])


def test_deleted_input_is_stale(project):
    record_inputs(project, "nma_15_bayes_armlevel.R:main", "05_extraction/extraction.csv", "08_reviews/rob2.csv")
    (project / "08_reviews/rob2.csv").unlink()
    issues = sa.run(project, ["06"], False)["06"]["issues"]
    assert issues == ["A06.1 nma_15_bayes_armlevel.R:main is stale: 08_reviews/rob2.csv (deleted)"]


@pytest.mark.skipif(not shutil.which("Rscript"), reason="needs R")
def test_r_helper_records_what_the_assertion_checks(project):
    (project / "06_analysis/analysis_inputs.csv").unlink()
    script = put(project, "06_analysis/fit.R",
                 'source(Sys.getenv("MP_RECORD_INPUTS"))\n'
                 'mp_record_inputs("../05_extraction/extraction.csv", run = "main")\n'
                 'mp_record_inputs(c("../05_extraction/extraction.csv", "../08_reviews/rob2.csv"), run = "sens")\n'
                 'mp_record_inputs("../05_extraction/extraction.csv", run = "sens")\n')
    env = {**os.environ, "MP_RECORD_INPUTS": str(REPO / "tooling/r/mp_record_inputs.R")}
    subprocess.run([shutil.which("Rscript"), script.name], cwd=script.parent, env=env, check=True, capture_output=True)
    with (project / "06_analysis/analysis_inputs.csv").open() as handle:
        rows = list(csv.DictReader(handle))
    assert [(r["run"], r["input"]) for r in rows] == [("fit.R:main", "05_extraction/extraction.csv"),
                                                      ("fit.R:sens", "05_extraction/extraction.csv")]
    assert sa.run(project, ["06"], False)["06"]["status"] == "PASS"
    _set(project / EXTRACT, "r1", events="31")
    issues = sa.run(project, ["06"], False)["06"]["issues"]
    assert len(issues) == 2 and all("05_extraction/extraction.csv (changed after" in i for i in issues)


def test_r_templates_record_their_inputs():
    templates = [p for d in ("ma-meta-analysis/assets/r", "ma-network-meta-analysis/assets/r")
                 for p in (REPO / d).glob("*.R")
                 if re.search(r"read_csv\(|read\.csv\(", p.read_text()) and "05_extraction" in p.read_text()]
    assert templates
    for path in templates:
        assert "mp_record_inputs(" in path.read_text(), f"{path.name} reads extraction data without recording it"
