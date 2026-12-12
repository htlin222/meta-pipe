# JCMIT 2026 #54, post-submission check for Reviewer B: would adding Scopus recover the
# four conference-abstract-only trials that the PubMed-only runs missed?
# Run: uv run --no-project python -I scopus_missed_trials.py  (needs an Elsevier key; in a cloud
# session the proxy injects X-ELS-APIKey, so the placeholder below is overwritten).
import json, sys, urllib.request, urllib.parse
Q = {
 "KEYNOTE-756 (B1, cutoff 2023-12-10)": 'TITLE-ABS-KEY("KEYNOTE-756" OR "KEYNOTE 756") AND PUBYEAR < 2025',
 "CheckMate 7FL (B1, cutoff 2023-12-10)": 'TITLE-ABS-KEY("CheckMate 7FL" OR "CheckMate-7FL" OR "CA209-7FL") AND PUBYEAR < 2025',
 "APTneo (B1, cutoff 2023-12-10)": 'TITLE-ABS-KEY(APTneo) AND PUBYEAR < 2025',
 "Hecht 2009 (B3, cutoff 2009-12-31)": 'AUTHLASTNAME(Hecht) AND TITLE-ABS-KEY(pegfilgrastim) AND PUBYEAR < 2012',
}
Q2 = {
 "Ann Oncol 2023, neoadjuvant ICI in ER+/HR+ breast": 'SRCTITLE("Annals of Oncology") AND TITLE-ABS-KEY((pembrolizumab OR nivolumab) AND neoadjuvant AND breast AND (estrogen OR hormone OR "HR-positive" OR "ER-positive")) AND PUBYEAR = 2023',
 "Any 2023 source, atezolizumab + HER2 neoadjuvant (APTneo topic)": 'TITLE-ABS-KEY(atezolizumab AND trastuzumab AND pertuzumab AND neoadjuvant) AND PUBYEAR < 2024',
 "J Clin Oncol 2009, pegfilgrastim colorectal": 'SRCTITLE("Journal of Clinical Oncology") AND TITLE-ABS-KEY(pegfilgrastim AND colorectal) AND PUBYEAR = 2009',
}
Q.update(Q2)
for lab, q in Q.items():
    url = "https://api.elsevier.com/content/search/scopus?" + urllib.parse.urlencode({"query": q, "count": 25, "sort": "coverDate", "field": "dc:title,prism:coverDate,prism:publicationName,subtypeDescription,prism:doi,dc:creator"})
    r = urllib.request.Request(url, headers={"X-ELS-APIKey": "proxy-injected", "Accept": "application/json"})
    d = json.load(urllib.request.urlopen(r, timeout=60))["search-results"]
    print(f"\n== {lab}: total {d['opensearch:totalResults']}")
    for e in d.get("entry", []):
        if "error" in e: continue
        print(" ", e.get("prism:coverDate"), "|", e.get("subtypeDescription"), "|", (e.get("prism:publicationName") or "")[:40], "|", (e.get("dc:title") or "")[:110])
