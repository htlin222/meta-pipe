# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Build the sampling frame of Cochrane intervention reviews for the validation study.

Frame (protocol section 3.1): reviews in the Cochrane Database of Systematic Reviews
with a PubMed publication date inside the window, that are intervention reviews of
randomised trials and report >= MIN_STUDIES included studies in the abstract.
Automatic filters only narrow the frame; final eligibility is confirmed by hand
(protocol section 3.2) after sampling, never before, so the draw stays blind to outcomes.

Usage:
  uv run papers/validation-ldh/scripts/build_frame.py \
      --from 2026/07/01 --to 2026/12/15 --out papers/validation-ldh/data/frame.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
TOOL = "metapipe-validation"  # generic client name, no personal contact details
MIN_STUDIES = 3

EXCLUDE_TITLE = re.compile(
    r"diagnostic|accuracy|prognos|overview|qualitative|withdrawn|protocol|"
    r"network meta|individual participant|prevalence|cost|economic",
    re.I,
)
NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
}
N_STUDIES = re.compile(
    r"\b(?:we\s+)?includ\w*\s+(?:a\s+total\s+of\s+)?(\d+|[a-z]+(?:[-\s][a-z]+)?)\s+"
    r"(?:new\s+)?(?:randomi[sz]ed\s+|eligible\s+|parallel\W+group\s+)?"
    r"(?:controlled\s+)?(?:trials|studies|RCTs)",
    re.I,
)


def get(url: str, params: dict) -> bytes:
    params = {**params, "tool": TOOL}
    q = urllib.parse.urlencode(params)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(f"{url}?{q}", timeout=60) as r:
                return r.read()
        except Exception:  # noqa: BLE001 - network retry
            time.sleep(2 ** attempt)
    raise RuntimeError(f"E-utilities request failed: {url}")


def words_to_int(s: str) -> int | None:
    s = s.lower().replace("-", " ").strip()
    if s.isdigit():
        return int(s)
    total = 0
    for w in s.split():
        if w not in NUMBER_WORDS:
            return None
        total += NUMBER_WORDS[w]
    return total or None


def n_included(abstract: str) -> int | None:
    vals = [words_to_int(m.group(1)) for m in N_STUDIES.finditer(abstract)]
    vals = [v for v in vals if v]
    return max(vals) if vals else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", required=True)
    ap.add_argument("--to", dest="end", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    term = (f'"Cochrane Database Syst Rev"[jour] AND {a.start}:{a.end}[pdat] '
            'AND (randomized[tiab] OR randomised[tiab]) AND "systematic review"[pt]')
    res = json.loads(get(EUTILS + "esearch.fcgi",
                         {"db": "pubmed", "term": term, "retmax": 10000, "retmode": "json"}))
    pmids = sorted(res["esearchresult"]["idlist"], key=int)
    rows = []
    for i in range(0, len(pmids), 100):
        xml = get(EUTILS + "efetch.fcgi",
                  {"db": "pubmed", "id": ",".join(pmids[i:i + 100]), "retmode": "xml"})
        for art in ET.fromstring(xml).iter("PubmedArticle"):
            pmid = art.findtext(".//PMID")
            title = "".join(art.find(".//ArticleTitle").itertext())
            abstract = " ".join("".join(t.itertext()) for t in art.iter("AbstractText"))
            doi = next((e.text for e in art.iter("ArticleId") if e.get("IdType") == "doi"), "")
            date = art.find(".//PubMedPubDate[@PubStatus='pubmed']")
            n = n_included(abstract)
            reason = ""
            if EXCLUDE_TITLE.search(title):
                reason = "title: not an intervention review of RCTs"
            elif n is None:
                reason = "n_included not stated in abstract"
            elif n < MIN_STUDIES:
                reason = f"n_included < {MIN_STUDIES}"
            rows.append({
                "pmid": pmid, "doi": doi, "title": title,
                "pubmed_date": "-".join(date.findtext(k) or "" for k in ("Year", "Month", "Day")) if date is not None else "",
                "n_included_abstract": n or "", "auto_eligible": int(not reason),
                "auto_exclusion_reason": reason,
            })
        time.sleep(0.4)
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    k = sum(r["auto_eligible"] for r in rows)
    print(f"query: {term}\nretrieved {len(rows)} records; auto-eligible {k}; frame -> {a.out}")


if __name__ == "__main__":
    main()
