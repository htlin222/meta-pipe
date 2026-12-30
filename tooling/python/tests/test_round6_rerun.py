"""Problems found by rerunning projects/tdxd-neoadjuvant-bc on current main.

Each test reproduces a run that finished cleanly with a wrong or missing result.
No network and no live LLM.
"""

from __future__ import annotations

import csv
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))


def _run(*args, env=None):
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True,
                          env={**os.environ, **(env or {})})


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _project(tmp_path: Path) -> Path:
    proj = tmp_path / "projects" / "p"
    (proj / "02_search/round-01").mkdir(parents=True)
    (proj / "03_screening/round-01").mkdir(parents=True)
    (proj / "02_search/round-01/dedupe.bib").write_text(
        "".join(f"@article{{{r},\n  title = {{Report {r}}}\n}}\n" for r in ("r1", "r2", "r3")))
    return proj


def test_an_adjudicated_screening_decision_survives_the_resolver(tmp_path):
    """Two reviewers disagreed on r2 and a third reviewer excluded it. The resolver recomputed Final_Decision
    from the two reviewers on every run, so the adjudication typed into the file became 'include' without a word."""
    proj = _project(tmp_path)
    dec = proj / "03_screening/round-01/decisions.csv"
    head = "RecordID,Reviewer1_Decision,Reviewer2_Decision,Final_Decision,Final_Reason,Adjudicated_Decision,Adjudication_Reason\n"
    dec.write_text(head + "r1,include,include,,,,\nr2,include,exclude,exclude,third reviewer,exclude,Wrong population (third reviewer)\n"
                   "r3,exclude,maybe,exclude,typed by hand,,\n")
    r = _run(HERE / "resolve_screening_conflicts.py", "--project", "p", env={"MA_PIPE_ROOT": str(tmp_path)})
    assert r.returncode == 0, r.stderr
    rows = {x["RecordID"]: x for x in csv.DictReader(dec.open())}
    assert rows["r2"]["Final_Decision"] == "exclude" and "Wrong population" in rows["r2"]["Final_Reason"]
    # a final decision with no documented adjudication is still recomputed, and the run now says so
    assert rows["r3"]["Final_Decision"] == "maybe"
    assert "1 Final_Decision value(s) that were on file were replaced" in r.stdout and "r3" in r.stdout
    assert "{r2," not in (dec.parent / "included.bib").read_text()

    before = dec.read_text()
    dec.write_text(head + "r1,include,include,,,exclude,\n")
    r = _run(HERE / "resolve_screening_conflicts.py", "--project", "p", env={"MA_PIPE_ROOT": str(tmp_path)})
    assert r.returncode != 0 and "Adjudication_Reason" in r.stderr and before != dec.read_text()
    assert dec.read_text() == head + "r1,include,include,,,exclude,\n"


def test_the_screening_database_of_the_round_is_the_one_screened(tmp_path):
    """--round round-02 screened the project-wide database (round 1's records) and wrote its decisions into
    round-02: the Stage 03 check then compared them with round-02's dedupe.bib."""
    import validate_pdfs
    proj = tmp_path / "p"
    for rnd, rid in (("round-01", "a1"), ("round-02", "b1")):
        d = proj / "03_screening" / rnd
        d.mkdir(parents=True)
        (d / "screening-database.csv").write_text(f"RecordID,Title,Abstract\n{rid},T {rid},Abstract of {rid}\n")
        (d / "included.bib").write_text(f"@article{{{rid},\n  title = {{T {rid}}},\n  doi = {{10.1/{rid}}}\n}}\n")
    assert sorted(r["RecordID"] for r in validate_pdfs.screening_rows(proj)) == ["a1", "b1"]
    src = (HERE / "ai_screen.py").read_text()
    assert 'round_dir / "screening-database.csv"' in src


