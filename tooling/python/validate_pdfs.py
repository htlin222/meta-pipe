#!/usr/bin/env python3
"""Validate downloaded PDFs and write honest retrieval statuses into manifest.csv.

Open-access download pipelines routinely save publisher interstitials, cookie
walls and 403 pages under a .pdf name. Those files are not full texts, and
counting them as retrieved would overstate retrieval and, worse, feed an empty
"full text" into eligibility screening. This checks the actual bytes.

A file counts as a real PDF only if it starts with %PDF and yields extractable
text. Everything else is recorded as a failed retrieval, not a retrieval.

Statuses written to manifest.csv `retrieval_status`:
    retrieved_pdf   validated PDF on disk with extractable text
    pdf_invalid     a file was downloaded but is not a usable PDF (counted in the
                    summary; the row then gets one of the three statuses below)
    abstract_only   no usable PDF, but an abstract is available as the source
    registry_only   no PDF or abstract, but a registry record exists
    unavailable     nothing retrievable -- PRISMA "reports not retrieved"

When 04_fulltext/manifest.csv does not exist it is built first, one row per record that advanced
at screening (each active round's 03_screening/<round>/included.bib).

Usage:
    uv run tooling/python/validate_pdfs.py --project <name>
"""

from __future__ import annotations

import argparse
import csv
import os
from collections import Counter
from pathlib import Path


# Notes this script writes itself (so a rerun may replace them).
OWN_NOTES = ("validated PDF on disk", "open access via Unpaywall", "no OA PDF", "no PDF on disk", "download produced a non-PDF",
             "file on disk is not a usable PDF", "PDF on disk is not usable as full text")


def _root() -> Path:
    env = os.environ.get("MA_PIPE_ROOT")
    r = Path(env).resolve() if env else Path(__file__).resolve().parent.parent.parent
    assert (r / "projects").is_dir()
    return r


def is_real_pdf(path: Path) -> tuple[bool, str]:
    try:
        head = path.open("rb").read(5)
    except Exception as exc:  # noqa: BLE001
        return False, f"unreadable: {exc}"
    if head[:4] != b"%PDF":
        return False, f"not a PDF (starts with {head[:4]!r})"
    if path.stat().st_size < 10_000:
        return False, f"suspiciously small ({path.stat().st_size} bytes)"
    return True, ""


def text_problem(path: Path, min_chars: int) -> str:
    """Why this PDF cannot serve as a full text, or "" when it yields at least `min_chars` characters.

    The docstring above always said "yields extractable text" and `--min-text-chars`
    was always accepted, but the text was never looked at: a scanned image, or a
    download cut off after a valid header, was counted as `retrieved_pdf`.
    """
    try:
        from extract_pdf_text import extract_text_from_pdf
        res = extract_text_from_pdf(path) or {}
    except Exception as exc:  # noqa: BLE001 - the reason goes into the manifest
        return f"cannot be parsed ({type(exc).__name__}: {exc})"
    if res.get("error"):
        return f"cannot be parsed ({str(res['error'])[:120]})"
    n = len("".join((res.get("text") or "").split()))
    if n < min_chars:
        return (f"{n} characters of text on {res.get('total_pages', '?')} page(s), fewer than --min-text-chars "
                f"{min_chars} (a scanned image or a cut-off download?)")
    return ""


MANIFEST_COLUMNS = ["record_id", "doi", "pmid", "nctid", "title", "file_path", "retrieval_status",
                    "data_source", "needs_pdf", "access_notes"]


def screening_rows(proj: Path) -> list[dict]:
    """Rows of every screening database of the project: the project-wide file and one per search round.

    A project with several search rounds keeps a database in each `03_screening/<round>/`; reading
    only the project-wide file left every such record without an abstract at the full-text stage.
    """
    rows: list[dict] = []
    for path in [proj / "03_screening" / "screening-database.csv",
                 *sorted((proj / "03_screening").glob("round-*/screening-database.csv"))]:
        if path.is_file():
            with open(path, encoding="utf-8") as fh:
                rows.extend(csv.DictReader(fh))
    return rows


