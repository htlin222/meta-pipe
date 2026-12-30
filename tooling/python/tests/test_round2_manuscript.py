"""Round 2 regressions: manuscript build and submission checks that passed without checking.

Each test is one GitHub issue. The build tests run the real ``build_manuscript.sh`` on a
throw-away project; Quarto is replaced by a small stub on PATH, so they also run where Quarto
is not installed. The stub writes the manuscript source text into the output file, which is
what the build's checks read.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

REPO = Path(__file__).resolve().parents[3]
END = REPO / "ma-end-to-end/scripts"
SEARCH = REPO / "ma-search-bibliography/scripts"
MANUSCRIPT = REPO / "ma-manuscript-quarto/scripts"

INDEX = """---
title: "Fixture"
bibliography: references.bib
---

## Introduction {#sec-intro}

Reporting followed PRISMA [@Page2021].
"""
BIB = "@article{Page2021,\n  title = {PRISMA 2020},\n  doi = {10.1136/bmj.n71},\n}\n"

# Stand-in for `quarto`: `--version`, and `render index.qmd --to <format>` writing index.<ext>
# into project.output-dir of _quarto.yml (else next to the source), like Quarto does.
QUARTO_STUB = r'''
import os
import sys
from pathlib import Path

import yaml

args = sys.argv[1:]
if args == ["--version"]:
    print("0.0.0-stub")
    raise SystemExit(0)
assert args[:3] == ["render", "index.qmd", "--to"], args
ext = {"typst": "pdf"}.get(args[3], args[3])
source = Path("index.qmd").read_text()
config = Path("_quarto.yml")
project = (yaml.safe_load(config.read_text()) or {}).get("project", {}) if config.is_file() else {}
out = Path(project.get("output-dir", ".")) / f"index.{ext}"
if os.environ.get("QUARTO_STUB_NO_OUTPUT"):
    raise SystemExit(0)
out.parent.mkdir(parents=True, exist_ok=True)
body = " ".join(source.split("---", 2)[2].split())
if ext == "pdf":
    text = body.replace("\\", "").replace("(", "").replace(")", "")
    stream = f"BT /F1 9 Tf 40 700 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    data, offsets = b"%PDF-1.4\n", []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += b"%d 0 obj\n" % number + obj + b"\nendobj\n"
    xref = len(data)
    data += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    data += b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % xref
    out.write_bytes(data)
else:
    out.write_text(f"<html><body><p>{body}</p></body></html>\n")
'''


def put(root, relative, text):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def cli(script, *args, expected=0):
    result = subprocess.run([sys.executable, str(script), *map(str, args)], capture_output=True, text=True)
    assert result.returncode == expected, result.stdout + result.stderr
    return result.stdout


class Build:
    """A one-project repository whose module folders are links to this checkout."""

    def __init__(self, tmp_path):
        self.repo = tmp_path / "repo"
        self.repo.mkdir()
        for name in ("ma-manuscript-quarto", "ma-end-to-end", "ma-publication-quality", "tooling"):
            (self.repo / name).symlink_to(REPO / name, target_is_directory=True)
        self.project = self.repo / "projects/fixture"
        self.manuscript = self.project / "07_manuscript"
        put(self.manuscript, "index.qmd", INDEX)
        put(self.manuscript, "references.bib", BIB)
        stub = put(tmp_path, "bin/quarto_stub.py", QUARTO_STUB)
        quarto = put(tmp_path, "bin/quarto", f'#!/bin/sh\nexec "{sys.executable}" "{stub}" "$@"\n')
        quarto.chmod(0o755)
        # The length check runs (a missing benchmark fails the build) against a range any text meets:
        # lengths are not under test here.
        put(self.manuscript, "01_introduction.qmd", "# Introduction\n\nA sentence of the introduction.\n")
        bench = put(tmp_path, "length-benchmark.json", '{"label": "fixture", "papers": [], "summary": {"main_text": [0, 100000]}}')
        self.env = {**os.environ, "PATH": f"{quarto.parent}{os.pathsep}{os.environ['PATH']}",
                    "LENGTH_BENCHMARK": str(bench)}

    def run(self, *args):
        script = self.repo / "ma-manuscript-quarto/scripts/build_manuscript.sh"
        return subprocess.run(["bash", str(script), "--project", "fixture", *args],
                              capture_output=True, text=True, env=self.env)

    def receipt(self):
        return self.project / "09_qa/render_validation.json"


@pytest.fixture
def build(tmp_path):
    fixture = Build(tmp_path)
    passing = fixture.run()
    assert passing.returncode == 0 and "ALL CHECKS PASSED" in passing.stdout, passing.stdout + passing.stderr
    return fixture


def test_build_fails_when_qmd_lint_reports_errors(build):
    """#85: lint_qmd.py exited 2 (L001) and the build still printed ALL CHECKS PASSED, exit 0."""
    index = build.manuscript / "index.qmd"
    index.write_text(index.read_text() + "\n## Probe {#sec-probe_case}\n\nText.\n")
    cli(MANUSCRIPT / "lint_qmd.py", "--dir", build.manuscript, expected=2)

    result = build.run()

    assert "L001" in (build.project / "09_qa/qmd_lint.md").read_text()
    assert result.returncode != 0, result.stdout
    assert "ALL CHECKS PASSED" not in result.stdout
    assert "Lint: errors found" in result.stdout

    # A linter that cannot run is not a lint result either (it exits 1, like "warnings only").
    index.write_text(INDEX)
    (build.manuscript / "index.qmd").rename(build.manuscript / "_index.qmd")
    put(build.manuscript, "notes.txt", "no .qmd or .md file left for the linter")
    result = build.run()
    assert result.returncode != 0 and "ALL CHECKS PASSED" not in result.stdout, result.stdout