def test_validate_pdfs_builds_the_manifest_from_every_active_round(tmp_path):
    """Nothing wrote 04_fulltext/manifest.csv; the documented command stopped on the missing file, and a manifest
    copied from the template had none of the status columns the script writes."""
    import validate_pdfs
    proj = tmp_path / "p"
    for rnd, rid in (("round-01", "a1"), ("round-02", "b1")):
        d = proj / "03_screening" / rnd
        d.mkdir(parents=True)
        (d / "screening-database.csv").write_text(f"RecordID,Title,Abstract\n{rid},T {rid},Abstract of {rid}\n")
        (d / "included.bib").write_text(f"@article{{{rid},\n  title = {{T {rid}}},\n  doi = {{10.1/{rid}}}\n}}\n")
    (proj / "01_protocol").mkdir()
    (proj / "01_protocol/pico.yaml").write_text("superseded_search_rounds:\n  round-01: {superseded_by: round-02, reason: rerun}\n")
    rows = validate_pdfs.build_manifest(proj)
    assert [r["record_id"] for r in rows] == ["b1"] and rows[0]["doi"] == "10.1/b1"
    assert set(validate_pdfs.MANIFEST_COLUMNS) <= set(rows[0])


def test_an_oa_record_without_a_pdf_link_is_not_downloaded_from_the_url_none():
    """Unpaywall sends null for a location with no PDF link. str(None) put the text 'None' in the CSV and the
    downloader requested it: 39 of 82 'failed downloads' in the tdxd rerun were 'Invalid URL None'."""
    up = _load(REPO / "ma-fulltext-management/scripts/unpaywall_fetch.py", "unpaywall_fetch_r6")
    src = (REPO / "ma-fulltext-management/scripts/unpaywall_fetch.py").read_text()
    assert 'best.get("url_for_pdf") or ""' in src and 'str(best.get("url_for_pdf", ""))' not in src
    assert 'pdf_url in ("None", "nan")' in (REPO / "ma-fulltext-management/scripts/download_oa_pdfs.py").read_text()
    assert up is not None


def test_a_queries_file_with_comment_headings_says_what_is_wrong(tmp_path):
    q = tmp_path / "queries.txt"
    q.write_text("# PubMed\nbreast[tiab]\n\n# Scopus\nTITLE(breast)\n")
    sys.path.insert(0, str(REPO / "ma-search-bibliography" / "scripts"))
    mod = _load(REPO / "ma-search-bibliography/scripts/run_multi_db_search.py", "run_multi_db_search_r6")
    try:
        mod.read_query(q, "pubmed")
    except SystemExit as e:
        assert "[pubmed] on a line of their own" in str(e)
    else:
        raise AssertionError("a file without a [pubmed] section was accepted")


def test_a_paper_an_earlier_round_holds_is_not_screened_again(tmp_path):
    """Two search rounds with different strategies both found the same papers (8 in the tdxd rerun). Each round
    was deduplicated alone, so those papers were screened twice, could get two decisions, and were counted twice."""
    def bib(path, entries):
        path.write_text("".join(
            "@article{%s,\n  title = {%s},\n  year = {%s}%s\n}\n" % (k, t, y, "".join(f",\n  {f} = {{{v}}}" for f, v in extra.items()))
            for k, t, y, extra in entries))
    earlier = tmp_path / "earlier.bib"
    bib(earlier, [("A2024", "A randomised trial of drug one in early breast cancer", "2024", {"doi": "10.1/a"}),
                  ("B2023", "Long term follow up of the second randomised trial", "2023", {"pmid": "222"})])
    new = tmp_path / "new.bib"
    bib(new, [("A2024x", "A Randomised Trial of Drug One in Early Breast Cancer.", "2024", {"doi": "10.1/A"}),
              ("B2023x", "Long term follow up of the second randomised trial", "2023", {"doi": "10.1/b"}),
              ("C2025", "A new trial nobody has seen before in this review", "2025", {"doi": "10.1/c"}),
              ("D2020", "Long term follow up of the second randomised trial", "2020", {})])
    out, log = tmp_path / "dedupe.bib", tmp_path / "dedupe.log"
    script = REPO / "ma-search-bibliography/scripts/multi_db_dedupe.py"
    r = _run(script, "--in-bib", new, "--out-bib", out, "--out-log", log, "--known-bib", earlier)
    assert r.returncode == 0, r.stderr
    text = out.read_text()
    assert "{C2025," in text and "{D2020," in text and "{A2024x," not in text and "{B2023x," not in text
    assert "already_in_earlier_rounds: 2" in log.read_text() and "A2024x, B2023x" in log.read_text()
    r = _run(script, "--in-bib", new, "--out-bib", out, "--out-log", log)
    assert out.read_text().count("@article") == 4 and "already_in_earlier_rounds: 0" in log.read_text()


