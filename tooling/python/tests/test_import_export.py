"""Manual database exports: import_export.py, title-only dedupe, and the AI-use restriction."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

REPO = Path(__file__).resolve().parents[3]
SEARCH = REPO / "ma-search-bibliography/scripts"
TOOLS = REPO / "tooling/python"
TITLE = "Drug A versus placebo for condition B: a randomised trial."


def run(script: Path, *args, env=None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *map(str, args)], capture_output=True, text=True, env=env)


def ebsco(key: str, title: str = TITLE, year: str = "2024", abstract: str = "Short abstract.") -> str:
    """The shape EBSCOhost writes: numeric key, no DOI or PMID, 'null' for missing values."""
    return (f'@article{{{key},\n abstract  = "{abstract}",\n author    = "Lee, A. and Ko, B.",\n'
            f' number    = "null",\n title     = "{title}",\n year      = "{year}",\n'
            f' journal   = "Journal X",\n note      = "",\n pages     = "3307-null",\n}}\n')


RIS = """TY  - JOUR
AN  - CN-001
TI  - Drug A versus placebo
  in adults
AU  - Lee, A.
AU  - Ko, B.
PY  - 2023/05/01/
DO  - https://doi.org/10.1000/ABC.1
C3  - PUBMED 12345,EMBASE 999
ER  - 
"""


@pytest.fixture
def project(tmp_path):
    round_dir = tmp_path / "02_search/round-01"
    round_dir.mkdir(parents=True)
    (round_dir / "queries.txt").write_text('[pubmed]\nq\n\n[cinahl]\nTI "drug A"\n\n[central]\n"drug A":ti\n')
    return tmp_path


def do_import(project, text, *extra, name="export.bib", source="cinahl", expected=1, ai=()):
    path = project / name
    path.write_text(text, encoding="utf-8")
    return run(SEARCH / "import_export.py", "--root", project, "--source", source, "--in-file", path,
               "--search-date", "2026-12-15", "--expected", expected, *ai, *extra)


def read_bib(path: Path) -> dict:
    import bibtexparser
    return {e["ID"]: e for e in bibtexparser.loads(path.read_text(encoding="utf-8")).entries}


def test_ebsco_bibtex_is_normalised_and_passes_the_search_audit(project):
    result = do_import(project, ebsco("111"))
    assert result.returncode == 0, result.stderr
    entry = read_bib(project / "02_search/round-01/cinahl.bib")["cinahl_111"]
    assert entry["pages"] == "3307"
    assert "number" not in entry
    assert entry["ai_use"] == "restricted"
    audit = run(SEARCH / "search_audit.py", "--root", project, "--source", "cinahl")
    assert audit.returncode == 0, audit.stderr
    entries = json.loads((project / "02_search/round-01/search_audit.json").read_text())["databases"]
    assert next(e for e in entries if e["database"] == "cinahl")["status"] == "complete"


def test_output_does_not_depend_on_export_order_and_rerun_is_a_no_op(project, tmp_path):
    a, b = ebsco("111"), ebsco("222", title="Another trial of drug A in children")
    assert do_import(project, a + b, expected=2).returncode == 0
    bib = project / "02_search/round-01/cinahl.bib"
    first = bib.read_bytes()
    assert do_import(project, a + b, expected=2).returncode == 0
    assert bib.read_bytes() == first
    bib.unlink()
    (bib.parent / "cinahl.log").unlink()
    assert do_import(project, b + a, expected=2).returncode == 0
    assert bib.read_bytes() == first


def test_truncated_abstract_is_dropped(project):
    assert do_import(project, ebsco("111", abstract="x" * 999)).returncode == 0
    assert "abstract" not in read_bib(project / "02_search/round-01/cinahl.bib")["cinahl_111"]
    assert "truncated_abstracts_dropped: 1" in (project / "02_search/round-01/cinahl.log").read_text()


def test_ris_fields(project):
    result = do_import(project, RIS, name="export.ris", source="central")
    assert result.returncode == 0, result.stderr
    entry = read_bib(project / "02_search/round-01/central.bib")["central_CN001"]
    assert entry["title"] == "Drug A versus placebo in adults"
    assert entry["author"] == "Lee, A. and Ko, B."
    assert (entry["year"], entry["doi"], entry["pmid"]) == ("2023", "10.1000/abc.1", "12345")


@pytest.mark.parametrize("text, kwargs, message", [
    (ebsco("1"), {"expected": 2}, "2 hits but the export holds 1"),
    (ebsco("1") + ebsco("1"), {"expected": 2}, "more than once"),
    (ebsco("1", title=""), {}, "no title"),
    (RIS.replace("ER  - \n", ""), {"name": "x.ris"}, "no ER line"),
    ("stray\n" + RIS, {"name": "x.ris"}, "outside a record"),
    (ebsco("1"), {"name": "x.csv"}, "unsupported format"),
    (ebsco("1"), {"ai": ("--ai-use", "allowed")}, "--ai-permission"),
])
def test_ambiguous_input_is_refused_and_writes_nothing(project, text, kwargs, message):
    result = do_import(project, text, **kwargs)
    assert result.returncode != 0
    assert message in result.stderr
    assert not (project / "02_search/round-01/cinahl.bib").exists()


def test_query_must_be_recorded(project):
    (project / "02_search/round-01/queries.txt").write_text("[pubmed]\nq\n")
    result = do_import(project, ebsco("1"))
    assert result.returncode != 0 and "[cinahl]" in result.stderr


def run_multi(project, monkeypatch, *extra):
    """Run the multi-database driver with its child scripts recorded instead of executed."""
    monkeypatch.syspath_prepend(str(SEARCH))
    import run_multi_db_search as driver
    commands = []

    def fake_run(cmd):
        commands.append([str(c) for c in cmd])
        if "pubmed_fetch.py" in cmd[1]:
            Path(cmd[cmd.index("--out-bib") + 1]).write_text("")

    monkeypatch.setattr(driver, "run", fake_run)
    monkeypatch.setattr(driver, "load_dotenv", lambda: None)
    monkeypatch.setattr(sys, "argv", ["x", "--root", str(project), "--email", "a@b.c", "--allow-no-pubmed-key",
                                      "--skip-scopus", "--skip-embase", "--skip-cochrane", "--skip-zotero", *extra])
    driver.main()
    return commands


def test_manual_source_is_audited_and_merged(project, monkeypatch):
    assert do_import(project, ebsco("111")).returncode == 0
    commands = run_multi(project, monkeypatch, "--manual-source", "cinahl")
    audit = next(c for c in commands if "search_audit.py" in c[1])
    merge = next(c for c in commands if "multi_db_dedupe.py" in c[1])
    assert audit[-4:] == ["--source", "pubmed", "--source", "cinahl"]
    assert any(arg.endswith("cinahl.bib") for arg in merge)


def test_manual_source_must_be_imported_first(project, monkeypatch):
    with pytest.raises(SystemExit, match="run import_export.py --source cinahl first"):
        run_multi(project, monkeypatch, "--manual-source", "cinahl")


# --------------------------------------------------------------------------- dedupe

def dedupe(tmp_path, *bibs):
    args = []
    for i, text in enumerate(bibs):
        path = tmp_path / f"in{i}.bib"
        path.write_text(text)
        args += ["--in-bib", path]
    result = run(SEARCH / "multi_db_dedupe.py", *args, "--out-bib", tmp_path / "o.bib", "--out-log", tmp_path / "o.log")
    assert result.returncode == 0, result.stderr
    return read_bib(tmp_path / "o.bib"), (tmp_path / "o.log").read_text()


def rec(key, title=TITLE, year="2024", **fields):
    body = "".join(f"  {k} = {{{v}}},\n" for k, v in {"title": title, "year": year, **fields}.items())
    return f"@article{{{key},\n{body}}}\n"


def test_record_without_identifiers_joins_its_identified_copy(tmp_path):
    out, log = dedupe(tmp_path, rec("pm", doi="10.1/a", pmid="1"),
                      rec("cin", year="2025", ai_use="restricted", volume="1", journal="J", author="A", pages="1"))
    assert set(out) == {"pm"}
    assert "title_only_matches: 1" in log and "ai_restricted_records: 0" in log


@pytest.mark.parametrize("left, right", [
    (rec("pm", doi="10.1/a"), rec("cin", year="2020")),                                   # other year
    (rec("pm", title="Breast cancer", doi="10.1/a"), rec("cin", title="Breast cancer")),  # short title
])
def test_weak_title_matches_stay_separate(tmp_path, left, right):
    assert set(dedupe(tmp_path, left, right)[0]) == {"pm", "cin"}


def test_several_candidates_are_kept_and_reported(tmp_path):
    out, log = dedupe(tmp_path, rec("p1", doi="10.1/a") + rec("p2", doi="10.1/b"), rec("cin"))
    assert set(out) == {"p1", "p2", "cin"}
    assert "ambiguous_title_matches (kept, check by hand): cin" in log


def test_unrestricted_copy_wins_over_a_fuller_restricted_one(tmp_path):
    out, _ = dedupe(tmp_path, rec("res", doi="10.1/a", ai_use="restricted", volume="1", journal="J", author="A"),
                    rec("pm", doi="10.1/a"))
    assert set(out) == {"pm"}


# --------------------------------------------------------------------------- AI-use restriction

@pytest.mark.parametrize("batch", [(), ("--batch", "5")])
def test_restricted_records_never_reach_the_llm(tmp_path, batch):
    project = tmp_path / "projects/demo"
    (project / "01_protocol").mkdir(parents=True)
    (project / "01_protocol/eligibility.md").write_text("Include RCTs.")
    bib = tmp_path / "dedupe.bib"
    bib.write_text(rec("open", title="OPENTITLE") + rec("held", title="SECRETTITLE", ai_use="restricted"))
    prompts = tmp_path / "prompts.txt"
    model = tmp_path / "model.py"
    model.write_text(
        "import sys\np = sys.stdin.read()\n"
        f"open({str(prompts)!r}, 'a').write(p)\n"
        "print('RECORD 1 | DECISION: INCLUDE | REASON: r | CONFIDENCE: HIGH | EXCLUSION_CODE: NONE')\n"
        "print('DECISION: INCLUDE\\nREASON: r\\nCONFIDENCE: HIGH\\nEXCLUSION_CODE: NONE')\n")
    env = {**os.environ, "MA_PIPE_ROOT": str(tmp_path), "MA_LLM_BACKEND": "cmd",
           "MA_LLM_CMD": f"{sys.executable} {model}"}
    built = run(TOOLS / "build_screening_database.py", "--project", "demo", "--in-bib", bib, env=env)
    assert built.returncode == 0, built.stderr
    result = run(TOOLS / "ai_screen.py", "--project", "demo", "--round", "round-01", *batch, env=env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "OPENTITLE" in prompts.read_text() and "SECRETTITLE" not in prompts.read_text()
    with open(project / "03_screening/round-01/decisions.csv", newline="") as handle:
        rows = {r["RecordID"]: r for r in csv.DictReader(handle)}
    assert rows["open"]["Reviewer1_Decision"].lower() == "include"
    assert rows["held"]["Reviewer1_Decision"] == ""
