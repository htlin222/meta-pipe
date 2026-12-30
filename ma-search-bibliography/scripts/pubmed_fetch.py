#!/usr/bin/env python3
"""Fetch PubMed records with E-utilities and write a BibTeX file."""

from __future__ import annotations

import argparse
import datetime as dt
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
import os

from env_utils import load_dotenv


def sanitize_key(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "", text)
    return cleaned[:40] or "key"


def bib_escape(text: str) -> str:
    if text is None:
        return ""
    text = text.replace("\n", " ").replace("\r", " ").strip()
    text = text.replace("{", "\\{").replace("}", "\\}")
    return text


def extract_year(pubdate: Dict[str, Any]) -> str:
    if not pubdate:
        return ""
    year = pubdate.get("Year")
    if year:
        return str(year)
    medline_date = pubdate.get("MedlineDate", "")
    match = re.search(r"(19|20)\d{2}", str(medline_date))
    return match.group(0) if match else ""


def format_authors(author_list: List[Dict[str, Any]]) -> str:
    if not author_list:
        return ""
    names = []
    for author in author_list:
        last = author.get("LastName")
        initials = author.get("Initials")
        if last and initials:
            names.append(f"{last}, {initials}")
        elif last:
            names.append(str(last))
    return " and ".join(names)


def build_bib_entry(article: Dict[str, Any], note: str) -> Optional[str]:
    medline = article.get("MedlineCitation", {})
    article_data = medline.get("Article", {})

    title = article_data.get("ArticleTitle", "")
    journal = article_data.get("Journal", {}).get("Title", "")
    journal_issue = article_data.get("Journal", {}).get("JournalIssue", {})
    pubdate = journal_issue.get("PubDate", {})

    year = extract_year(pubdate)
    authors = format_authors(article_data.get("AuthorList", []) or [])

    pmid = medline.get("PMID", "")

    doi = ""
    article_ids = article.get("PubmedData", {}).get("ArticleIdList", [])
    for item in article_ids:
        try:
            if item.attributes.get("IdType") == "doi":
                doi = str(item)
        except Exception:
            continue

    volume = journal_issue.get("Volume", "")
    issue = journal_issue.get("Issue", "")
    pages = article_data.get("Pagination", {}).get("MedlinePgn", "")

    first_author = authors.split(" and ")[0] if authors else "unknown"
    key = sanitize_key(f"{first_author}{year}{pmid}")

    fields = {
        "title": title,
        "author": authors,
        "journal": journal,
        "year": year,
        "volume": volume,
        "number": issue,
        "pages": pages,
        "doi": doi,
        "pmid": str(pmid),
        "note": note,
    }

    bib_lines = [f"@article{{{key},"]
    for k, v in fields.items():
        if v:
            bib_lines.append(f"  {k} = {{{bib_escape(str(v))}}},")
    bib_lines.append("}\n")
    return "\n".join(bib_lines)


def build_book_entry(book: Dict[str, Any], note: str) -> Optional[str]:
    """BibTeX for an NCBI Bookshelf record (efetch returns these as PubmedBookArticle)."""
    document = book.get("BookDocument", {})
    pmid = str(document.get("PMID", "")).strip()
    book_data = document.get("Book", {})
    title = document.get("ArticleTitle", "") or book_data.get("BookTitle", "")
    publisher = book_data.get("Publisher", {}).get("PublisherName", "")
    year = extract_year(book_data.get("PubDate", {}))
    authors = format_authors(document.get("AuthorList", []) or book_data.get("AuthorList", []) or [])
    first_author = authors.split(" and ")[0] if authors else "unknown"
    key = sanitize_key(f"{first_author}{year}{pmid}")
    fields = {
        "title": title,
        "author": authors,
        "publisher": publisher,
        "year": year,
        "pmid": pmid,
        "note": f"{note};pubmed_type=bookshelf" if note else "pubmed_type=bookshelf",
    }
    bib_lines = [f"@book{{{key},"]
    for k, v in fields.items():
        if v:
            bib_lines.append(f"  {k} = {{{bib_escape(str(v))}}},")
    bib_lines.append("}\n")
    return "\n".join(bib_lines)


def record_pmid(record: Dict[str, Any]) -> str:
    if "BookDocument" in record:
        return str(record["BookDocument"].get("PMID", "")).strip()
    return str(record.get("MedlineCitation", {}).get("PMID", "")).strip()