def test_a_record_key_does_not_depend_on_its_place_in_the_results():
    """Scopus, Embase and Cochrane keys ended in the record's position in the result list: the same paper got
    another RecordID on every rerun (KhouryK202439 became KhouryK202441 in the tdxd rerun)."""
    sys.path.insert(0, str(REPO / "ma-search-bibliography" / "scripts"))
    scopus = _load(REPO / "ma-search-bibliography/scripts/scopus_fetch.py", "scopus_fetch_r6")
    entry = {"dc:title": "A trial", "dc:creator": "Khoury K", "prism:coverDate": "2024-05-01",
             "prism:doi": "10.1/x", "eid": "2-s2.0-85100000001"}
    key = lambda text: text.split("{", 1)[1].split(",", 1)[0]
    first, later = key(scopus.build_bib_entry(entry, "n", 39)), key(scopus.build_bib_entry(entry, "n", 41))
    assert first == later and first.startswith("KhouryK2024")
    other = key(scopus.build_bib_entry({**entry, "eid": "2-s2.0-85100000002", "prism:doi": "10.1/y"}, "n", 39))
    assert other != first
    for name in ("embase_fetch.py", "cochrane_fetch.py", "cochrane_erm_fetch.py"):
        assert "stable_suffix(" in (REPO / "ma-search-bibliography/scripts" / name).read_text()


def test_full_text_kappa_leaves_out_reports_no_reviewer_could_read(tmp_path):
    """ai_screen.py writes a fixed 'unclear' without calling the model when a report has no readable full
    text. In the tdxd rerun 81 such pairs gave kappa 0.88, 86 analysed, from 5 real judgements."""
    f = tmp_path / "fulltext_decisions.csv"
    none = "No readable full-text content. Retrieve or inspect the report manually."
    rows = [("include", "seen", "include", "seen"), ("exclude", "seen", "exclude", "seen"),
            ("include", "seen", "exclude", "seen"), ("exclude", "seen", "exclude", "seen")] + [("unclear", none, "unclear", none)] * 20
    f.write_text("record_id,FT_Reviewer1_Decision,FT_Reviewer1_Reason,FT_Reviewer2_Decision,FT_Reviewer2_Reason\n"
                 + "".join(f"r{i},{a},{ra},{b},{rb}\n" for i, (a, ra, b, rb) in enumerate(rows)))
    script = REPO / "ma-screening-quality/scripts/dual_review_agreement.py"
    out = tmp_path / "agreement.md"
    r = _run(script, "--file", f, "--col-a", "FT_Reviewer1_Decision", "--col-b", "FT_Reviewer2_Decision", "--out", out)
    text = out.read_text()
    assert r.returncode == 0, r.stderr
    assert "Records analyzed: 4" in text and "left out): 20" in text and "Cohen's kappa: 0.500" in text
    f.write_text("record_id,FT_Reviewer1_Decision,FT_Reviewer1_Reason,FT_Reviewer2_Decision,FT_Reviewer2_Reason\n"
                 + "".join(f"r{i},unclear,{none},unclear,{none}\n" for i in range(5)))
    r = _run(script, "--file", f, "--col-a", "FT_Reviewer1_Decision", "--col-b", "FT_Reviewer2_Decision", "--out", out)
    assert r.returncode == 1 and "Records analyzed: 0" in out.read_text()

