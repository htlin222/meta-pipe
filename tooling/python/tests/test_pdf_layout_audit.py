"""Tests for the rendered-PDF layout audit and the Typst table-break lint rule (L017)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def _load(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


audit_mod = _load(REPO / "ma-publication-quality/scripts/pdf_layout_audit.py")
lint_mod = _load(REPO / "ma-manuscript-quarto/scripts/lint_qmd.py")


def _pdf(path: Path, texts: list[tuple[float, float, str]]) -> Path:
    """Write a one-page US-letter PDF with Helvetica 10 pt text at (x, y-from-bottom)."""
    stream = "".join(f"BT /F1 10 Tf {x} {y} Td ({t}) Tj ET\n" for x, y, t in texts).encode()
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> "
        b"/Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"endstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    path.write_bytes(bytes(out))
    return path


BODY = [(72, 700 - 14 * i, f"Row {i} of a table that fits on the page") for i in range(20)]
FOOTER = [(303, 40, "14")]


def test_clean_page_passes(tmp_path):
    report = audit_mod.audit(_pdf(tmp_path / "ok.pdf", BODY + FOOTER))
    assert report["status"] == "PASS", report["pages"]


def test_stacked_rows_fail_as_overprint(tmp_path):
    stacked = [(72, 60, f"Overflow row {i} drawn at the same place") for i in range(6)]
    report = audit_mod.audit(_pdf(tmp_path / "bad.pdf", BODY + FOOTER + stacked))
    issues = report["pages"][0]["issues"]
    assert report["status"] == "FAIL"
    assert any(i.startswith("overprint") for i in issues)


def test_text_below_page_number_fails(tmp_path):
    report = audit_mod.audit(_pdf(tmp_path / "foot.pdf", BODY + FOOTER + [(72, 20, "lost table row")]))
    assert any(i.startswith("past-footer") for i in report["pages"][0]["issues"])


def test_text_off_page_fails(tmp_path):
    report = audit_mod.audit(_pdf(tmp_path / "off.pdf", BODY + FOOTER + [(580, 400, "clipped column text")]))
    assert any(i.startswith("off-page") for i in report["pages"][0]["issues"])


def test_cli_writes_evidence_and_exit_code(tmp_path):
    pdf = _pdf(tmp_path / "bad.pdf", BODY + FOOTER + [(72, 60, f"row {i} stacked here") for i in range(6)])
    rc = audit_mod.main(["--pdf", str(pdf), "--png-dir", str(tmp_path / "png"), "--json", str(tmp_path / "a.json")])
    assert rc == 1
    assert (tmp_path / "png/page-001.png").is_file()
    assert (tmp_path / "png/contact_sheet.png").is_file()


QMD = """---
title: "x"
format:
  typst:
    toc: false
    papersize: a4
---

Text.
"""


def test_l017_flags_and_fixes_typst_without_breakable_tables(tmp_path):
    qmd = tmp_path / "index.qmd"
    qmd.write_text(QMD)
    assert "L017" in {d.rule for d in lint_mod.lint_file(qmd)}
    fixes, text = lint_mod.fix_file(qmd)
    assert fixes >= 1 and 'kind: "quarto-float-tbl"' in text
    qmd.write_text(text)
    assert "L017" not in {d.rule for d in lint_mod.lint_file(qmd)}
    import yaml
    typst = yaml.safe_load(text.split("---")[1])["format"]["typst"]
    assert "breakable: true" in typst["include-in-header"]["text"] and typst["papersize"] == "a4"


def test_l017_template_is_clean():
    template = REPO / "ma-manuscript-quarto/assets/quarto/index.qmd"
    assert "L017" not in {d.rule for d in lint_mod.lint_file(template)}