def records_in(parsed: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Journal articles and Bookshelf documents, in the order efetch returned them."""
    return list(parsed.get("PubmedArticle", [])) + list(parsed.get("PubmedBookArticle", []))


OPEN_MINDATE, OPEN_MAXDATE = "1000", "3000"  # the open side of a one-sided date limit


class FetchReport:
    """What esearch promised and what efetch delivered (filled in while fetching)."""

    def __init__(self) -> None:
        self.esearch_count = 0
        self.date_range: Optional[tuple] = None  # (mindate, maxdate) as sent to ESearch
        self.unretrievable: List[str] = []


def fetch_pubmed_records(
    query: str,
    email: str,
    api_key: Optional[str],
    mindate: Optional[str],
    maxdate: Optional[str],
    datetype: str,
    batch_size: int,
    report: Optional[FetchReport] = None,
    strict: bool = False,
) -> Iterable[Dict[str, Any]]:
    from Bio import Entrez  # imported lazily

    Entrez.email = email
    if api_key:
        Entrez.api_key = api_key
    report = report if report is not None else FetchReport()

    esearch_kwargs: Dict[str, Any] = {
        "db": "pubmed",
        "term": query,
        "usehistory": "y",
        "retmax": 0,
    }
    if mindate or maxdate:
        # ESearch applies a date range only when BOTH bounds are sent; with one of them
        # it returns the unrestricted result and says nothing (checked against the live
        # API on 2026-12-29: a query counted 911 with mindate=2024 alone, 911 with no
        # date at all, and 625 with mindate=2024&maxdate=3000). So the open side is
        # filled in, and the bounds actually sent are kept for the search log.
        mindate, maxdate = mindate or OPEN_MINDATE, maxdate or OPEN_MAXDATE
        esearch_kwargs.update({"datetype": datetype, "mindate": mindate, "maxdate": maxdate})
        report.date_range = (mindate, maxdate)

    handle = Entrez.esearch(**esearch_kwargs)
    search = Entrez.read(handle)
    handle.close()

    if "Count" not in search:
        raise SystemExit("PubMed response did not contain an ESearch count")
    count = int(search["Count"])
    report.esearch_count = count
    webenv = search.get("WebEnv")
    query_key = search.get("QueryKey")

    unique_ids = set()

    def accept(record: Dict[str, Any], where: str) -> Dict[str, Any]:
        pmid = record_pmid(record)
        if not pmid or pmid in unique_ids:
            raise SystemExit(f"PubMed returned a missing or repeated PMID {where}")
        unique_ids.add(pmid)
        return record

    for start in range(0, count, batch_size):
        handle = Entrez.efetch(
            db="pubmed",
            rettype="medline",
            retmode="xml",
            retstart=start,
            retmax=batch_size,
            webenv=webenv,
            query_key=query_key,
        )
        records = Entrez.read(handle)
        handle.close()
        for record in records_in(records):
            yield accept(record, f"at offset {start}")
    if len(unique_ids) == count:
        return

    # Some IDs esearch counted never came back from the history server. Name them, ask for
    # them once more by ID, and log any that still do not come back instead of discarding
    # the whole search (NCBI Bookshelf and in-process records do this; #109).
    expected_ids: List[str] = []
    for start in range(0, count, 10000):
        handle = Entrez.esearch(db="pubmed", term=query, retstart=start, retmax=10000,
                                **{k: v for k, v in esearch_kwargs.items()
                                   if k in {"datetype", "mindate", "maxdate"}})
        expected_ids.extend(str(i) for i in Entrez.read(handle).get("IdList", []))
        handle.close()
    missing = [pmid for pmid in dict.fromkeys(expected_ids) if pmid not in unique_ids]
    if missing:
        handle = Entrez.efetch(db="pubmed", rettype="medline", retmode="xml", id=",".join(missing))
        for record in records_in(Entrez.read(handle)):
            if record_pmid(record) in missing:
                yield accept(record, "in the by-ID retry")
        handle.close()
    report.unretrievable = [pmid for pmid in missing if pmid not in unique_ids]
    accounted = len(unique_ids) + len(report.unretrievable)
    if accounted != count:
        raise SystemExit(f"PubMed retrieval incomplete: expected {count}, received {len(unique_ids)} "
                         f"unique records and could name only {len(report.unretrievable)} missing IDs")
    if report.unretrievable:
        message = (f"PubMed efetch returned no record for {len(report.unretrievable)} of {count} IDs: "
                   + ", ".join(report.unretrievable))
        if strict:
            raise SystemExit(message)
        print(f"WARNING: {message}. They are listed in the log as unretrievable_ids.")


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Fetch PubMed records and write BibTeX.")
    parser.add_argument("--query", required=True, help="PubMed query string")
    parser.add_argument("--email", required=True, help="Contact email for NCBI")
    parser.add_argument("--api-key", default=None, help="NCBI API key (or PUBMED_API_KEY env)")
    parser.add_argument("--mindate", default=None, help="Start date (YYYY/MM/DD)")
    parser.add_argument("--maxdate", default=None, help="End date (YYYY/MM/DD)")
    parser.add_argument("--datetype", default="pdat", help="Date type (pdat or edat)")
    parser.add_argument("--batch-size", type=int, default=200, help="Fetch batch size")
    parser.add_argument("--note", default="round-01", help="Note to store in BibTeX entries")
    parser.add_argument("--out-bib", required=True, help="Output .bib path")
    parser.add_argument("--out-log", required=True, help="Output log path")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail if any PMID counted by esearch cannot be fetched (default: log it as unretrievable)",
    )
    args = parser.parse_args()

    out_bib = Path(args.out_bib)
    out_log = Path(args.out_log)

    entries: List[str] = []
    count = 0
    api_key = args.api_key or os.getenv("PUBMED_API_KEY")
    report = FetchReport()

    for record in fetch_pubmed_records(
        query=args.query,
        email=args.email,
        api_key=api_key,
        mindate=args.mindate,
        maxdate=args.maxdate,
        datetype=args.datetype,
        batch_size=args.batch_size,
        report=report,
        strict=args.strict,
    ):
        if "BookDocument" in record:
            entry = build_book_entry(record, note=args.note)
        else:
            entry = build_bib_entry(record, note=args.note)
        if entry:
            entries.append(entry)
            count += 1

    out_bib.write_text("\n".join(entries))

    log_lines = [
        f"date: {dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "")}Z",
        f"query: {args.query}",
        f"count: {count}",
        f"retrieved: {count}",
        f"total_available: {count}",
        f"esearch_count: {report.esearch_count}",
        f"unretrievable_ids: {','.join(report.unretrievable)}",
        "complete: true",
        f"mindate: {report.date_range[0] if report.date_range else ''}",
        f"maxdate: {report.date_range[1] if report.date_range else ''}",
        f"datetype: {args.datetype}",
        f"batch_size: {args.batch_size}",
    ]
    out_log.write_text("\n".join(log_lines) + "\n")


if __name__ == "__main__":
    main()