def test_citation_with_locator_is_checked_by_its_key(build):
    """#82: "[@Page2021, p. 3]" was read as the key "Page2021p.3" and rejected as missing."""
    sys.path.insert(0, str(MANUSCRIPT))
    from citation_keys import citation_keys

    assert citation_keys("[@Page2021, p. 3]") == {"Page2021"}
    assert citation_keys("As @Moher2009 [chap. 2] said [see @Page2021, pp. 3-4; -@{Cochrane 2019}, sec. 1].") == {
        "Moher2009", "Page2021", "Cochrane 2019"}
    assert citation_keys("@fig-forest and [@tbl-sof; @doi:10.1136/bmj.n71.] by a@b.org `@code`") == {
        "doi:10.1136/bmj.n71"}

    index = build.manuscript / "index.qmd"
    index.write_text(INDEX.replace("[@Page2021]", "[@Page2021, p. 3]"))
    result = build.run()
    assert result.returncode == 0, result.stdout
    assert "Page2021p.3" not in result.stdout
    assert "QMD files use 1 unique citation keys" in result.stdout

    # The check still blocks a key that is not in the bibliography, locator or not.
    index.write_text(INDEX.replace("[@Page2021]", "[@Page2021, p. 3; see @Page2020, chap. 2]"))
    result = build.run()
    assert result.returncode != 0 and "- @Page2020" in result.stdout, result.stdout
    assert "Page2020chap" not in result.stdout


def test_render_validation_needs_a_fresh_output_in_the_validated_place(build):
    """#83 (1): a PDF left from an earlier render was validated in place of the new one."""
    first = build.run("--render", "--formats", "pdf")
    assert first.returncode == 0 and build.receipt().is_file(), first.stdout + first.stderr
    accepted = build.manuscript / "index.pdf"
    stale = accepted.read_bytes()

    # Quarto now writes somewhere the build and the submission gate never look.
    index = build.manuscript / "index.qmd"
    index.write_text(index.read_text() + "\nFRESHMARKER appears only in the new render.\n")
    put(build.manuscript, "_quarto.yml", "project:\n  output-dir: alternate-render\n")
    result = build.run("--render", "--formats", "pdf")
    assert result.returncode != 0 and "ALL CHECKS PASSED" not in result.stdout, result.stdout
    assert "alternate-render" in result.stdout
    assert not build.receipt().exists()
    assert accepted.read_bytes() == stale  # the earlier file is neither validated nor destroyed

    # Quarto exits 0 without writing the file: the earlier PDF must not stand in for it.
    (build.manuscript / "_quarto.yml").unlink()
    build.env["QUARTO_STUB_NO_OUTPUT"] = "1"
    result = build.run("--render", "--formats", "pdf")
    assert result.returncode != 0 and "did not produce" in result.stdout, result.stdout
    assert not build.receipt().exists()
    assert accepted.read_bytes() == stale

    # A real render to the configured, inspected directory is validated there, with a receipt.
    del build.env["QUARTO_STUB_NO_OUTPUT"]
    put(build.manuscript, "_quarto.yml", "project:\n  output-dir: _manuscript\n")
    result = build.run("--render", "--formats", "pdf")
    assert result.returncode == 0, result.stdout + result.stderr
    assert b"FRESHMARKER" in (build.manuscript / "_manuscript/index.pdf").read_bytes()
    assert json.loads(build.receipt().read_text())["formats"] == ["pdf"]


@pytest.mark.parametrize("formats", ["", " , ", "pdf,,html", "pdf,epub", "typst"])
def test_render_rejects_empty_and_unsupported_format_lists(build, formats):
    """#83 (2): --formats '' rendered nothing, reported success and wrote a receipt for [""]."""
    result = build.run("--render", "--formats", formats)
    assert result.returncode != 0, result.stdout
    assert "ALL CHECKS PASSED" not in result.stdout
    assert "--formats" in result.stderr
    assert not build.receipt().exists()
    assert not list(build.manuscript.rglob("index.pdf"))


