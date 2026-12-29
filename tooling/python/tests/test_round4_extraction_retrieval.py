"""Round 4 audit: LLM extraction and risk of bias, screening, full-text retrieval.

Each test reproduces a run that finished cleanly with a wrong result, or a check
that passed on input it should have refused. No network and no live LLM: HTTP is
stubbed and the scripted steps run against a `cmd` backend that prints a canned
answer.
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
ARMS = [{"arm_label": "A", "node": "druga", "n_randomized": 50, "pcr_events": 5, "outcome": "pCR"},
        {"arm_label": "B", "node": "N2", "n_randomized": 50, "pcr_events": 7}]


def _llm_project(tmp_path: Path, rids: list[str], files: dict[str, str] | None = None, pico: str | None = PICO) -> Path:
    """Included records rec0..recN; `files` maps a record to its manifest file_path. The fake model echoes the prompt
    to prompts/<rid>.txt and answers a valid RoB 2 object or arm list."""
    proj = tmp_path / "projects" / "demo"
    for d in ("01_protocol", "03_screening", "04_fulltext/pdfs", "05_extraction/sources/epmc", "08_reviews"):
        (proj / d).mkdir(parents=True, exist_ok=True)
    if pico is not None:
        (proj / "01_protocol/pico.yaml").write_text(pico, encoding="utf-8")
    rows = [{"record_id": rid, "title": f"{rid} randomised trial", "FT_Final_Decision": "include"} for rid in rids]
    _write(proj / "04_fulltext/fulltext_decisions.csv", ["record_id", "title", "FT_Final_Decision"], rows)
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


def _run_llm_script(tmp_path: Path, script: str, *extra: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "MA_PIPE_ROOT": str(tmp_path), "MA_LLM_BACKEND": "cmd",
           "MA_LLM_CMD": f"{sys.executable} {tmp_path / 'fake_model.py'}"}
    return subprocess.run([sys.executable, str(HERE / script), "--project", "demo", "--workers", "1", *extra],
                          env=env, capture_output=True, text=True, timeout=120, cwd=HERE)


def _epmc(proj: Path, rid: str) -> None:
    (proj / "05_extraction/sources/epmc" / f"{rid}.xml").write_text(
        f"<article><body><p>{rid} methods and results.</p></body></article>")


# --------------------------------------------------------------------------- a PDF that cannot be read

def test_an_unreadable_pdf_is_an_error_not_no_full_text_retrieved(tmp_path):
    """A PDF on disk that pdfplumber could not open was recorded as "No full text retrieved" / "no source text"
    and both scripts exited 0."""
    proj = _llm_project(tmp_path, ["rec0", "rec1"], files={"rec0": "pdfs/rec0.pdf"})
    (proj / "04_fulltext/pdfs/rec0.pdf").write_bytes(b"<html><body>Access denied</body></html>")
    _epmc(proj, "rec1")

    r = _run_llm_script(tmp_path, "assess_rob2.py")
    rows = {x["record_id"]: x for x in csv.DictReader((proj / "08_reviews/rob2_assessment.csv").open(encoding="utf-8"))}
    assert rows["rec0"]["overall"] == "error"
    assert "No full text retrieved" not in rows["rec0"]["overall_rationale"]
    assert "pdfs/rec0.pdf" in rows["rec0"]["overall_rationale"]
    assert rows["rec1"]["overall"] == "Low"
    assert r.returncode != 0 and "rec0" in r.stderr

    r = _run_llm_script(tmp_path, "extract_arms_llm.py")
    rows = list(csv.DictReader((proj / "05_extraction/arms_llm.csv").open(encoding="utf-8")))
    bad = [x for x in rows if x["record_id"] == "rec0"]
    assert len(bad) == 1 and bad[0]["extraction_notes"].startswith("extraction error")
    assert "pdfs/rec0.pdf" in bad[0]["extraction_notes"]
    assert [x["arm_label"] for x in rows if x["record_id"] == "rec1"] == ["A", "B"]
    assert r.returncode != 0 and "rec0" in r.stderr


# --------------------------------------------------------------------------- the project's outcome and nodes

def test_rob2_and_arm_extraction_use_the_projects_outcome_and_nodes(tmp_path):
    """Every project was assessed for pCR in anti-HER2 trials and its arms were mapped to ten HER2 nodes."""
    proj = _llm_project(tmp_path, ["rec0"])
    _epmc(proj, "rec0")

    r = _run_llm_script(tmp_path, "assess_rob2.py")
    assert r.returncode == 0, r.stderr
    prompt = (tmp_path / "prompts/rec0.txt").read_text()
    assert "all-cause mortality at 90 days" in prompt
    assert "pCR" not in prompt and "HER2" not in prompt and "PATHOLOGICAL" not in prompt
    row = next(csv.DictReader((proj / "08_reviews/rob2_assessment.csv").open(encoding="utf-8")))
    assert row["outcome_assessed"] == "all-cause mortality at 90 days"

    r = _run_llm_script(tmp_path, "extract_arms_llm.py")
    assert r.returncode == 0, r.stderr
    prompt = (tmp_path / "prompts/rec0.txt").read_text()
    assert "all-cause mortality at 90 days" in prompt and "DRUGA drug A, any dose" in prompt
    assert "trastuzumab" not in prompt and "HER2" not in prompt and "ypT0" not in prompt and "N1.." not in prompt
    a, b = csv.DictReader((proj / "05_extraction/arms_llm.csv").open(encoding="utf-8"))
    assert a["outcome"] == b["outcome"] == "all-cause mortality at 90 days"  # the run's outcome, not the model's word
    assert a["node"] == "DRUGA" and a["pcr_events"] == "5"
    assert b["node"] == "" and "'N2' is not a node of this project" in b["extraction_notes"]


def test_rob2_and_arm_extraction_stop_without_an_outcome_or_nodes(tmp_path):
    """No protocol and no argument: nothing may be assessed for a default outcome or mapped to default nodes."""
    proj = _llm_project(tmp_path, ["rec0"], pico=None)
    _epmc(proj, "rec0")

    r = _run_llm_script(tmp_path, "assess_rob2.py")
    assert r.returncode != 0 and "no outcome" in r.stderr and "--outcome" in r.stderr
    assert not (proj / "08_reviews/rob2_assessment.csv").exists()

    r = _run_llm_script(tmp_path, "extract_arms_llm.py")
    assert r.returncode != 0 and "no outcome" in r.stderr
    r = _run_llm_script(tmp_path, "extract_arms_llm.py", "--outcome", "relapse")
    assert r.returncode != 0 and "no treatment nodes" in r.stderr and "--no-nodes" in r.stderr
    assert not (proj / "05_extraction/arms_llm.csv").exists() and not (tmp_path / "prompts/rec0.txt").exists()

    # two primary outcomes in the protocol: the run must be told which one
    (proj / "01_protocol/pico.yaml").write_text("outcomes:\n  primary:\n    - name: relapse\n    - name: death\n")
    r = _run_llm_script(tmp_path, "assess_rob2.py")
    assert r.returncode != 0 and "2 primary outcomes" in r.stderr

    # given on the command line, both run
    (tmp_path / "nodes.txt").write_text("# code definition\nPLA\tplacebo\nDRUGA, drug A\n")
    r = _run_llm_script(tmp_path, "assess_rob2.py", "--outcome", "relapse")
    assert r.returncode == 0, r.stderr
    r = _run_llm_script(tmp_path, "extract_arms_llm.py", "--outcome", "relapse", "--nodes-file", str(tmp_path / "nodes.txt"))
    assert r.returncode == 0, r.stderr
    a, b = csv.DictReader((proj / "05_extraction/arms_llm.csv").open(encoding="utf-8"))
    assert a["outcome"] == "relapse" and a["node"] == "DRUGA" and b["node"] == ""
    r = _run_llm_script(tmp_path, "extract_arms_llm.py", "--outcome", "relapse", "--no-nodes")
    assert r.returncode == 0, r.stderr
    a, b = csv.DictReader((proj / "05_extraction/arms_llm.csv").open(encoding="utf-8"))
    assert a["node"] == "" and "not a node" in a["extraction_notes"]


# --------------------------------------------------------------------------- llm_extract.py

def _pdf(pages: list[str]) -> bytes:
    """A minimal text PDF, one line of Helvetica per page (no PDF library is installed for writing)."""
    n = len(pages)
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % (4 + 2 * i) for i in range(n)) + b"] /Count %d >>" % n,
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i, text in enumerate(pages):
        stream = b"BT /F1 10 Tf 40 700 Td (" + text.replace("(", "[").replace(")", "]").encode("latin-1") + b") Tj ET"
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


FILLER = "Background and methods of the trial, randomisation and follow-up were described here in some detail. " * 2


def _llm_extract(tmp_path: Path, monkeypatch, answers: dict[str, str], pdfs: dict[str, bytes | None], *extra: str):
    """Run ma-data-extraction/scripts/llm_extract.py with a stubbed chat endpoint; returns (exit code, rows, prompts)."""
    mod = _load(REPO / "ma-data-extraction/scripts/llm_extract.py", "llm_extract_r4")
    (tmp_path / "pdfs").mkdir(exist_ok=True)
    rows = []
    for rid, data in pdfs.items():
        if data is not None:
            (tmp_path / "pdfs" / f"{rid}.pdf").write_bytes(data)
        rows.append({"record_id": rid, "file_path": f"pdfs/{rid}.pdf", "title": rid})
    _write(tmp_path / "manifest.csv", ["record_id", "file_path", "title"], rows)
    (tmp_path / "dd.md").write_text("- `events`\n- `total`\n")
    prompts = {}

    class Resp:
        def __init__(self, text):
            self.text = text

        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": self.text}}]}

    def post(url, headers=None, json=None, timeout=None):
        prompt = json["messages"][-1]["content"]
        rid = next(r for r in pdfs if f"Record ID: {r}\n" in prompt)
        prompts[rid] = prompt
        return Resp(answers[rid])

    monkeypatch.setattr(mod.requests, "post", post)
    monkeypatch.setattr(sys, "argv", [
        "llm_extract.py", "--manifest", str(tmp_path / "manifest.csv"), "--data-dictionary", str(tmp_path / "dd.md"),
        "--out-jsonl", str(tmp_path / "out.jsonl"), "--out-log", str(tmp_path / "out.log"),
        "--api-base", "http://stub.invalid", "--api-key", "x", "--model", "stub", *extra])
    try:
        mod.main()
        code = 0
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else 1
    out = [json.loads(line) for line in (tmp_path / "out.jsonl").read_text().splitlines()]
    return code, {r["record_id"]: r for r in out}, prompts


def test_llm_extract_an_answer_that_is_not_json_is_not_ok(tmp_path, monkeypatch):
    """Prose was written as status "ok" with parsed null, counted as processed with 0 errors, exit 0; a record
    with no file left no line at all."""
    page = [FILLER + f"page {i}" for i in range(3)]
    code, rows, prompts = _llm_extract(tmp_path, monkeypatch, {
        "S1": '{"events": 12, "total": 60}',
        "S2": "The trial reports 12 events among 60 patients.",
        "S3": '```json\n{"events": 3, "total": 40}\n```',
        "S4": "[1, 2]",
    }, {"S1": _pdf(page), "S2": _pdf(page), "S3": _pdf(page), "S4": _pdf(page), "S5": None})
    assert rows["S1"]["status"] == "ok" and rows["S1"]["parsed"] == {"events": 12, "total": 60}
    assert rows["S2"]["status"] == "parse_error" and rows["S2"]["parsed"] is None
    assert rows["S3"]["status"] == "ok" and rows["S3"]["parsed"] == {"events": 3, "total": 40}
    assert rows["S4"]["status"] == "parse_error"          # an array is not an object of field values
    assert rows["S5"]["status"] == "skipped" and "not found" in rows["S5"]["reason"]
    assert "JSON" in prompts["S1"]                       # the prompt has to ask for what the parser needs
    assert code == 1
    log = (tmp_path / "out.log").read_text()
    assert "errors: 2" in log and "skipped: 1" in log


def test_llm_extract_sends_the_results_pages_by_default(tmp_path, monkeypatch):
    """With the default --max-pages 5 the loop over "pages 6 onwards with Results or Table" was empty, so the
    prompt said "intro/methods and results sections" and held the first five pages only."""
    pages = [FILLER + f"page {i + 1}" for i in range(9)]
    pages[7] = "Table 2. Results: 12 events among 60 patients in the intervention arm."
    code, rows, prompts = _llm_extract(tmp_path, monkeypatch, {"S1": '{"events": 12, "total": 60}'}, {"S1": _pdf(pages)})
    assert code == 0
    assert "12 events among 60 patients" in prompts["S1"]
    assert rows["S1"]["text_chars_sent"] == rows["S1"]["text_chars"]

    # a prompt cut at --max-chars says so in the record
    code, rows, prompts = _llm_extract(tmp_path, monkeypatch, {"S1": '{"events": 12, "total": 60}'}, {"S1": _pdf(pages)},
                                       "--max-chars", "500")
    assert "12 events among 60 patients" not in prompts["S1"]
    assert rows["S1"]["text_chars_sent"] == 500 < rows["S1"]["text_chars"]


# --------------------------------------------------------------------------- full-text download

class _Resp:
    def __init__(self, content: bytes, ctype: str, status: int = 200):
        self.content, self.headers, self.status_code, self.reason = content, {"Content-Type": ctype}, status, "OK"

    def raise_for_status(self):
        pass


def test_an_html_page_is_not_saved_as_a_retrieved_pdf(tmp_path, monkeypatch):
    """A login or "access denied" page served from a URL ending in .pdf, or with a PDF content type, was written
    to <record>.pdf, logged SUCCESS and counted as downloaded; the script exited 0."""
    mod = _load(REPO / "ma-fulltext-management/scripts/download_oa_pdfs.py", "download_oa_pdfs_r4")
    html = b"<!DOCTYPE html><html><body>Please log in to view this article</body></html>"
    served = {
        "https://pub.example/a/real.pdf": _Resp(_pdf(["a real paper"]), "application/pdf"),
        "https://pub.example/a/wall.pdf": _Resp(html, "text/html; charset=utf-8"),       # .pdf URL, HTML body
        "https://pub.example/a/mislabelled": _Resp(html, "application/pdf"),             # PDF content type, HTML body
        "https://pub.example/a/octet": _Resp(_pdf(["another paper"]), "application/octet-stream"),
    }
    monkeypatch.setattr(mod.requests, "get", lambda url, **kw: served[url])
    _write(tmp_path / "unpaywall.csv", ["record_id", "is_oa", "best_oa_pdf_url"],
           [{"record_id": f"r{i}", "is_oa": "True", "best_oa_pdf_url": url} for i, url in enumerate(served)])
    (tmp_path / "pdfs").mkdir()
    (tmp_path / "pdfs/r1.pdf").write_bytes(html)   # left by an earlier run: --skip-existing must not keep it
    monkeypatch.setattr(sys, "argv", ["download_oa_pdfs.py", "--in-csv", str(tmp_path / "unpaywall.csv"),
                                      "--pdf-dir", str(tmp_path / "pdfs"), "--out-log", str(tmp_path / "dl.log"),
                                      "--sleep", "0", "--max-retries", "1", "--skip-existing"])
    with pytest.raises(SystemExit) as exit_info:
        mod.main()
    assert exit_info.value.code == 1
    assert sorted(p.name for p in (tmp_path / "pdfs").glob("*.pdf")) == ["r0.pdf", "r3.pdf"]
    log = (tmp_path / "dl.log").read_text()
    assert "SUCCESS: r0" in log and "SUCCESS: r3" in log
    assert "FAIL: r1" in log and "FAIL: r2" in log and "not a PDF" in log
    assert "Successfully downloaded: 2" in log and "Failed downloads: 2" in log


# --------------------------------------------------------------------------- title/abstract screening

def _answer(decision_line: str, code: str = "S1") -> str:
    return f"{decision_line}\nREASON: narrative review\nCONFIDENCE: HIGH\nEXCLUSION_CODE: {code}"


def test_a_screening_answer_is_one_of_three_labels_or_goes_to_a_person(monkeypatch):
    """`DECISION:` was copied as written: "[exclude]", "exclude - wrong design" and "include." went into the
    decisions file as labels nothing downstream knows. A record with no abstract was excluded on its title."""
    import ai_screen

    def one(answer: str, abstract: str = "An abstract.") -> dict:
        monkeypatch.setattr(ai_screen, "_invoke_claude", lambda prompt, timeout: answer)
        return ai_screen.screen_one("A title", abstract, "2024", "X", "J", "criteria")

    assert one(_answer("DECISION: EXCLUDE"))["decision"] == "exclude"
    assert one(_answer("DECISION: [EXCLUDE]"))["decision"] == "exclude"          # the prompt itself shows brackets
    assert one(_answer("DECISION: Exclude - wrong design."))["decision"] == "exclude"
    assert one(_answer("**DECISION:** INCLUDE", "NONE"))["decision"] == "include"
    for unreadable in ("DECISION: INCLUDE/EXCLUDE", "DECISION: probably not relevant", "I cannot judge this record.", ""):
        res = one(_answer(unreadable) if unreadable.startswith("DECISION") else unreadable)
        assert res["decision"] == "maybe" and res["reason"].startswith("NEEDS HUMAN REVIEW"), unreadable
        assert res["exclusion_code"] == "NONE"

    # no abstract: the model's exclusion on the title alone is not applied
    res = one(_answer("DECISION: EXCLUDE"), abstract="")
    assert res["decision"] == "maybe" and res["reason"].startswith("NEEDS HUMAN REVIEW") and "no abstract" in res["reason"]
    assert res["exclusion_code"] == "NONE" and "narrative review" in res["reason"]
    assert one(_answer("DECISION: INCLUDE", "NONE"), abstract="  ")["decision"] == "include"

    # the batched route applies the same two rules
    records = [{"Title": "t1", "Abstract": "a"}, {"Title": "t2", "Abstract": "a"}, {"Title": "t3", "Abstract": ""}]
    monkeypatch.setattr(ai_screen, "_invoke_claude", lambda prompt, timeout: (
        "RECORD 1 | DECISION: [EXCLUDE] | REASON: review | CONFIDENCE: HIGH | EXCLUSION_CODE: S1\n"
        "RECORD 2 | DECISION: EXCLUDED OR MAYBE | REASON: hm | CONFIDENCE: LOW | EXCLUSION_CODE: S1\n"
        "RECORD 3 | DECISION: EXCLUDE | REASON: review | CONFIDENCE: HIGH | EXCLUSION_CODE: S1\n"))
    out = ai_screen.screen_batch(records, "criteria")
    assert out[1]["decision"] == "exclude"
    assert out[2]["decision"] == "maybe" and out[2]["reason"].startswith("NEEDS HUMAN REVIEW")
    assert out[3]["decision"] == "maybe" and "no abstract" in out[3]["reason"] and out[3]["exclusion_code"] == "NONE"


# --------------------------------------------------------------------------- conflict resolution

def _resolve(tmp_path: Path, decisions: str) -> tuple[subprocess.CompletedProcess, Path]:
    proj = tmp_path / "projects" / "p"
    (proj / "02_search/round-01").mkdir(parents=True, exist_ok=True)
    (proj / "03_screening/round-01").mkdir(parents=True, exist_ok=True)
    ids = [line.split(",")[0] for line in decisions.strip().splitlines()[1:]]
    (proj / "02_search/round-01/dedupe.bib").write_text(
        "".join(f"@article{{{r},\n  title = {{Report {r}}}\n}}\n" for r in ids))
    (proj / "03_screening/round-01/decisions.csv").write_text(decisions)
    r = subprocess.run([sys.executable, str(HERE / "resolve_screening_conflicts.py"), "--project", "p"],
                       env={**os.environ, "MA_PIPE_ROOT": str(tmp_path)}, capture_output=True, text=True, timeout=120)
    return r, proj / "03_screening/round-01"


HEAD = "RecordID,Reviewer1_Decision,Reviewer2_Decision,Final_Decision,Final_Reason\n"


def test_the_resolver_refuses_a_decision_label_it_does_not_know(tmp_path):
    """Two reviewers who both wrote "included" (or "Include.") agreed on a label the advance list does not hold:
    the record was left out of included.bib. "yes" against "exclude" resolved to exclude. Exit 0 both times."""
    r, rd = _resolve(tmp_path, HEAD + "r1,include,include,,\nr2,included,included,,\nr3,yes,exclude,,\nr4,exclude,exclude,,\n")
    assert r.returncode != 0
    assert "r2" in r.stderr and "r3" in r.stderr and "'included'" in r.stderr and "'yes'" in r.stderr
    assert not (rd / "included.bib").exists()
    assert (rd / "decisions.csv").read_text() == HEAD + "r1,include,include,,\nr2,included,included,,\nr3,yes,exclude,,\nr4,exclude,exclude,,\n"

    # known labels in any case still resolve; "unclear" is one of them
    r, rd = _resolve(tmp_path, HEAD + "r1,Include,include ,,\nr2,maybe,exclude,,\nr3,unclear,unclear,,\nr4,exclude,exclude,,\n")
    assert r.returncode == 0, r.stderr
    bib = (rd / "included.bib").read_text()
    assert all(f"{{{rid}," in bib for rid in ("r1", "r2", "r3")) and "{r4," not in bib


# --------------------------------------------------------------------------- diagnostic test accuracy (R)

RSCRIPT = __import__("shutil").which("Rscript")
DTA = REPO / "ma-diagnostic-accuracy" / "assets" / "r"


def _has_r_pkgs(*pkgs: str) -> bool:
    if not RSCRIPT:
        return False
    expr = "q(status = as.integer(!all(sapply(c(%s), requireNamespace, quietly = TRUE))))" % ",".join(
        f'"{p}"' for p in pkgs)
    return subprocess.run([RSCRIPT, "-e", expr], capture_output=True).returncode == 0


def _dta(tmp_path: Path, table: str) -> subprocess.CompletedProcess:
    (tmp_path / "in.csv").write_text("study,test,TP,FP,FN,TN\n" + textwrap.dedent(table).strip() + "\n", encoding="utf-8")
    return subprocess.run([RSCRIPT, str(DTA / "dta_01_bivariate.R"), "in.csv", "t"], cwd=tmp_path, capture_output=True,
                          text=True, timeout=240)


@pytest.mark.skipif(not _has_r_pkgs("lme4", "ggplot2"), reason="R packages not available")
def test_dta_a_test_with_one_study_is_reported_as_not_pooled(tmp_path):
    """Test B (one study, 300 participants) was skipped with a console message: it was in no table, not in the
    report and not in the Results paragraph, which read as if the review had found test A only."""
    r = _dta(tmp_path, """
        s1,A,45,10,5,90
        s2,A,30,8,10,72
        s3,A,60,20,15,105
        s4,A,25,3,5,67
        s5,A,80,25,20,175
        s6,A,18,6,2,54
        s7,B,95,12,5,188
        """)
    assert r.returncode == 0, r.stderr[-2000:]
    assert [x["test"] for x in csv.DictReader((tmp_path / "tables/dta_pooled_t.csv").open())] == ["A"]
    (row,) = csv.DictReader((tmp_path / "tables/dta_not_pooled_t.csv").open())
    assert row["test"] == "B" and row["study"] == "s7" and row["participants"] == "300"
    assert abs(float(row["sens"]) - 0.95) < 1e-9 and abs(float(row["spec"]) - 0.94) < 1e-9
    results = (tmp_path / "manuscript_snippets/dta_t_results.md").read_text(encoding="utf-8")
    assert "For A (6 studies" in results
    assert "B was evaluated in one study (s7, 300 participants: 95 of 100 with and 188 of 200 without" in results
    assert "no summary estimate" in results
    assert "| B | s7 | 300 |" in (tmp_path / "dta_t.md").read_text(encoding="utf-8")


@pytest.mark.skipif(not _has_r_pkgs("lme4", "ggplot2"), reason="R packages not available")
def test_dta_no_test_with_two_studies_stops_before_writing(tmp_path):
    """Every test skipped: two tables holding only `""` were written before the script died on an unrelated line."""
    r = _dta(tmp_path, """
        s1,A,45,10,5,90
        s2,B,30,8,10,72
        """)
    assert r.returncode != 0 and "nothing to pool" in r.stderr
    assert not list((tmp_path / "tables").glob("*.csv")) and not (tmp_path / "dta_t.md").exists()


# --------------------------------------------------------------------------- project status

def test_a_freshly_initialised_project_has_no_completed_stage(tmp_path):
    """Right after init_project.py the status read "Completion: 22%" with Meta-Analysis and Quality Assurance
    ticked: the empty figures/ and tables/ folders and the unticked checklist counted as results."""
    from project_status import get_project_status

    for d in ("01_protocol", "02_search/round-01", "03_screening/round-01", "04_fulltext", "05_extraction",
              "06_analysis/figures", "06_analysis/tables", "07_manuscript", "08_reviews", "09_qa/checkpoints"):
        (tmp_path / d).mkdir(parents=True)                      # what init_project.py creates
    (tmp_path / "09_qa/pipeline-checklist.md").write_text("- [ ] 01_protocol complete\n")
    status = get_project_status(tmp_path)
    assert status["completion_percentage"] == 0
    assert not status["stages"]["06_analysis"]["validated"] and not status["stages"]["09_qa"]["validated"]

    # a zero-byte file left by a failed step is not a result either
    (tmp_path / "01_protocol/pico.yaml").touch()
    (tmp_path / "06_analysis/figures/.gitkeep").touch()
    assert get_project_status(tmp_path)["completion_percentage"] == 0

    (tmp_path / "01_protocol/pico.yaml").write_text("population: adults\n")
    (tmp_path / "06_analysis/figures/forest.png").write_bytes(b"\x89PNG")
    (tmp_path / "06_analysis/tables/pooled.csv").write_text("a\n1\n")
    (tmp_path / "09_qa/readiness.md").write_text("score 90\n")
    status = get_project_status(tmp_path)
    assert [k for k, v in status["stages"].items() if v["validated"]] == ["01_protocol", "06_analysis", "09_qa"]

    r = subprocess.run([sys.executable, str(HERE / "project_status.py"), "--project", str(tmp_path / "nowhere")],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode != 0 and "not found" in r.stderr


# --------------------------------------------------------------------------- PubMed date limit

def test_pubmed_one_sided_date_limit_is_sent_as_a_closed_range(monkeypatch):
    """ESearch ignores mindate or maxdate sent alone and returns the unrestricted count without a message, so
    `--mindate 2024` searched every year while the log said mindate: 2024."""
    import types

    sys.path.insert(0, str(REPO / "ma-search-bibliography" / "scripts"))
    calls = []

    class Handle:
        def __init__(self, data):
            self.data = data

        def close(self):
            pass

    def esearch(**kwargs):
        calls.append(kwargs)
        return Handle({"Count": "0", "WebEnv": "w", "QueryKey": "1"})

    bio = types.ModuleType("Bio")
    bio.Entrez = types.SimpleNamespace(esearch=esearch, efetch=None, read=lambda h: h.data)
    monkeypatch.setitem(sys.modules, "Bio", bio)
    import pubmed_fetch

    def sent(mindate, maxdate):
        calls.clear()
        report = pubmed_fetch.FetchReport()
        list(pubmed_fetch.fetch_pubmed_records("q", "a@b.c", None, mindate, maxdate, "pdat", 200, report=report))
        return calls[0].get("mindate"), calls[0].get("maxdate"), report.date_range

    assert sent("2024", None) == ("2024", "3000", ("2024", "3000"))
    assert sent(None, "2022/12/31") == ("1000", "2022/12/31", ("1000", "2022/12/31"))
    assert sent("2015", "2020") == ("2015", "2020", ("2015", "2020"))
    assert sent(None, None) == (None, None, None)