def build_manifest(proj: Path) -> list[dict]:
    """One manifest row per record that advanced at screening, from each active round's included.bib.

    Nothing else in the pipeline writes 04_fulltext/manifest.csv, so without this the documented
    Stage 04 commands stop at "manifest.csv not found".
    """
    import yaml
    from bibtexparser import loads

    pico = proj / "01_protocol" / "pico.yaml"
    protocol = yaml.safe_load(pico.read_text(encoding="utf-8")) if pico.is_file() else {}
    superseded = set((protocol or {}).get("superseded_search_rounds") or {})
    rows: dict[str, dict] = {}
    for bib in sorted((proj / "03_screening").glob("round-*/included.bib")):
        if bib.parent.name in superseded:
            continue
        for e in loads(bib.read_text(encoding="utf-8")).entries:
            rid = (e.get("ID") or "").strip()
            if rid and rid not in rows:
                rows[rid] = {**dict.fromkeys(MANIFEST_COLUMNS, ""), "record_id": rid, "doi": e.get("doi", ""),
                             "pmid": e.get("pmid", ""), "nctid": e.get("nctid", ""),
                             "title": " ".join((e.get("title") or "").split())}
    if not rows:
        raise SystemExit(f"ERROR: no 03_screening/round-*/included.bib with records in {proj}: run "
                         "resolve_screening_conflicts.py first; manifest.csv was not written")
    return list(rows.values())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--project", required=True)
    ap.add_argument("--min-text-chars", type=int, default=500)
    args = ap.parse_args()

    proj = _root() / "projects" / args.project
    man = proj / "04_fulltext" / "manifest.csv"
    pdf_dir = proj / "04_fulltext" / "pdf"

    abstracts = {}
    for r in screening_rows(proj):
        abstracts[r["RecordID"]] = (r.get("Abstract") or "").strip() or abstracts.get(r["RecordID"], "")

    if man.is_file():
        with open(man, encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            fields = list(reader.fieldnames or [])
            rows = list(reader)
        # a manifest made from the template has none of the status columns this script fills
        fields += [c for c in MANIFEST_COLUMNS if c not in fields]
    else:
        fields, rows = list(MANIFEST_COLUMNS), build_manifest(proj)
        man.parent.mkdir(parents=True, exist_ok=True)
        print(f"manifest.csv did not exist: built from included.bib ({len(rows)} records)")

    stats = Counter()
    no_text: list[str] = []
    for r in rows:
        rid = r["record_id"]
        cand = pdf_dir / f"{rid}.pdf"
        if cand.exists():
            ok, why = is_real_pdf(cand)
            unusable = text_problem(cand, args.min_text_chars) if ok else ""
            if unusable:
                # A real PDF that cannot be read as text: not a retrieved full text, but
                # the file is kept, because OCR or a second download can still rescue it.
                r["access_notes"] = f"PDF on disk is not usable as full text: {unusable}; file kept at {cand.relative_to(proj)}"
                r["file_path"] = ""
                stats["pdf_no_text"] += 1
                no_text.append(rid)
            elif ok:
                r["retrieval_status"] = "retrieved_pdf"
                r["file_path"] = str(cand.relative_to(proj))
                r["data_source"] = "pdf_fulltext"
                # How the file was obtained is not known here (it may have been added by hand),
                # so a note a person wrote is kept and only this script's own notes are replaced.
                if not r.get("access_notes") or r["access_notes"].startswith(OWN_NOTES):
                    r["access_notes"] = "validated PDF on disk"
                r["needs_pdf"] = "FALSE"
                stats["retrieved_pdf"] += 1
                continue
            if not unusable:
                # Set aside, not deleted: the file may be a short real PDF or a page worth reading.
                kept = cand.with_suffix(".not-a-pdf")
                cand.replace(kept)
                r["access_notes"] = f"file on disk is not a usable PDF: {why}; moved to {kept.relative_to(proj)}"
                r["file_path"] = ""
                stats["pdf_invalid"] += 1

        abstract = abstracts.get(rid, "")
        if abstract:
            r["retrieval_status"] = "abstract_only"
            r["data_source"] = "abstract"
            r["needs_pdf"] = "TRUE"
            if not r.get("access_notes"):
                r["access_notes"] = "no PDF on disk; abstract is the available source"
            stats["abstract_only"] += 1
        elif (r.get("nctid") or "").strip():
            r["retrieval_status"] = "registry_only"
            r["data_source"] = "registry"
            r["needs_pdf"] = "TRUE"
            stats["registry_only"] += 1
        else:
            r["retrieval_status"] = "unavailable"
            r["data_source"] = ""
            r["needs_pdf"] = "TRUE"
            if not r.get("access_notes"):
                r["access_notes"] = "no PDF on disk, no abstract, no registry record"
            stats["unavailable"] += 1

    with open(man, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    print(f"manifest.csv updated: {len(rows)} rows")
    for k, v in stats.most_common():
        print(f"  {k:16s} {v}")
    assessable = stats["retrieved_pdf"] + stats["abstract_only"]
    if no_text:
        print(f"\n{len(no_text)} PDF(s) on disk have no usable text and are NOT counted as retrieved "
              f"(OCR or replace them, then rerun): {', '.join(no_text[:10])}{' ...' if len(no_text) > 10 else ''}")
    print(f"\nassessable at full-text stage : {assessable}")
    print(f"not retrievable (PRISMA box)  : {stats['unavailable'] + stats['registry_only']}")


if __name__ == "__main__":
    main()