def test_review_digest_covers_nmakit_tables_and_figures(tmp_path):
    """#84: only nmakit/summary.json was fingerprinted, so a changed estimate kept the reviewed digest."""
    put(tmp_path, "06_analysis/nmakit/summary.json", '{"reference": "placebo"}\n')
    table = put(tmp_path, "06_analysis/nmakit/tables/effects_vs_reference.csv", "treatment,estimate\nA,0.83\n")
    figure = put(tmp_path, "06_analysis/nmakit/figures/forest.png", "png bytes v1")
    preview = put(tmp_path, "06_analysis/nmakit/figures/.preview/forest.png", "preview v1")
    digest = lambda: cli(END / "hash_artifacts.py", "--root", tmp_path, "--review-digest").strip()
    manifest = tmp_path / "09_qa/artifact_hashes.json"
    cli(END / "hash_artifacts.py", "--root", tmp_path)
    recorded = json.loads(manifest.read_text())["files"]["analysis"]
    assert {"06_analysis/nmakit/tables/effects_vs_reference.csv", "06_analysis/nmakit/figures/forest.png"} <= set(recorded)
    reviewed = digest()

    table.write_text("treatment,estimate\nA,8.30\n")
    changed_table = digest()
    assert changed_table != reviewed
    assert "Changed artifact: 06_analysis/nmakit/tables/effects_vs_reference.csv" in cli(
        END / "hash_artifacts.py", "--root", tmp_path, "--verify", manifest, expected=1)

    figure.write_text("png bytes v2")
    changed_figure = digest()
    assert changed_figure != changed_table

    # Preview rasters in a hidden folder are scratch files, not results.
    preview.write_text("preview v2")
    assert digest() == changed_figure


def test_traceability_counts_final_studies_from_fulltext_dispositions(tmp_path):
    """#86: the table reported the title/abstract includes as the studies in the final synthesis."""
    records = [f"r{n:02d}" for n in range(1, 25)]
    advancing, included = records[:18], records[:13]  # r18 not retrieved, r14-r17 excluded at full text
    biblio = "".join(f"@article{{{rid}, title={{Report {rid}}}}}\n" for rid in records)
    search = tmp_path / "02_search/round-01"
    put(search, "dedupe.bib", biblio)
    put(search, "results.bib", biblio)
    put(search, "queries.txt", "[pubmed]\nfixture\n")
    put(search, "log.md", "query: fixture\ndate: 2025-01-02\nretrieved: 24\ntotal_available: 24\n")
    put(search, "db_counts.csv", "database,retrieved\npubmed,24\ntotal,24\n")
    put(search, "dedupe.log", "deduped_records: 24\n")
    cli(SEARCH / "search_audit.py", "--root", tmp_path, "--round", "round-01")
    # The repository's dual-screening sheet: Final_Decision, and one advancing record without an abstract.
    put(tmp_path, "03_screening/round-01/decisions.csv", "RecordID,Abstract,Reviewer1_Decision,Reviewer2_Decision,Final_Decision\n"
        + "".join(f"{rid},{'' if rid == 'r18' else 'text'},{d},{d},{d}\n"
                  for rid in records for d in ["include" if rid in advancing else "exclude"]))
    put(tmp_path, "04_fulltext/manifest.csv", "record_id,file_path\n"
        + "".join(f"{rid},{'' if rid == 'r18' else rid + '.pdf'}\n" for rid in advancing))
    put(tmp_path, "04_fulltext/fulltext_decisions.csv", "record_id,FT_Final_Decision,FT_Exclusion_Code\n"
        + "".join(f"{rid},include,NONE\n" for rid in included)
        + "".join(f"{rid},exclude,P1\n" for rid in advancing[13:17]) + "r18,not_retrieved,NOT_RETRIEVED\n")
    # 13 included reports of 12 studies: r12 and r13 report the same trial.
    put(tmp_path, "05_extraction/extraction.csv", "record_id,study_id\n"
        + "".join(f"{rid},s{min(n, 12)}\n" for n, rid in enumerate(included, 1)))
    methods = put(tmp_path, "07_manuscript/02_methods.qmd", "## Study Selection\n\nText.\n")

    flow = tmp_path / "flow.md"
    cli(MANUSCRIPT / "prisma_flow.py", "--strict", "--root", tmp_path, "--out", flow)
    assert "- Reports assessed for eligibility: 17" in flow.read_text()
    assert "- Studies included: 12" in flow.read_text()

    cli(MANUSCRIPT / "insert_traceability_table.py", "--root", tmp_path)  # documented call, default column
    text = methods.read_text()
    assert "| Screening | Records screened | 24 |" in text  # Final_Decision found by the default lookup
    assert "| Screening | Records included | 18 |" in text
    assert "| Inclusion | Reports assessed (full text) | 17 |" in text
    assert "| Inclusion | Studies included | 12 |" in text
    assert "We included 12 studies in the final synthesis." in text
    assert "We included 18 studies" not in text

    # Without a report-to-study link the final count is unknown: say so, never fall back to screening.
    (tmp_path / "05_extraction/extraction.csv").unlink()
    result = subprocess.run([sys.executable, str(MANUSCRIPT / "insert_traceability_table.py"), "--root", tmp_path],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "Studies included" in result.stderr
    text = methods.read_text()
    assert "| Inclusion | Studies included | NA |" in text
    assert "studies in the final synthesis" not in text
