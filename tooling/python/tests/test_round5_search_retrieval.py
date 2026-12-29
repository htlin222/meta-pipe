"""Round 5 audit: search strategy and import, full-text retrieval, the sources sent to the LLM steps.

Each test reproduces a run that finished cleanly with a wrong or missing result, or a
check that passed on input it should have refused. No network and no live LLM: HTTP is
replayed from fixtures and the scripted steps run against a `cmd` backend that prints a
canned answer.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent.parent
REPO = HERE.parent.parent
SEARCH = REPO / "ma-search-bibliography" / "scripts"

sys.path.insert(0, str(HERE))


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write(path: Path, cols: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def _read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _run(script: Path, *args, env: dict | None = None, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *map(str, args)], env={**os.environ, **(env or {})},
                          capture_output=True, text=True, timeout=120, cwd=cwd or HERE)


def _pdf(pages: list[str]) -> bytes:
    """A minimal PDF, one line of Helvetica per page; a page of "" has no text layer (like a scan)."""
    n = len(pages)
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % (4 + 2 * i) for i in range(n)) + b"] /Count %d >>" % n,
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i, text in enumerate(pages):
        stream = (b"BT /F1 10 Tf 40 700 Td (" + text.replace("(", "[").replace(")", "]").encode("latin-1") + b") Tj ET"
                  if text else b"0 0 612 792 re f" + b" " * 400)
        objs.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> "
                    b"/Contents %d 0 R >>" % (5 + 2 * i))
        objs.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    out, offsets = b"%PDF-1.4\n", []
    for k, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % k + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)


FILLER = "Background and methods of the trial, randomisation and follow-up were described here in some detail. "

# --------------------------------------------------------------------------- the source an LLM step is given

PICO = textwrap.dedent(
    """
    outcomes:
      primary: "all-cause mortality at 90 days"
    analysis_plan:
      nodes:
        - "PLA placebo"
        - "DRUGA drug A, any dose"
    """
)
ROB_LOW = {k: "Low" for k in ("d1_randomization", "d2_deviations", "d3_missing_data", "d4_measurement",
                              "d5_selective_reporting", "overall")}
ARMS = [{"arm_label": "A", "node": "DRUGA", "n_randomized": 50, "pcr_events": 5},
        {"arm_label": "B", "node": "PLA", "n_randomized": 50, "pcr_events": 7}]


def _llm_project(tmp_path: Path, rids: list[str], files: dict[str, str] | None = None) -> Path:
    """Included records; `files` maps a record to its manifest file_path. The fake model writes each prompt to
    prompts/<rid>.txt and answers a valid RoB 2 object or arm list."""
    proj = tmp_path / "projects" / "demo"
    for d in ("01_protocol", "03_screening", "04_fulltext/pdfs", "05_extraction/sources/epmc", "08_reviews"):
        (proj / d).mkdir(parents=True, exist_ok=True)
    (proj / "01_protocol/pico.yaml").write_text(PICO, encoding="utf-8")
    _write(proj / "04_fulltext/fulltext_decisions.csv", ["record_id", "title", "FT_Final_Decision"],
           [{"record_id": rid, "title": f"{rid} randomised trial", "FT_Final_Decision": "include"} for rid in rids])
    _write(proj / "04_fulltext/manifest.csv", ["record_id", "file_path", "nctid", "year", "source"],
           [{"record_id": rid, "file_path": (files or {}).get(rid, ""), "nctid": "", "year": "2024", "source": "pubmed"}
            for rid in rids])
    _write(proj / "03_screening/screening-database.csv", ["RecordID", "Abstract"],
           [{"RecordID": rid, "Abstract": ""} for rid in rids])
    (tmp_path / "prompts").mkdir(exist_ok=True)
    (tmp_path / "fake_model.py").write_text(textwrap.dedent(
        f"""
        import json, re, sys
        p = sys.stdin.read()
        rid = re.search(r"(rec\\d+)", p).group(1)
        open({str(tmp_path / 'prompts')!r} + "/" + rid + ".txt", "w").write(p)
        print(json.dumps({ROB_LOW!r} if "RoB 2" in p else {ARMS!r}))
        """))
    return proj


def _run_llm_script(tmp_path: Path, script: str, **env: str) -> subprocess.CompletedProcess:
    return _run(HERE / script, "--project", "demo", "--workers", "1",
                env={"MA_PIPE_ROOT": str(tmp_path), "MA_LLM_BACKEND": "cmd",
                     "MA_LLM_CMD": f"{sys.executable} {tmp_path / 'fake_model.py'}", **env})


def test_the_whole_report_reaches_the_model_and_a_cut_source_is_written_on_the_row(tmp_path):
    """RoB 2 and arm extraction read the first 14 PDF pages / 40,000 characters and wrote nothing about the rest:
    a statement on page 18 (or 50,000 characters into a Europe PMC text) never reached the model, and the row
    looked like any other."""
    proj = _llm_project(tmp_path, ["rec0", "rec1"], files={"rec0": "pdfs/rec0.pdf"})
    pages = [f"rec0 page {i}. " + FILLER for i in range(1, 21)]
    pages[17] = "rec0 page 18. Allocation was concealed by a central web system: MARKER-PAGE-18."
    (proj / "04_fulltext/pdfs/rec0.pdf").write_bytes(_pdf(pages))
    (proj / "05_extraction/sources/epmc/rec1.xml").write_text(
        "<article><body><p>rec1 " + FILLER * 500 + " Table 2: 7 of 50 died, MARKER-LATE-TABLE.</p></body></article>")

    for script, out, col in (("assess_rob2.py", "08_reviews/rob2_assessment.csv", "source_note"),
                             ("extract_arms_llm.py", "05_extraction/arms_llm.csv", "extraction_notes")):
        r = _run_llm_script(tmp_path, script)
        assert r.returncode == 0, r.stderr
        assert "MARKER-PAGE-18" in (tmp_path / "prompts/rec0.txt").read_text(), script
        assert "MARKER-LATE-TABLE" in (tmp_path / "prompts/rec1.txt").read_text(), script
        assert all("SOURCE CUT" not in row[col] for row in _read(proj / out))

        # a source longer than the limit: the model is told, the row says so, the run names the record
        r = _run_llm_script(tmp_path, script, MA_LLM_SOURCE_CHARS="1000")
        assert r.returncode == 0, r.stderr
        prompt = (tmp_path / "prompts/rec0.txt").read_text()
        assert "MARKER-PAGE-18" not in prompt and "THE SOURCE TEXT STOPS HERE" in prompt
        rows = _read(proj / out)
        assert rows and all(row[col].startswith("SOURCE CUT: only the first 1,000 of ") for row in rows), rows
        assert "part of their source" in r.stdout and "rec0" in r.stdout


def test_llm_extract_cli_asks_for_every_field_and_reports_what_it_could_not_read(tmp_path):
    """llm_extract_cli.py sent the first 8,000 characters of the paper and the first 20 field names, dropped a
    record whose PDF text could not be read, and called each record a success."""
    fields = [f"field_{i:02d}" for i in range(1, 31)]
    (tmp_path / "dd.md").write_text("\n".join(f"- `{f}`: definition of {f}" for f in fields) + "\n")
    text = "S01 report. " + FILLER * 150 + " Deaths: 7 of 50, MARKER-LATE-RESULT."
    assert len(text) > 8000
    (tmp_path / "in.jsonl").write_text(
        json.dumps({"record_id": "S01", "text": text, "error": None, "extracted_pages": 12, "total_pages": 12}) + "\n"
        + json.dumps({"record_id": "S02", "text": "", "error": "No /Root object"}) + "\n")
    (tmp_path / "model.py").write_text(
        f"import sys\nopen({str(tmp_path / 'prompt.txt')!r}, 'w').write(sys.stdin.read())\nprint('{{\"field_01\": 7}}')\n")
    r = _run(HERE / "llm_extract_cli.py", "--pdf-jsonl", tmp_path / "in.jsonl", "--data-dict", tmp_path / "dd.md",
             "--out-jsonl", tmp_path / "out.jsonl", "--cli", "cmd", "--workers", "1",
             env={"MA_LLM_CMD": f"{sys.executable} {tmp_path / 'model.py'}", "PYTHONIOENCODING": "utf-8"})
    prompt = (tmp_path / "prompt.txt").read_text()
    assert "MARKER-LATE-RESULT" in prompt
    assert "field_30" in prompt.split("**Data Dictionary Reference**")[0] and "definition of field_30" in prompt
    rows = {x["record_id"]: x for x in map(json.loads, (tmp_path / "out.jsonl").read_text().splitlines())}
    assert rows["S01"]["status"] == "success" and rows["S01"]["source_note"] == ""
    assert rows["S01"]["fields_not_returned"] == fields[1:]
    assert rows["S02"]["status"] == "error" and "No /Root object" in rows["S02"]["error"]
    assert r.returncode == 1 and "Errors: 1/2" in r.stdout

    r = _run(HERE / "llm_extract_cli.py", "--pdf-jsonl", tmp_path / "in.jsonl", "--data-dict", tmp_path / "dd.md",
             "--out-jsonl", tmp_path / "out.jsonl", "--cli", "cmd", "--workers", "1", "--limit", "1",
             env={"MA_LLM_CMD": f"{sys.executable} {tmp_path / 'model.py'}", "PYTHONIOENCODING": "utf-8",
                  "MA_LLM_SOURCE_CHARS": "2000"})
    row = json.loads((tmp_path / "out.jsonl").read_text().splitlines()[0])
    assert r.returncode == 0 and row["source_note"].startswith("SOURCE CUT: only the first 2,000 of ")
    assert "MARKER-LATE-RESULT" not in (tmp_path / "prompt.txt").read_text()


# --------------------------------------------------------------------------- included.bib holds every advancing record

def test_a_record_that_advances_without_a_corpus_entry_stops_the_resolver(tmp_path):
    """Three records advance to full text and one has no entry in dedupe.bib (decisions made on another corpus,
    a key changed by a re-dedupe): included.bib was written with two records, one WARNING line, exit 0, and
    full-text retrieval never saw the third."""
    proj = tmp_path / "projects" / "p"
    (proj / "02_search/round-01").mkdir(parents=True)
    (proj / "03_screening/round-01").mkdir(parents=True)
    bib = proj / "02_search/round-01/dedupe.bib"
    bib.write_text("".join(f"@article{{{r},\n  title = {{Report {r}}}\n}}\n" for r in ("r1", "r3", "r4")))
    decisions = ("RecordID,Reviewer1_Decision,Reviewer2_Decision,Final_Decision,Final_Reason\n"
                 "r1,include,include,,\nr2,include,maybe,,\nr3,maybe,exclude,,\nr4,exclude,exclude,,\n")
    dec = proj / "03_screening/round-01/decisions.csv"
    dec.write_text(decisions)
    args = (HERE / "resolve_screening_conflicts.py", "--project", "p")

    r = _run(*args, env={"MA_PIPE_ROOT": str(tmp_path)})
    assert r.returncode != 0 and "r2" in r.stderr and "no entry" in r.stderr
    assert not (dec.parent / "included.bib").exists() and dec.read_text() == decisions

    bib.write_text(bib.read_text() + "@article{r2,\n  title = {Report r2}\n}\n")
    r = _run(*args, env={"MA_PIPE_ROOT": str(tmp_path)})
    assert r.returncode == 0, r.stderr
    out = (dec.parent / "included.bib").read_text()
    assert all(f"{{{rid}," in out for rid in ("r1", "r2", "r3")) and "{r4," not in out


# --------------------------------------------------------------------------- build_queries.py keeps every concept

def _queries(tmp_path: Path, pico: str, flag: str = "--pico") -> tuple[subprocess.CompletedProcess, str, str]:
    (tmp_path / "pico.yaml").write_text(textwrap.dedent(pico), encoding="utf-8")
    r = _run(SEARCH / "build_queries.py", flag, tmp_path / "pico.yaml", "--out", tmp_path / "q.txt")
    text = (tmp_path / "q.txt").read_text() if (tmp_path / "q.txt").exists() else ""
    pubmed = text.split("[pubmed]\n")[1].split("\n")[0] if "[pubmed]" in text else ""
    return r, text, pubmed


def test_the_built_query_keeps_mesh_headings_list_items_and_every_pico_element(tmp_path):
    """`Breast Neoplasms[MeSH]` was written as "Breast Neoplasms[MeSH]" (an All Fields phrase to PubMed: 2 records
    against 391,625), the list item `Receptor, ErbB-2[mh]` became Receptor[tiab] OR ErbB-2[mh], and the
    `interventions:` and `comparator:` elements were left out of the query. Exit 0, no message."""
    r, text, pubmed = _queries(tmp_path, """
        population:
          description: Adults with HER2-positive breast cancer
          terms: ["Breast Neoplasms[MeSH]", "breast cancer", "Receptor, ErbB-2[mh]", "early breast cancer[ti]"]
        interventions:
          - name: trastuzumab deruxtecan
          - name: T-DM1
        comparator:
          terms: [treatment as usual, placebo]
        outcomes:
          primary:
            - name: pathological complete response
        """)
    assert r.returncode == 0, r.stderr
    assert pubmed == ('(Breast Neoplasms[MeSH] OR "breast cancer"[tiab] OR Receptor, ErbB-2[mh] OR "early breast cancer"[ti])'
                      ' AND ("trastuzumab deruxtecan"[tiab] OR T-DM1[tiab]) AND ("treatment as usual"[tiab] OR placebo[tiab])'
                      ' AND "pathological complete response"[tiab]')
    assert pubmed.count("(") == pubmed.count(")") and pubmed.count('"') % 2 == 0
    assert 'TITLE-ABS-KEY("Receptor, ErbB-2")' in text and '"receptor, erbb-2"/exp' in text
    assert "# Concepts combined with AND: population (4 terms), intervention (2 terms), comparison (2 terms), outcomes (1 term)" in text
    assert "# Not in the query: none" in text

    # an element that is simply absent is named in the header, not passed over
    r, text, pubmed = _queries(tmp_path, "population: asthma\nintervention: budesonide; fluticasone\n")
    assert r.returncode == 0 and pubmed == "asthma[tiab] AND (budesonide[tiab] OR fluticasone[tiab])"
    assert "# Not in the query: comparison, outcomes" in text and "comparison, outcomes" in r.stdout

    # the expanded-terms file (expand_terms.py writes lists of MeSH labels, which hold commas)
    r, _, pubmed = _queries(tmp_path, 'population: ["Lymphoma, Large B-Cell, Diffuse[mh]", DLBCL]\nintervention: [polatuzumab]\n',
                            flag="--expanded")
    assert r.returncode == 0 and pubmed == "(Lymphoma, Large B-Cell, Diffuse[mh] OR DLBCL[tiab]) AND polatuzumab[tiab]"


@pytest.mark.parametrize("pico, said", [
    # filled in, but with nothing the builder reads as a term: the concept would vanish from the query
    ("population: asthma\nintervention:\n  agents: [{drug: budesonide}]\n", "'intervention' is filled in but holds no search terms"),
    ("population: asthma\nintervention: budesonide\ncomparator: placebo\ncomparison: usual care\n", "both given"),
    # a sentence split on its commas: the stray bracket regroups the Boolean query
    ("population: Adults with any HER2 expression (positive, low, ultralow), receiving therapy\nintervention: T-DXd\n",
     "unpaired bracket or quote"),
])
def test_the_query_builder_stops_when_a_concept_would_be_lost_or_garbled(tmp_path, pico, said):
    r, text, _ = _queries(tmp_path, pico)
    assert r.returncode != 0 and said in r.stderr and text == ""


# --------------------------------------------------------------------------- validate_pdfs.py reads the text

def test_a_pdf_with_no_extractable_text_is_not_a_retrieved_full_text(tmp_path):
    """validate_pdfs.py says a PDF counts only if it "yields extractable text" and takes --min-text-chars, but never
    opened the file: a scanned image of 18 kB was `retrieved_pdf`, in the count of assessable full texts."""
    proj = tmp_path / "projects" / "demo"
    (proj / "04_fulltext/pdf").mkdir(parents=True)
    (proj / "03_screening").mkdir()
    (proj / "04_fulltext/pdf/good.pdf").write_bytes(_pdf([f"page {i}. " + FILLER for i in range(40)]))
    (proj / "04_fulltext/pdf/scan.pdf").write_bytes(_pdf([""] * 30))
    (proj / "04_fulltext/pdf/stub.pdf").write_bytes(_pdf(["Please enable cookies to continue."] + [""] * 29))
    assert all(f.stat().st_size > 10_000 for f in (proj / "04_fulltext/pdf").iterdir())
    cols = ["record_id", "retrieval_status", "file_path", "data_source", "access_notes", "needs_pdf", "nctid"]
    _write(proj / "04_fulltext/manifest.csv", cols, [{"record_id": r} for r in ("good", "scan", "stub")])
    _write(proj / "03_screening/screening-database.csv", ["RecordID", "Abstract"],
           [{"RecordID": "scan", "Abstract": "An abstract."}])

    r = _run(HERE / "validate_pdfs.py", "--project", "demo", env={"MA_PIPE_ROOT": str(tmp_path)})
    assert r.returncode == 0, r.stderr
    rows = {x["record_id"]: x for x in _read(proj / "04_fulltext/manifest.csv")}
    assert rows["good"]["retrieval_status"] == "retrieved_pdf" and rows["good"]["file_path"] == "04_fulltext/pdf/good.pdf"
    assert rows["scan"]["retrieval_status"] == "abstract_only" and rows["scan"]["needs_pdf"] == "TRUE"
    assert rows["stub"]["retrieval_status"] == "unavailable"
    for rid in ("scan", "stub"):
        assert rows[rid]["file_path"] == "" and "not usable as full text" in rows[rid]["access_notes"]
        assert (proj / f"04_fulltext/pdf/{rid}.pdf").exists()        # kept: OCR can still rescue it
    assert "retrieved_pdf    1" in r.stdout and "pdf_no_text      2" in r.stdout
    assert "assessable at full-text stage : 2" in r.stdout and "scan, stub" in r.stdout


# --------------------------------------------------------------------------- validate_extraction.py: text in numeric cells

def test_text_in_a_numeric_column_is_reported_not_passed_over(tmp_path):
    """A percentage written "145%", a count written "1,234" or "60 (120%)" and a CI bound written "0.9–0.5" are
    not numbers to the range checks, which skipped the cells: the report read "All validation checks passed"."""
    (tmp_path / "x.csv").write_text(
        "study_id,events_drug,n_drug,female_pct,hr_95ci_lower,hr_95ci_upper\n"
        "S1,12,60,45,0.5,0.9\n"
        "S2,\"60 (120%)\",50,145%,0.9–0.5,NR\n"
        "S3,5,\"1,234\",NR,0.8,NE\n", encoding="utf-8")
    r = _run(HERE / "validate_extraction.py", "--csv", tmp_path / "x.csv", "--out-md", tmp_path / "v.md")
    report = (tmp_path / "v.md").read_text(encoding="utf-8")
    assert r.returncode == 2 and "No Issues Found" not in report
    for cell in ("S2: 'events_drug' = '60 (120%)'", "S2: 'female_pct' = '145%'", "S2: 'hr_95ci_lower' = '0.9–0.5'",
                 "S3: 'n_drug' = '1,234'"):
        assert cell + " is not a number" in report, cell
    assert "S1" not in report and "'hr_95ci_upper'" not in report      # numbers, NR and NE are still fine


# --------------------------------------------------------------------------- select_timepoints.py: outside every window

def test_an_assessment_outside_every_window_is_counted_and_listed(tmp_path):
    """Windows up to week 26; a trial also reports weeks 27 and 52. Those rows were in no output file and in no
    count: the summary said rows 6, unread 0, and the report had nothing on them."""
    src = tmp_path / "in.csv"
    src.write_text("study,treatment,outcome,timepoint,mean,sd,n\n"
                   "T1,Steroid,pain,12 weeks,3.1,1.0,40\n"
                   "T1,Placebo,pain,12 weeks,5.0,1.1,41\n"
                   "T1,Steroid,pain,27 weeks,3.9,1.0,38\n"
                   "T1,Placebo,pain,27 weeks,4.1,1.1,39\n"
                   "T1,Steroid,pain,12 months,4.0,1.0,35\n"
                   "T1,Placebo,pain,12 months,4.0,1.1,36\n", encoding="utf-8")
    cmd = (REPO / "ma-data-extraction/scripts/select_timepoints.py", "--input", src, "--window", "short:0-13:13",
           "--window", "mid:13-26:26", "--out-dir", tmp_path / "out")
    r = _run(*cmd)
    assert r.returncode == 0, r.stderr
    assert len(_read(tmp_path / "out/short.csv")) == 2 and _read(tmp_path / "out/mid.csv") == []
    summary = json.loads((tmp_path / "out/timepoint_summary.json").read_text())
    assert summary["rows"] == 6 and summary["outside_windows"] == 4
    report = (tmp_path / "out/timepoint_report.md").read_text(encoding="utf-8")
    assert "4 row(s) have a time that was read and lies in no window" in report
    assert "line 4: T1 / Steroid / pain: `27 weeks` (week 27)" in report and "`12 months` (week 52)" in report
    assert "4 row(s) with a time outside every window" in r.stdout


# --------------------------------------------------------------------------- embase_fetch.py: end of the search

class _Json:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def _embase(tmp_path: Path, monkeypatch, pages, *extra: str):
    """Run embase_fetch.py against a replayed API: `pages(start, count)` returns the JSON payload. Returns
    (error message or "", the log as a dict, the Stage 02 audit entry for the source)."""
    sys.path.insert(0, str(SEARCH))
    mod = _load(SEARCH / "embase_fetch.py", "embase_fetch_r5")
    audit = _load(SEARCH / "search_audit.py", "search_audit_r5")
    calls = []

    def get(url, headers=None, params=None, timeout=None):
        calls.append(params["start"])
        assert len(calls) < 50, "endless paging"
        return _Json(pages(params["start"], params["count"]))

    monkeypatch.setattr(mod.requests, "get", get)
    monkeypatch.setattr(mod, "load_dotenv", lambda: None)
    monkeypatch.setenv("EMBASE_API_KEY", "stub")
    rd = tmp_path / "02_search/round-01"
    rd.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(sys, "argv", ["embase_fetch.py", "--query", "'asthma'/exp", "--out-json", str(rd / "embase.json"),
                                      "--out-bib", str(rd / "embase.bib"), "--out-log", str(rd / "embase.log"), *extra])
    try:
        mod.main()
        message = ""
    except SystemExit as e:
        message = str(e.code)
    log = audit.parse_kv(rd / "embase.log")
    return message, log, audit.evidence_for_source(rd, "embase", "'asthma'/exp")


def _records(first: int, n: int) -> list[dict]:
    return [{"dc:title": f"Report {i}", "dc:creator": f"Author{i}", "prism:coverDate": "2024-01-01",
             "prism:doi": f"10.1000/x{i}"} for i in range(first, first + n)]


def test_embase_search_is_complete_only_when_the_reported_total_was_retrieved(tmp_path, monkeypatch):
    """The API reports 60 hits and returns at most 25 a page; with --count 100 the first page is "short", which
    was read as the end: log `complete: True`, retrieved 25, and the Stage 02 audit said complete."""
    def capped(start, count):
        n = max(0, min(25, count, 60 - (start - 1)))
        return {"search-results": {"opensearch:totalResults": "60", "entry": _records(start, n)}}

    message, log, entry = _embase(tmp_path, monkeypatch, capped, "--count", "100")
    assert message == "" and log["total_available"] == "60" and log["retrieved"] == "60" and log["complete"] == "True"
    assert entry["status"] == "complete"

    # stopped by --max-records: the log and the audit say incomplete
    message, log, entry = _embase(tmp_path, monkeypatch, capped, "--count", "100", "--max-records", "25")
    assert log["retrieved"] == "25" and log["complete"] == "False" and entry["status"] == "partial"

    # no hits at all is a complete search of zero records
    message, log, entry = _embase(tmp_path, monkeypatch,
                                  lambda s, c: {"search-results": {"opensearch:totalResults": "0"}})
    assert message == "" and log["retrieved"] == "0" and log["complete"] == "True"


def test_embase_response_without_a_result_list_is_an_error_not_an_empty_search(tmp_path, monkeypatch):
    """An error object (or a changed response format) on the first or a later page held no known result list and
    was read as "no more records": `complete: True` with what had been fetched so far, exit 0."""
    def breaks(start, count):
        if start == 1:
            return {"entries": _records(1, 25)}
        return {"service-error": {"status": {"statusCode": "RATE_LIMIT_EXCEEDED"}}}

    message, log, entry = _embase(tmp_path, monkeypatch, breaks)
    assert "held no result list" in message and "service-error" in message
    assert log["retrieved"] == "25" and log["complete"] == "False" and "start=26" in log["error"]
    assert entry["status"] != "complete"

    message, log, entry = _embase(tmp_path, monkeypatch, lambda s, c: {"message": "Invalid query"})
    assert "held no result list" in message and log["retrieved"] == "0" and log["complete"] == "False"
    assert entry["status"] != "complete"


# --------------------------------------------------------------------------- diagnostic accuracy: the fallback model (R)

RSCRIPT = __import__("shutil").which("Rscript")
DTA = REPO / "ma-diagnostic-accuracy" / "assets" / "r"


def _has_r_pkgs(*pkgs: str) -> bool:
    if not RSCRIPT:
        return False
    expr = "q(status = as.integer(!all(sapply(c(%s), requireNamespace, quietly = TRUE))))" % ",".join(
        f'"{p}"' for p in pkgs)
    return subprocess.run([RSCRIPT, "-e", expr], capture_output=True).returncode == 0


@pytest.mark.skipif(not _has_r_pkgs("lme4", "mada", "ggplot2"), reason="R packages not available")
def test_dta_a_bivariate_model_that_does_not_converge_falls_back_to_univariate_logistic_models(tmp_path):
    """Five studies on which lme4 reports "Model failed to converge" for the bivariate model, one of them with no
    false negative. The fallback was the Reitsma normal approximation with 0.5 added to every cell of every study:
    sensitivity 0.948 (0.874 to 0.980). Two univariate random-effects logistic models, the simplification
    Takwoingi et al. 2017 name for this case, give 0.973 (0.891 to 0.994) with no correction."""
    (tmp_path / "in.csv").write_text(textwrap.dedent("""\
        study,test,TP,FP,FN,TN
        s1,five,41,359,1,2543
        s2,five,181,390,0,2007
        s3,five,328,127,13,1920
        s4,five,168,418,46,846
        s5,five,305,86,7,726
        s1,easy,45,10,5,90
        s2,easy,30,8,10,72
        s3,easy,60,20,15,105
        s4,easy,25,3,5,67
        s5,easy,80,25,20,175
        s6,easy,18,6,2,54
        """), encoding="utf-8")
    r = subprocess.run([RSCRIPT, str(DTA / "dta_01_bivariate.R"), "in.csv", "t"], cwd=tmp_path, capture_output=True,
                       text=True, timeout=240)
    assert r.returncode == 0, r.stderr[-2000:]
    t = {x["test"]: x for x in _read(tmp_path / "tables/dta_pooled_t.csv")}
    assert t["easy"]["method"].startswith("bivariate GLMM") and t["easy"]["fallback_reason"] == ""
    five = t["five"]
    if not five["fallback_reason"]:
        pytest.skip("the bivariate model converged on this platform's lme4; nothing to fall back from")
    assert "did not converge" in five["fallback_reason"] and "\n" not in five["fallback_reason"]
    assert five["fallback_model"] == "univariate" and five["method"].startswith("two univariate random-effects logistic")
    assert five["continuity_correction"] == "none" and five["rho"] in ("NA", "")

    # the same two models fitted directly with lme4::glmer
    direct = subprocess.run([RSCRIPT, "-e", textwrap.dedent("""
        suppressPackageStartupMessages(library(lme4))
        d <- read.csv("in.csv"); d <- d[d$test == "five", ]
        one <- function(pos, neg) { m <- glmer(cbind(pos, neg) ~ 1 + (1 | study), family = binomial,
                                                data = data.frame(study = d$study, pos = pos, neg = neg))
          b <- fixef(m)[[1]]; se <- sqrt(vcov(m)[1, 1]); plogis(b + c(0, -1, 1) * qnorm(0.975) * se) }
        cat(format(c(one(d$TP, d$FN), one(d$TN, d$FP)), digits = 10))
        """)], cwd=tmp_path, capture_output=True, text=True, timeout=120)
    assert direct.returncode == 0, direct.stderr[-1500:]
    want = [float(v) for v in direct.stdout.split()]
    got = [float(five[k]) for k in ("sens", "sens_lo", "sens_hi", "spec", "spec_lo", "spec_hi")]
    assert got == pytest.approx(want, abs=2e-3), (got, want)
    assert got[0] == pytest.approx(0.973, abs=0.003) and got[0] > 0.96      # not the 0.948 of the corrected fallback

    methods = (tmp_path / "manuscript_snippets/dta_t_methods.md").read_text(encoding="utf-8")
    assert "For five the mixed model gave no usable estimate" in methods
    assert "two separate univariate random-effects logistic regression models" in methods
    assert "Reitsma" not in methods and "adding 0.5" not in methods and "For easy" not in methods
