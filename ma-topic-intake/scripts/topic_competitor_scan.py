#!/usr/bin/env python3
"""Competitor scan for candidate meta-analysis topics: PROSPERO + INPLASY + OSF + recent PubMed SR/NMA.

Runs before a topic is chosen (Stage 00). For each candidate in a YAML file it:
  1. checks the three protocol registries are answering (positive controls: a known PROSPERO,
     INPLASY and OSF record must come back);
  2. searches PROSPERO, INPLASY (inplasy.com) and OSF Registries (osf.io/registries) for
     registrations overlapping the condition x intervention;
  3. searches PubMed for SR/MA/NMA published in the last N years on the same PICO;
  4. optionally runs PROSPERO's similar-records check (--similar; needs a PROSPERO login token);
  5. applies the fail-closed decision rule below and writes an opportunity database.

Decision rule (first match wins):
    any required search failed            -> UNKNOWN          (never read a failure as zero hits)
    overlapping active protocol           -> HOLD_OR_REJECT
    equivalent recent SR/NMA              -> REJECT
    connected RCT network      == false   -> REJECT
    transitivity defensible    == false   -> REJECT
    substantive novelty        == false   -> REJECT
    any of those three not yet assessed   -> PENDING_REVIEW   (scan clean; human gates open)
    otherwise                             -> GO

Overlap is judged on titles (all that the registries' public searches return): HIGH when a title
names a condition synonym AND an intervention synonym AND (if `pico.setting` is given) a
setting/line-of-therapy term; PARTIAL for the condition only. `exclude_terms` (another
population or line) and non-competing designs (case reports, economic evaluations) cap at PARTIAL.

A HIGH, ongoing, recent PROSPERO / INPLASY / OSF record blocks the topic when its design matches (for an NMA
candidate the title must signal a comparative synthesis: network / comparative / versus ...).
OSF has no review-status field: a recent registration that is not withdrawn counts as ongoing
(fail-closed); OSF registrations that are not SR/MA (primary-study preregistrations) cap at PARTIAL.

The same review is often registered in more than one registry. Records from different registries
whose titles are near-identical (and registered within 2 years of each other), or where one title
cites the other's registration number, are grouped as one
review: it is listed once (PROSPERO, then INPLASY, then OSF record first) with
`also_registered_as`, an adjudication of any one ID applies to the whole group, and an OSF copy
takes its status from a PROSPERO/INPLASY copy instead of being assumed ongoing.
HIGH records whose design does not match go to `needs_adjudication`; while any remain
unadjudicated the topic cannot be GO. A human settles each flagged record via `adjudications`
in the YAML (verdict: overlap | different); `different` removes it, `overlap` blocks.
A registry record with no title, status or year, and a HIGH PubMed review with no usable
publication date when `key_trials` are dated, cannot be cleared by the scan: they also go to
`needs_adjudication` (missing metadata is never read as "no overlap").

A recent review counts as "equivalent" only if it is HIGH overlap, matches the design
(NMA candidates need an NMA), and was published on/after the newest `key_trials` date,
i.e. it may already contain the new evidence. Older reviews are reported as `latest_nma`.

Usage (from tooling/python):
  uv run ../../ma-topic-intake/scripts/topic_competitor_scan.py \
      --candidates ../../ma-topic-intake/references/competitor-scan-candidates.example.yaml
  uv run ../../ma-topic-intake/scripts/topic_competitor_scan.py --candidates c.yaml --project my-nma
Outputs: scan.json (all evidence + queries), opportunities.csv, report.md.
A search that returns more hits than --max-records is TRUNCATED and also counts as failed.
PROSPERO returns at most 1,000 records per search whatever --max-records says; a larger search
is split by first-published year and counts as complete only if every year is retrieved in full
and the per-year totals add up to the unsplit total (see `partitioned_by_year` in scan.json).

Exit codes: 0 done; 1 nothing to scan (no candidates, a repeated id, or --only names an unknown id);
2 a registry positive control failed (every decision is UNKNOWN); 3 with --strict if any UNKNOWN.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import difflib
import json
import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import requests
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inplasy_client import POSITIVE_CONTROL_ACCESSION as INPLASY_CONTROL  # noqa: E402
from inplasy_client import InplasyClient, InplasyError  # noqa: E402
from osf_client import POSITIVE_CONTROL_ID as OSF_CONTROL  # noqa: E402
from osf_client import OsfClient, OsfError  # noqa: E402
from prospero_client import (  # noqa: E402
    FIRST_REGISTRATION_YEAR,
    MAX_RECORDS_PER_SEARCH,
    POSITIVE_CONTROL_ACCESSION,
    ProsperoClient,
    ProsperoError,
    build_filters,
    build_pico_query,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
# NCBI asks for POST above about 200 UIDs; ids are sent in batches of this size and every one must come back.
ESUMMARY_BATCH = 200
REVIEW_FILTER = (
    '("network meta-analysis"[tiab] OR "meta-analysis"[tiab] OR "systematic review"[tiab] '
    "OR meta-analysis[pt] OR systematic review[pt])"
)
MANUAL_GATES = ("connected_rct_network", "transitivity", "substantive_novelty")


class SearchFailed(RuntimeError):
    def __init__(self, source: str, message: str):
        super().__init__(f"{source}: {message}")
        self.source = source


# --------------------------------------------------------------------------- matching


def _norm(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip() + " "


def contains_any(title: str, terms: list[str]) -> list[str]:
    hay = _norm(title)
    return [t for t in terms if _norm(t).strip() and _norm(t) in hay]


NON_COMPETING_DESIGNS = ["case report", "case reports", "case series", "cost effectiveness", "cost-effectiveness",
                         "economic evaluation", "budget impact"]
SYNTHESIS_SIGNAL = re.compile(r"meta[- ]?analy|network|pooled", re.I)
COMPARATIVE_SIGNAL = re.compile(
    r"network|comparative|indirect|mixed[- ]treatment|multiple[- ]treatment|rank|\bversus\b|\bvs\b|compar", re.I)


def classify_overlap(title: str, pico: dict) -> tuple[str, list[str]]:
    """HIGH = condition AND intervention AND (setting, when given); PARTIAL = condition only.

    `exclude_terms` (a different population / line) and non-competing designs (case reports,
    economic evaluations without a meta-analysis) cap the level at PARTIAL.
    """
    cond = contains_any(title, pico.get("condition", []))
    if not cond:
        return "low", []
    intv = contains_any(title, pico.get("intervention", []))
    setting = contains_any(title, pico.get("setting", [])) if pico.get("setting") else ["(any)"]
    excluded = contains_any(title, pico.get("exclude_terms", []))
    non_competing = contains_any(title, NON_COMPETING_DESIGNS) and not SYNTHESIS_SIGNAL.search(title)
    matched = cond + intv + [s for s in setting if s != "(any)"]
    if intv and setting and not excluded and not non_competing:
        return "high", matched
    return "partial", matched + [f"excluded:{t}" for t in excluded]


TITLE_MISSING = "title-missing"


def classify_registry_hit(title: str, pico: dict) -> tuple[str, list[str]]:
    """classify_overlap for a registry record; a record without a title cannot be cleared.

    A blank title matches no term, which would read as "low overlap". It is unverified instead:
    it is kept at HIGH so that it needs adjudication (open the record, then record a verdict).
    """
    if not (title or "").strip():
        return "high", [TITLE_MISSING]
    return classify_overlap(title, pico)


def design_matches(title: str, analysis: str) -> bool:
    """For an NMA candidate only a comparative synthesis is a direct competitor."""
    return analysis != "nma" or bool(COMPARATIVE_SIGNAL.search(title))


def is_nma_title(title: str) -> bool:
    t = title.lower()
    return "network meta" in t or "network-meta" in t or "indirect comparison" in t


def years_before(day: dt.date, years: int) -> dt.date:
    """The same day `years` earlier; 28 February for a 29 February with no counterpart."""
    try:
        return day.replace(year=day.year - years)
    except ValueError:
        return day.replace(year=day.year - years, day=28)


def parse_date(value: Any) -> dt.date | None:
    if value in (None, ""):
        return None
    if isinstance(value, dt.date):
        return value
    text = str(value).strip()
    for fmt, size in (("%Y/%m/%d", 10), ("%Y-%m-%d", 10), ("%Y-%m", 7), ("%Y", 4)):
        try:
            return dt.datetime.strptime(text[:size], fmt).date()
        except ValueError:
            continue
    return None


# --------------------------------------------------------------------------- PubMed


class PubMed:
    """Minimal fail-closed E-utilities client (esearch + esummary)."""

    def __init__(self, session: requests.Session | None = None, sleep: Callable[[float], None] = time.sleep):
        self.session = session or requests.Session()
        self.api_key = os.environ.get("NCBI_API_KEY", "")
        self.interval = 0.12 if self.api_key else 0.36
        self.sleep = sleep
        self._last = 0.0

    def _get(self, endpoint: str, params: dict) -> dict:
        params = {**params, "retmode": "json", "tool": "meta-pipe"}
        if self.api_key:
            params["api_key"] = self.api_key
        error = "no attempt"
        for attempt, delay in enumerate((0.5, 1.5, 3.0, None)):
            wait = self.interval - (time.monotonic() - self._last)
            if wait > 0:
                self.sleep(wait)
            self._last = time.monotonic()
            try:
                # POST: a long id list or query in a GET URL is refused with HTTP 414.
                res = self.session.post(EUTILS + endpoint, data=params, timeout=30)
                if res.status_code == 429 or res.status_code >= 500:
                    error = f"HTTP {res.status_code}"
                elif not res.ok:
                    raise SearchFailed("pubmed", f"HTTP {res.status_code}")
                else:
                    data = res.json()
                    if not isinstance(data, dict):
                        raise SearchFailed("pubmed", "response is not an object")
                    return data
            except requests.RequestException as exc:
                error = f"{exc.__class__.__name__}: {exc}"
            except ValueError:
                raise SearchFailed("pubmed", "non-JSON response") from None
            if delay is None:
                break
            self.sleep(delay)
        raise SearchFailed("pubmed", error)

    def recent_reviews(self, query: str, since: dt.date, retmax: int = 500) -> tuple[int, list[dict]]:
        data = self._get(
            "esearch.fcgi",
            {"db": "pubmed", "term": query, "retmax": retmax, "datetype": "pdat",
             "mindate": since.strftime("%Y/%m/%d"), "maxdate": "3000"},
        )
        result = data.get("esearchresult")
        if not isinstance(result, dict) or "count" not in result or "idlist" not in result:
            raise SearchFailed("pubmed", "esearch response missing count/idlist")
        if result.get("ERROR") or data.get("error"):
            raise SearchFailed("pubmed", f"esearch error: {result.get('ERROR') or data.get('error')}")
        ids = result["idlist"]
        count = int(result["count"])
        if not ids:
            return count, []
        block: dict = {}
        for start in range(0, len(ids), ESUMMARY_BATCH):
            summary = self._get("esummary.fcgi", {"db": "pubmed", "id": ",".join(ids[start:start + ESUMMARY_BATCH])})
            part = summary.get("result")
            if not isinstance(part, dict) or "uids" not in part:
                raise SearchFailed("pubmed", "esummary response missing result.uids")
            block.update(part)
        records = []
        # Every searched PMID must come back as a usable record: a per-record error, a missing
        # payload or a blank title cannot be classified, so it is a failed search, not "no overlap".
        for uid in ids:
            item = block.get(uid)
            if not isinstance(item, dict):
                raise SearchFailed("pubmed", f"esummary returned no record for PMID {uid}")
            if item.get("error"):
                raise SearchFailed("pubmed", f"esummary error for PMID {uid}: {item['error']}")
            # A book or report (e.g. an AHRQ review) has an empty `title`; its title is `booktitle`.
            title = str(item.get("title") or "").strip() or str(item.get("booktitle") or "").strip()
            if not title:
                raise SearchFailed("pubmed", f"esummary record for PMID {uid} has no title")
            records.append({
                "pmid": uid,
                "title": title,
                "journal": item.get("source", ""),
                "pubdate": item.get("sortpubdate") or item.get("pubdate", ""),
                "url": f"https://pubmed.ncbi.nlm.nih.gov/{uid}/",
            })
        return count, records


def pubmed_query(pico: dict) -> str:
    def group(terms: list[str]) -> str:
        return "(" + " OR ".join(f'"{t}"[tiab]' for t in terms) + ")"

    parts = [group(pico["condition"])]
    for key in ("intervention", "setting"):
        if pico.get(key):
            parts.append(group(pico[key]))
    return " AND ".join(parts + [REVIEW_FILTER])


# --------------------------------------------------------------------------- scan


@dataclass
class CandidateResult:
    id: str
    title: str
    decision: str = "UNKNOWN"
    reasons: list[str] = field(default_factory=list)
    checks: dict = field(default_factory=dict)
    prospero_hits: list[dict] = field(default_factory=list)
    inplasy_hits: list[dict] = field(default_factory=list)
    osf_hits: list[dict] = field(default_factory=list)
    pubmed_hits: list[dict] = field(default_factory=list)
    similar_reviews: list[dict] = field(default_factory=list)
    active_competitors: list[dict] = field(default_factory=list)
    equivalent_reviews: list[dict] = field(default_factory=list)
    needs_adjudication: list[dict] = field(default_factory=list)
    latest_review: dict | None = None


def _adjudicated(adj: dict, key: str) -> str | None:
    entry = adj.get(key)
    if isinstance(entry, dict):
        return entry.get("verdict")
    return entry if isinstance(entry, str) else None


REGISTRY_ORDER = {"PROSPERO": 0, "INPLASY": 1, "OSF": 2}
DUPLICATE_TITLE_SIMILARITY = 0.88
_TITLE_FILLER = re.compile(r"\b(a|an|the|of|for|in|and|or|with|to|on|protocol|study protocol|a protocol)\b")


def _title_key(title: str) -> str:
    text = re.sub(r"[^a-z0-9]+", " ", (title or "").lower())
    return re.sub(r"\s+", " ", _TITLE_FILLER.sub(" ", text)).strip()


def same_review(a: dict, b: dict) -> bool:
    """Near-identical titles in different registries, registered within 2 years of each other."""
    if a.get("registry") == b.get("registry"):
        return False
    # A record that cites the other's registration number ("... (PROSPERO CRD42026...)") is the same review.
    for x, y in ((a, b), (b, a)):
        ident = (y.get("accession_number") or "").removeprefix("OSF:")
        if len(ident) >= 5 and re.search(rf"\b{re.escape(ident)}\b", x.get("title") or "", re.I):
            return True
    ya, yb = a.get("year_first_published"), b.get("year_first_published")
    if ya and yb and abs(ya - yb) > 2:
        return False
    ka, kb = _title_key(a["title"]), _title_key(b["title"])
    if not ka or not kb:
        return False
    if ka == kb:
        return True
    ta, tb = set(ka.split()), set(kb.split())
    jaccard = len(ta & tb) / len(ta | tb)
    return jaccard >= 0.8 and difflib.SequenceMatcher(None, ka, kb).ratio() >= DUPLICATE_TITLE_SIMILARITY


def group_registrations(hits: list[dict]) -> int:
    """Group cross-registry copies of one review (in place). Returns the number of groups merged.

    Sets on every member: `group` (the lead record's ID) and `also_registered_as` (the other IDs).
    Spreads an adjudication to members that have none (`overlap` wins over `different`), and gives an
    OSF member the status of a PROSPERO/INPLASY sibling (`status_from`), since OSF records have none.
    """
    pool = [h for h in hits if h["overlap"] in ("high", "partial")]
    parent = {h["accession_number"]: h["accession_number"] for h in pool}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, a in enumerate(pool):
        for b in pool[i + 1:]:
            if same_review(a, b):
                parent[find(a["accession_number"])] = find(b["accession_number"])
    groups: dict[str, list[dict]] = {}
    for h in pool:
        groups.setdefault(find(h["accession_number"]), []).append(h)
    merged = 0
    for members in groups.values():
        members.sort(key=lambda h: (REGISTRY_ORDER.get(h.get("registry", "PROSPERO"), 9), -(h["year_first_published"] or 0)))
        lead = members[0]["accession_number"]
        ids = [m["accession_number"] for m in members]
        verdicts = {m["adjudication"] for m in members if m["adjudication"]}
        verdict = "overlap" if "overlap" in verdicts else ("different" if verdicts else None)
        with_status = next((m for m in members if m.get("registry") != "OSF"), None)
        for m in members:
            m["group"] = lead
            m["also_registered_as"] = [i for i in ids if i != m["accession_number"]]
            if verdict and not m["adjudication"]:
                m["adjudication"], m["adjudication_via"] = verdict, "group"
            if m.get("registry") == "OSF" and with_status is not None:
                m["review_status"], m["status_from"] = with_status["review_status"], with_status["accession_number"]
        merged += len(members) > 1
    return merged


def _one_per_group(items: list[dict], exclude_groups: set | None = None) -> list[dict]:
    seen, out = set(exclude_groups or ()), []
    for h in sorted(items, key=lambda h: REGISTRY_ORDER.get(h.get("registry", "PROSPERO"), 9)):
        key = h.get("group") or h.get("accession_number") or f"PMID:{h.get('pmid')}"
        if key in seen:
            continue
        seen.add(key)
        out.append(h)
    return out


def registry_competitors(hits: list[dict], analysis: str, registry_since_year: int,
                         res: "CandidateResult") -> None:
    """Sort HIGH-overlap registry records into active competitors / needs adjudication.

    Cross-registry copies of one review are grouped first and reported once.
    """
    res.checks["duplicate_groups"] = group_registrations(hits)
    active, pending = [], []
    for hit in hits:
        if hit["overlap"] != "high" or hit["adjudication"] == "different":
            continue
        status = (hit["review_status"] or "").strip().lower()
        # OSF records carry no progress status: a live (not withdrawn) registration counts as ongoing.
        ongoing = status == "ongoing" or (hit.get("registry") == "OSF" and status == "registered")
        recent = (hit["year_first_published"] or 0) >= registry_since_year
        # Missing title, status or year: the record cannot be shown to be finished, old or a
        # different design, so it is never dropped silently; it waits for adjudication.
        unverified = not (hit["title"] or "").strip() or not status or not hit["year_first_published"]
        if hit["adjudication"] == "overlap" and (ongoing or not status):
            active.append(hit)
        elif ongoing and recent and (hit["title"] or "").strip() and design_matches(hit["title"], analysis):
            active.append(hit)
        elif hit["adjudication"] is None and (ongoing or recent or unverified):
            pending.append(hit)
    res.active_competitors += _one_per_group(active)
    blocked = {h.get("group") for h in res.active_competitors}
    res.needs_adjudication += _one_per_group(pending, blocked)


def scan_inplasy(pico: dict, adj: dict, inplasy: InplasyClient, registry_since_year: int, max_records: int,
                 res: "CandidateResult", failures: list[str]) -> None:
    """INPLASY has no OR: one AND-search per condition x intervention synonym pair, unioned.

    Mirrors the PROSPERO queries (condition x intervention over all years; condition within the
    registry window) but leaves `setting` out of the search: it would multiply the number of
    calls, and classify_overlap() already requires a setting term in the title for HIGH. The
    result is a superset of the setting-restricted search, so nothing is lost.
    """
    conds, intvs = pico["condition"], pico.get("intervention") or []
    since = dt.date(registry_since_year, 1, 1)
    plan = []
    if intvs:
        plan.append(("condition AND intervention, all years", [[c, i] for c in conds for i in intvs], None))
    plan.append(("condition, registry window", [[c] for c in conds], since))
    seen: dict[str, dict] = {}
    res.checks["inplasy"] = []
    for label, combos, window in plan:
        for combo in combos:
            terms = [t for t in combo if t]
            try:
                total, hits = inplasy.search_all(terms, since=window, max_records=max_records)
            except InplasyError as error:
                failures.append(f"INPLASY search failed ({label}: {' AND '.join(terms)}): {error}")
                res.checks["inplasy"].append({"label": label, "terms": terms, "ok": False, "error": error.to_dict()})
                continue
            truncated = total > len(hits)
            res.checks["inplasy"].append({"label": label, "terms": terms, "since": window.isoformat() if window else None,
                                          "ok": not truncated, "total_hits": total, "retrieved": len(hits),
                                          "truncated": truncated})
            if truncated:
                failures.append(f"INPLASY search truncated ({' AND '.join(terms)}): {len(hits)} of {total} retrieved; "
                                "use more specific condition / intervention synonyms or raise --max-records")
            for hit in hits:
                if hit.accession_number in seen:
                    continue
                level, matched = classify_registry_hit(hit.title, pico)
                seen[hit.accession_number] = {**hit.to_dict(), "overlap": level, "matched_terms": matched,
                                              "adjudication": _adjudicated(adj, hit.accession_number)}
    order = {"high": 0, "partial": 1, "low": 2}
    res.inplasy_hits = sorted(seen.values(), key=lambda h: (order[h["overlap"]], -(h["year_first_published"] or 0)))


def scan_osf(pico: dict, adj: dict, osf: OsfClient, registry_since_year: int, max_records: int,
             res: "CandidateResult", failures: list[str]) -> None:
    """OSF title filter is one substring: one search per condition synonym, in the registry window.

    OSF has no review status, so only recent registrations can block or need adjudication;
    older ones are not fetched. Intervention and setting are applied to titles locally.

    A condition synonym too broad to retrieve in full (an acronym such as "CIT" matches
    "citizen") is narrowed instead of failing: a HIGH match must also name an intervention in
    its title, so searching titles for each intervention synonym finds every HIGH record that
    contains it. Only PARTIAL (condition-only) records for that synonym are then incomplete,
    which the check records. If an intervention search is itself truncated, the scan fails.
    """
    since = dt.date(registry_since_year, 1, 1)
    seen: dict[str, dict] = {}
    res.checks["osf"] = []
    by_intervention: dict[str, tuple[int, list] | OsfError] = {}

    def search(title: str):
        try:
            return osf.search_all(title, since=since, max_records=max_records)
        except OsfError as error:
            return error

    def record(hits):
        for hit in hits:
            if hit.accession_number in seen or (hit.date and hit.date < since.isoformat()):
                continue
            level, matched = classify_registry_hit(hit.title, pico)
            if level == "high" and not hit.is_review and TITLE_MISSING not in matched:
                level, matched = "partial", matched + ["not-a-review-registration"]
            seen[hit.accession_number] = {**hit.to_dict(), "overlap": level, "matched_terms": matched,
                                          "adjudication": _adjudicated(adj, hit.accession_number)}

    for cond in pico["condition"]:
        out = search(cond)
        if isinstance(out, OsfError):
            failures.append(f"OSF search failed (title: {cond}): {out}")
            res.checks["osf"].append({"title": cond, "ok": False, "error": out.to_dict()})
            continue
        total, hits = out
        check = {"title": cond, "since": since.isoformat(), "total_hits": total, "retrieved": len(hits),
                 "truncated": total > len(hits), "ok": total <= len(hits)}
        res.checks["osf"].append(check)
        if not check["truncated"]:
            record(hits)
            continue
        if not pico.get("intervention"):
            failures.append(f"OSF search truncated (title: {cond}): {len(hits)} of {total} retrieved; "
                            "use more specific condition synonyms or raise --max-records")
            continue
        # Too broad: narrow to titles naming an intervention (complete for HIGH matches).
        narrowed_ok = True
        for intv in pico["intervention"]:
            if intv not in by_intervention:
                by_intervention[intv] = search(intv)
            sub = by_intervention[intv]
            if isinstance(sub, OsfError):
                failures.append(f"OSF search failed (title: {intv}): {sub}")
                narrowed_ok = False
            elif sub[0] > len(sub[1]):
                failures.append(f"OSF search truncated (title: {cond}; narrowed by intervention {intv}: "
                                f"{len(sub[1])} of {sub[0]})")
                narrowed_ok = False
            else:
                record(sub[1])
        check.update(ok=narrowed_ok, narrowed_by_intervention=True,
                     note="too broad; searched titles per intervention synonym: complete for HIGH, "
                          "PARTIAL (condition-only) matches for this synonym not retrieved")
    order = {"high": 0, "partial": 1, "low": 2}
    res.osf_hits = sorted(seen.values(), key=lambda h: (order[h["overlap"]], h["date"]))


def prospero_search(prospero: ProsperoClient, query: str, years: list[int], filtered: bool,
                    max_records: int) -> tuple[dict, list, str]:
    """One PROSPERO query, retrieved in full or reported as truncated. Returns (check, hits, problem).

    The client returns at most MAX_RECORDS_PER_SEARCH hits per search, whatever --max-records
    says. A search with more hits is split into one search per first-published year. The split is
    accepted only if it can be audited: no year is itself truncated and the per-year totals add up
    to the total of the unsplit search (a record without a year would be in no part).
    """
    filters = build_filters(year_first_published=years) if filtered else []
    total, hits = prospero.search_all(query, max_records=max_records, filters=filters)
    check = {"query": query, "filters": filters, "total_hits": total, "retrieved": len(hits)}
    problem = ""
    if total > len(hits):
        cap = min(max_records, MAX_RECORDS_PER_SEARCH)
        merged = {h.accession_number or h.record_id: h for h in hits}
        parts, over = [], []
        for year in years:
            part_total, part_hits = prospero.search_all(query, max_records=max_records,
                                                        filters=build_filters(year_first_published=[year]))
            parts.append({"year": year, "total_hits": part_total, "retrieved": len(part_hits)})
            if part_total > len(part_hits):
                over.append(f"{year}: {len(part_hits)} of {part_total}")
            for h in part_hits:
                merged.setdefault(h.accession_number or h.record_id, h)
        hits = list(merged.values())
        check.update(retrieved=len(hits), partitioned_by_year=parts, per_search_cap=cap)
        part_sum = sum(p["total_hits"] for p in parts)
        if over:
            limit = (f"--max-records {max_records}; raise --max-records (the client returns at most "
                     f"{MAX_RECORDS_PER_SEARCH} per search)" if max_records < MAX_RECORDS_PER_SEARCH else
                     f"the PROSPERO client returns at most {MAX_RECORDS_PER_SEARCH} records per search, so a "
                     "higher --max-records cannot help; use more specific pico.condition synonyms or add pico.setting")
            problem = (f"{len(hits)} of {total} retrieved; still truncated after splitting by registration year "
                       f"({'; '.join(over)}); limit: {limit}")
        elif part_sum != total:
            problem = (f"{len(hits)} of {total} retrieved; the per-year searches do not add up to the total "
                       f"({part_sum} of {total}), so completeness is unverified")
    check.update(ok=not problem, truncated=bool(problem))
    return check, hits, problem


def scan_candidate(
    cand: dict,
    *,
    prospero: ProsperoClient,
    inplasy: InplasyClient,
    osf: OsfClient,
    pubmed: PubMed,
    today: dt.date,
    registry_since_year: int,
    review_since: dt.date,
    registry_ok: bool,
    inplasy_ok: bool,
    osf_ok: bool,
    run_similar: bool,
    max_records: int,
) -> CandidateResult:
    pico = cand["pico"]
    adj = {str(k): v for k, v in (cand.get("adjudications") or {}).items()}
    res = CandidateResult(id=cand["id"], title=cand.get("title", ""))
    failures: list[str] = []
    if not registry_ok:
        failures.append(f"registry positive control ({POSITIVE_CONTROL_ACCESSION}) failed")
    if not inplasy_ok:
        failures.append(f"INPLASY positive control ({INPLASY_CONTROL}) failed")
    if not osf_ok:
        failures.append(f"OSF positive control (OSF:{OSF_CONTROL}) failed")

    # --- PROSPERO --------------------------------------------------------------
    setting = pico.get("setting", [])
    queries = [
        ("condition AND intervention" + (" AND setting" if setting else "") + ", all years",
         build_pico_query(condition=pico["condition"], intervention=pico.get("intervention", []), additional=setting),
         list(range(FIRST_REGISTRATION_YEAR, today.year + 1)), False),
        ("condition" + (" AND setting" if setting else "") + ", registry window",
         build_pico_query(condition=pico["condition"], additional=setting),
         list(range(registry_since_year, today.year + 1)), True),
    ]
    seen: dict[str, dict] = {}
    res.checks["prospero"] = []
    for label, query, years, filtered in queries:
        if not query:
            continue
        try:
            check, hits, problem = prospero_search(prospero, query, years, filtered, max_records)
        except ProsperoError as error:
            failures.append(f"PROSPERO search failed ({label}): {error}")
            res.checks["prospero"].append({"label": label, "query": query, "ok": False, "error": error.to_dict()})
            continue
        res.checks["prospero"].append({"label": label, **check})
        if problem:
            # An incomplete result set is a failed search, not a clean one.
            failures.append(f"PROSPERO search truncated ({label}): {problem}")
        for hit in hits:
            if hit.accession_number in seen:
                continue
            level, matched = classify_registry_hit(hit.title, pico)
            seen[hit.accession_number] = {**hit.to_dict(), "registry": "PROSPERO", "overlap": level,
                                          "matched_terms": matched,
                                          "adjudication": _adjudicated(adj, hit.accession_number)}
    order = {"high": 0, "partial": 1, "low": 2}
    res.prospero_hits = sorted(seen.values(), key=lambda h: (order[h["overlap"]], -(h["year_first_published"] or 0)))

    # --- INPLASY ---------------------------------------------------------------------
    scan_inplasy(pico, adj, inplasy, registry_since_year, max_records, res, failures)
    # --- OSF Registries ----------------------------------------------------------------
    scan_osf(pico, adj, osf, registry_since_year, max_records, res, failures)

    analysis = cand.get("analysis", "nma")
    registry_competitors(res.prospero_hits + res.inplasy_hits + res.osf_hits, analysis, registry_since_year, res)

    # --- PROSPERO similar-records (optional) -------------------------------------
    if run_similar:
        try:
            similar = prospero.check_similar(
                title=cand.get("title", ""), review_question=cand.get("review_question", ""),
                condition="; ".join(pico["condition"]), intervention="; ".join(pico.get("intervention", [])),
                comparator="; ".join(pico.get("comparator", [])), outcomes="; ".join(pico.get("outcomes", [])),
            )
            res.similar_reviews = [s.__dict__ for s in similar]
            res.checks["similar"] = {"ok": True, "n": len(similar)}
        except ProsperoError as error:
            failures.append(f"PROSPERO similar-records failed: {error}")
            res.checks["similar"] = {"ok": False, "error": error.to_dict()}

    # --- PubMed recent reviews -----------------------------------------------------
    q = pubmed_query(pico)
    try:
        count, records = pubmed.recent_reviews(q, review_since, retmax=max_records)
        truncated = count > len(records)
        res.checks["pubmed"] = {"query": q, "since": review_since.isoformat(), "ok": not truncated,
                                "total_hits": count, "retrieved": len(records), "truncated": truncated}
        if truncated:
            failures.append(f"PubMed search truncated: {len(records)} of {count} retrieved; narrow pico or raise --max-records")
    except SearchFailed as error:
        failures.append(f"PubMed search failed: {error}")
        res.checks["pubmed"] = {"query": q, "ok": False, "error": str(error)}
        records = []

    key_dates = [d for d in (parse_date(t.get("date") or t.get("year")) for t in cand.get("key_trials") or []) if d]
    newest_trial = max(key_dates) if key_dates else None
    want_nma = analysis == "nma"
    for rec in records:
        level, matched = classify_overlap(rec["title"], pico)
        rec.update(overlap=level, matched_terms=matched, is_nma=is_nma_title(rec["title"]),
                   adjudication=_adjudicated(adj, f"PMID:{rec['pmid']}"))
        res.pubmed_hits.append(rec)
        if level != "high" or rec["adjudication"] == "different":
            continue
        if want_nma and not rec["is_nma"] and rec["adjudication"] != "overlap":
            if rec["adjudication"] is None:
                res.needs_adjudication.append(rec)
            continue
        published = parse_date(rec["pubdate"])
        if rec["adjudication"] == "overlap" or newest_trial is None or (published and published >= newest_trial):
            res.equivalent_reviews.append(rec)
        elif published is None:
            # No usable date: it cannot be shown to precede the newest key trial, so it is not a baseline.
            rec["matched_terms"] = matched + ["pubdate-missing"]
            res.needs_adjudication.append(rec)
        elif res.latest_review is None or (published and published > (parse_date(res.latest_review["pubdate"]) or dt.date.min)):
            res.latest_review = rec
    res.pubmed_hits.sort(key=lambda r: (order[r["overlap"]], r["pubdate"]), reverse=False)

    # --- decision ----------------------------------------------------------------
    gates = cand.get("assessments") or {}
    res.checks["manual_gates"] = {g: gates.get(g) for g in MANUAL_GATES}
    res.decision, res.reasons = decide(failures, res.active_competitors, res.equivalent_reviews, gates,
                                       res.needs_adjudication)
    return res


def decide(failures: list[str], active: list[dict], equivalent: list[dict], gates: dict,
           unadjudicated: list[dict] | None = None) -> tuple[str, list[str]]:
    if failures:
        return "UNKNOWN", failures
    if active:
        return "HOLD_OR_REJECT", [f"active overlapping protocol {h['accession_number']}"
                                  f"{' (also ' + ', '.join(h['also_registered_as']) + ')' if h.get('also_registered_as') else ''}"
                                  f" ({h['year_first_published']}): {h['title']}" for h in active]
    if equivalent:
        return "REJECT", [f"equivalent recent review PMID {r['pmid']} ({r['pubdate'][:10]}): {r['title']}" for r in equivalent]
    labels = {"connected_rct_network": "no connected RCT network",
              "transitivity": "transitivity not clinically defensible",
              "substantive_novelty": "no substantive novelty"}
    for gate in MANUAL_GATES:
        if gates.get(gate) is False:
            return "REJECT", [labels[gate]]
    reasons = []
    if unadjudicated:
        ids = [(h.get("accession_number") or f"PMID:{h.get('pmid')}")
               + (f" (= {' = '.join(h['also_registered_as'])})" if h.get("also_registered_as") else "")
               for h in unadjudicated]
        reasons.append(f"{len(ids)} related record(s) need adjudication: " + ", ".join(ids[:10]))
    pending = [g for g in MANUAL_GATES if gates.get(g) is not True]
    if pending:
        reasons.append("manual gates not yet assessed: " + ", ".join(pending))
    if reasons:
        return "PENDING_REVIEW", reasons
    return "GO", ["competitor scan clean and all manual gates passed"]


# --------------------------------------------------------------------------- outputs


CSV_COLUMNS = [
    "id", "decision", "manuscript_title", "pico", "unique_rcts", "key_trials", "network_nodes",
    "network_connected", "latest_nma", "previous_search_cutoff", "prospero_hits_high", "inplasy_hits_high", "osf_hits_high", "registrations_high_unique", "active_competitors",
    "equivalent_reviews", "needs_adjudication", "transitivity", "substantive_novelty", "journal_fit", "execution_burden",
    "reasons", "scanned_at",
]


def to_row(cand: dict, res: CandidateResult, scanned_at: str) -> dict:
    p, a = cand["pico"], cand.get("assessments") or {}
    prev = cand.get("previous_nma") or {}
    latest = res.latest_review
    return {
        "id": res.id,
        "decision": res.decision,
        "manuscript_title": res.title,
        "pico": " | ".join(f"{k[0].upper()}: {'; '.join(p.get(k, []))}" for k in ("population", "intervention", "comparator", "outcomes") if p.get(k))
                or "; ".join(p["condition"]),
        "unique_rcts": a.get("unique_rcts", ""),
        "key_trials": "; ".join(
            "/".join(x for x in (t.get("name"), f"PMID {t['pmid']}" if t.get("pmid") else "", t.get("nct", "")) if x)
            for t in cand.get("key_trials") or []),
        "network_nodes": "; ".join(a.get("network_nodes") or []),
        "network_connected": a.get("connected_rct_network"),
        "latest_nma": f"PMID {latest['pmid']} ({latest['pubdate'][:10]})" if latest else (f"PMID {prev['pmid']}" if prev.get("pmid") else ""),
        "previous_search_cutoff": prev.get("search_cutoff", ""),
        "prospero_hits_high": sum(h["overlap"] == "high" for h in res.prospero_hits),
        "inplasy_hits_high": sum(h["overlap"] == "high" for h in res.inplasy_hits),
        "osf_hits_high": sum(h["overlap"] == "high" for h in res.osf_hits),
        "registrations_high_unique": len({h.get("group") or h["accession_number"]
                                          for h in res.prospero_hits + res.inplasy_hits + res.osf_hits
                                          if h["overlap"] == "high"}),
        "active_competitors": "; ".join(h["accession_number"] for h in res.active_competitors),
        "equivalent_reviews": "; ".join(f"PMID {r['pmid']}" for r in res.equivalent_reviews),
        "needs_adjudication": "; ".join(h.get("accession_number") or f"PMID {h.get('pmid')}" for h in res.needs_adjudication),
        "transitivity": a.get("transitivity"),
        "substantive_novelty": a.get("substantive_novelty"),
        "journal_fit": a.get("journal_fit", ""),
        "execution_burden": a.get("execution_burden", ""),
        "reasons": " || ".join(res.reasons),
        "scanned_at": scanned_at,
    }


def _also(h: dict) -> str:
    return f" · **same review as {', '.join(h['also_registered_as'])}**" if h.get("also_registered_as") else ""


def render_report(results: list[CandidateResult], meta: dict) -> str:
    out = [f"# Topic competitor scan — {meta['scanned_at'][:10]}", "",
           f"Registry positive control `{meta['positive_control']['accession']}`: "
           f"{'OK' if meta['positive_control']['ok'] else 'FAILED — every decision is UNKNOWN'} · "
           f"INPLASY `{meta['inplasy_control']['accession']}`: "
           f"{'OK' if meta['inplasy_control']['ok'] else 'FAILED — every decision is UNKNOWN'} · "
           f"OSF `{meta['osf_control']['accession']}`: "
           f"{'OK' if meta['osf_control']['ok'] else 'FAILED — every decision is UNKNOWN'}  ",
           f"Registry window (PROSPERO, INPLASY, OSF): {meta['registry_since_year']}–present · PubMed reviews since {meta['review_since']}", "",
           "Records registered in more than one registry are grouped as one review (`same review as`).", "",
           "| Candidate | Decision | Active overlaps | Equivalent reviews | To adjudicate | Reason |", "|---|---|---|---|---|---|"]
    for r in results:
        out.append(f"| {r.id} | **{r.decision}** | {len(r.active_competitors)} | {len(r.equivalent_reviews)} | {len(r.needs_adjudication)} | {r.reasons[0][:160] if r.reasons else ''} |")
    for r in results:
        out += ["", f"## {r.id} — {r.decision}", "", r.title, ""]
        out += [f"- {reason}" for reason in r.reasons]
        flagged = [h for h in r.prospero_hits if h["overlap"] == "high"]
        out += ["", f"**PROSPERO, title overlap HIGH ({len(flagged)})** — confirm or dismiss under `adjudications`:"]
        out += [f"- [{h['accession_number']}]({h['url']}) {h['year_first_published']} · {h['review_status']}"
                f"{' · adjudicated ' + h['adjudication'] if h['adjudication'] else ''}{_also(h)} — {h['title']}" for h in flagged[:25]] or ["- none"]
        flagged = [h for h in r.inplasy_hits if h["overlap"] == "high"]
        out += ["", f"**INPLASY, title overlap HIGH ({len(flagged)})** — confirm or dismiss under `adjudications`:"]
        out += [f"- [{h['accession_number']}]({h['url']}) {h['year_first_published']} · {h['review_status']}"
                f"{' · adjudicated ' + h['adjudication'] if h['adjudication'] else ''}{_also(h)} — {h['title']}" for h in flagged[:25]] or ["- none"]
        flagged = [h for h in r.osf_hits if h["overlap"] == "high"]
        out += ["", f"**OSF Registries since {meta['registry_since_year']}, title overlap HIGH ({len(flagged)})** — "
                "confirm or dismiss under `adjudications`:"]
        out += [f"- [{h['accession_number']}]({h['url']}) {h['date']} · {h['review_status']} · {h['template']}"
                f"{' · adjudicated ' + h['adjudication'] if h['adjudication'] else ''}{_also(h)} — {h['title']}" for h in flagged[:25]] or ["- none"]
        reviews = [x for x in r.pubmed_hits if x["overlap"] == "high"]
        out += ["", f"**PubMed SR/MA since {meta['review_since']}, overlap HIGH ({len(reviews)})**:"]
        out += [f"- [PMID {x['pmid']}]({x['url']}) {x['pubdate'][:10]} · {'NMA' if x['is_nma'] else 'SR/MA'}"
                f"{' · adjudicated ' + x['adjudication'] if x['adjudication'] else ''} — {x['title']}" for x in reviews[:25]] or ["- none"]
        for name, check in r.checks.items():
            if name == "prospero":
                for c in check:
                    out.append(f"\n<sub>PROSPERO `{c['query']}` → {'%s hits' % c['total_hits'] if c['ok'] else 'FAILED'}</sub>")
            elif name == "inplasy":
                for c in check:
                    out.append(f"\n<sub>INPLASY `{' AND '.join(c['terms'])}`{' since ' + c['since'] if c.get('since') else ''} → "
                               f"{'%s hits' % c['total_hits'] if c['ok'] else 'FAILED'}</sub>")
            elif name == "osf":
                for c in check:
                    result = ("narrowed by intervention (HIGH-complete)" if c.get("narrowed_by_intervention") and c["ok"]
                              else "%s hits" % c["total_hits"] if c["ok"] else "FAILED")
                    out.append(f"\n<sub>OSF title contains `{c['title']}` → {result}</sub>")
            elif name == "pubmed":
                out.append(f"\n<sub>PubMed `{check['query']}` → {'%s hits' % check['total_hits'] if check['ok'] else 'FAILED'}</sub>")
    out += ["", "_Title-level screening only: open each flagged record before acting on it._", ""]
    return "\n".join(out)


# --------------------------------------------------------------------------- main


def load_candidates(path: Path) -> tuple[dict, list[dict]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    cands = data.get("candidates") or []
    if not isinstance(cands, list) or not cands:
        raise SystemExit(f"{path}: no candidates to scan (an empty scan is not a clean scan)")
    for c in cands:
        if not isinstance(c, dict) or not c.get("id") or not (c.get("pico") or {}).get("condition"):
            raise SystemExit(f"candidate {c.get('id') if isinstance(c, dict) else c!r}: needs id and pico.condition")
    ids = [str(c["id"]) for c in cands]
    repeated = sorted({i for i in ids if ids.count(i) > 1})
    if repeated:
        raise SystemExit(f"{path}: candidate id used more than once: {', '.join(repeated)}")
    return data.get("scan") or {}, cands


def select_candidates(cands: list[dict], only: list[str]) -> list[dict]:
    """--only must name existing candidates: a misspelled id is an error, not an empty (passing) scan."""
    if not only:
        return cands
    known = [str(c["id"]) for c in cands]
    unknown = [i for i in dict.fromkeys(only) if i not in known]
    if unknown:
        raise SystemExit(f"--only: no such candidate id: {', '.join(unknown)} (available: {', '.join(known)})")
    return [c for c in cands if str(c["id"]) in only]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--candidates", required=True, type=Path)
    ap.add_argument("--project", help="write to projects/<name>/01_protocol/competitor-scan/")
    ap.add_argument("--out", type=Path, help="output directory (default topic-scans/<date>/)")
    ap.add_argument("--registry-years", type=int, help="registry (PROSPERO, INPLASY, OSF) window in years incl. current (default 3)")
    ap.add_argument("--review-years", type=int, help="PubMed review window in years (default 3)")
    ap.add_argument("--max-records", type=int, default=500,
                    help="per query; a search with more hits than this is truncated and counts as failed "
                         f"(PROSPERO: at most {MAX_RECORDS_PER_SEARCH} per search; larger searches are split by year)")
    ap.add_argument("--similar", action="store_true", help="also run PROSPERO similar-records (failure => UNKNOWN)")
    ap.add_argument("--only", action="append", default=[], help="scan only these candidate ids")
    ap.add_argument("--strict", action="store_true", help="exit 3 if any decision is UNKNOWN")
    args = ap.parse_args(argv)

    settings, cands = load_candidates(args.candidates)
    cands = select_candidates(cands, args.only)
    today = dt.date.today()
    registry_years = args.registry_years or int(settings.get("registry_years", 3))
    review_years = args.review_years or int(settings.get("review_years", 3))
    registry_since_year = today.year - registry_years + 1
    review_since = years_before(today, review_years)

    prospero, inplasy, osf, pubmed = ProsperoClient(), InplasyClient(), OsfClient(), PubMed()
    control = prospero.health(settings.get("positive_control", POSITIVE_CONTROL_ACCESSION))
    inplasy_control = inplasy.health()
    osf_control = osf.health()
    scanned_at = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    results = []
    for cand in cands:
        print(f"scanning {cand['id']} …", file=sys.stderr)
        results.append(scan_candidate(
            cand, prospero=prospero, inplasy=inplasy, osf=osf, pubmed=pubmed, today=today,
            registry_since_year=registry_since_year, review_since=review_since, registry_ok=control["ok"],
            inplasy_ok=inplasy_control["ok"], osf_ok=osf_control["ok"], run_similar=args.similar, max_records=args.max_records))

    if args.out:
        out_dir = args.out
    elif args.project:
        out_dir = REPO_ROOT / "projects" / args.project / "01_protocol" / "competitor-scan"
    else:
        out_dir = REPO_ROOT / "topic-scans" / today.isoformat()
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = {"scanned_at": scanned_at, "positive_control": control, "inplasy_control": inplasy_control, "osf_control": osf_control,
            "registry_since_year": registry_since_year,
            "review_since": review_since.isoformat(), "candidates_file": str(args.candidates), "similar": args.similar}
    (out_dir / "scan.json").write_text(json.dumps({"meta": meta, "results": [r.__dict__ for r in results]},
                                                  indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    with (out_dir / "opportunities.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for cand, res in zip(cands, results):
            writer.writerow(to_row(cand, res, scanned_at))
    (out_dir / "report.md").write_text(render_report(results, meta), encoding="utf-8")

    for r in results:
        print(f"{r.decision:15s} {r.id}  — {r.reasons[0] if r.reasons else ''}")
    print(f"wrote {out_dir}/{{scan.json,opportunities.csv,report.md}}", file=sys.stderr)
    if not all(c["ok"] for c in (control, inplasy_control, osf_control)):
        return 2
    if args.strict and any(r.decision == "UNKNOWN" for r in results):
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
