#!/usr/bin/env python3
"""Build database-specific queries from pico.yaml."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any, Iterable, List

import yaml


def split_terms(value: Any, in_list: bool = False) -> List[str]:
    """Terms of one PICO element.

    A plain string is a list written on one line: it is split on ``;``, ``|`` and
    ``,``. An item of a YAML list is already one term and keeps its commas: a MeSH
    heading such as ``Receptor, ErbB-2[mh]`` or ``Lymphoma, Large B-Cell, Diffuse``
    (what expand_terms.py writes) used to be split into ``Receptor[tiab] OR
    ErbB-2[mh]``, a heading that does not exist next to a word that matches
    everything.
    """
    if not value:
        return []
    if isinstance(value, list):
        terms = []
        for item in value:
            terms.extend(split_terms(item, in_list=True))
        return terms
    if isinstance(value, str):
        raw = value.replace("|", ";")
        parts = [p.strip() for p in re.split(r";" if in_list else r";|,", raw) if p.strip()]
        return parts
    return []


def pico_terms(value: Any, prose: List[str] | None = None) -> List[str]:
    """Terms from any PICO element shape Stage 01 or a template may write (#111).

    Accepts a plain string, a list of strings, a dict with ``terms`` / ``description`` /
    ``name``, or a list of such dicts. Terms cut from a plain string (not items of a
    list) are also appended to ``prose``: they may be a sentence, see read_concepts().
    """
    if isinstance(value, dict):
        for key in ("terms", "description", "name"):
            if value.get(key):
                return pico_terms(value[key], prose)
        return []
    if isinstance(value, list):
        terms: List[str] = []
        for item in value:
            terms.extend(pico_terms(item, prose) if isinstance(item, (dict, list)) else split_terms(item, in_list=True))
        return terms
    terms = split_terms(value)
    if prose is not None:
        prose.extend(terms)
    return terms


def outcome_terms(block: Any, prose: List[str] | None = None) -> List[str]:
    """Outcome terms from ``outcomes`` as a string, a list, or a primary/secondary mapping."""
    if isinstance(block, dict) and ({"primary", "secondary"} & block.keys()):
        return pico_terms(block.get("primary"), prose) + pico_terms(block.get("secondary"), prose)
    return pico_terms(block, prose)


def quote(term: str) -> str:
    term = term.strip()
    if " " in term and not term.startswith('"'):
        return f'"{term}"'
    return term


def group_terms(terms: List[str], fmt) -> str:
    if not terms:
        return ""
    formatted = [fmt(quote(t)) for t in terms]
    if len(formatted) == 1:
        return formatted[0]
    return "(" + " OR ".join(formatted) + ")"


def group_terms_raw(terms: List[str], fmt) -> str:
    """Like group_terms but without pre-quoting.

    The non-PubMed builders must see the raw term so they can detect and strip a
    trailing PubMed field tag. ``quote()`` would wrap the tag inside the quotes
    (``"Receptor, ErbB-2[mh]"``), hiding it from the tag parser. PubMed keeps
    using ``group_terms`` so its behaviour is unchanged.
    """
    if not terms:
        return ""
    formatted = [fmt(t) for t in terms]
    if len(formatted) == 1:
        return formatted[0]
    return "(" + " OR ".join(formatted) + ")"


# The names one PICO element goes by in this repo's templates, fixtures and scripts.
CONCEPT_KEYS = {
    "population": ("population", "participants", "patients"),
    "intervention": ("intervention", "interventions", "exposure"),
    "comparison": ("comparison", "comparator", "comparators", "control"),
    "outcomes": ("outcomes", "outcome"),
}

TAG_RE = re.compile(r"\[([^\]]+)\]\s*$")

# Pipeline setting. A term cut from a description or a one-line string is searched as one exact
# phrase; with more words than this it is taken for a sentence ("Adults with HER2-positive early
# breast cancer"), which finds almost nothing. Items of a list (terms: [...]) are never judged.
MAX_PROSE_WORDS = 4


def read_concepts(pico: dict, source: Any, expanded: bool = False) -> dict[str, List[str]]:
    """The search terms of each PICO concept, or SystemExit when a concept would be lost or garbled."""
    # Each concept is read under any of the names the repo's own templates, fixtures
    # and scripts use. Only `comparison` used to be read, so a protocol that wrote
    # `comparator:` (tests/fixtures, generate_prospero_protocol.py) lost that concept
    # without a word; the same for `interventions:` and `outcome:`.
    concepts: dict[str, List[str]] = {}
    for concept, names in CONCEPT_KEYS.items():
        present = [n for n in names if pico.get(n)]
        if len(present) > 1:
            raise SystemExit(f"{source}: {' and '.join(present)} both given; keep one name for the {concept} element")
        prose: List[str] = []
        if not present:
            terms = []
        elif expanded:
            terms = split_terms(pico[present[0]])
        else:
            terms = (outcome_terms if concept == "outcomes" else pico_terms)(pico[present[0]], prose)
        if present and not terms:
            raise SystemExit(
                f"{source}: '{present[0]}' is filled in but holds no search terms (looked for a string, a list, "
                "or terms / description / name). The query would be built without this concept."
            )
        # A sentence split on its commas leaves halves of a bracket or of a quoted
        # phrase ("any HER2 expression (positive", "ultralow)"), and the stray
        # bracket regroups the whole Boolean query.
        broken = [t for t in terms if t.count("(") != t.count(")") or t.count('"') % 2]
        sentences = [t for t in prose if "[" not in t and '"' not in t and len(t.split()) > MAX_PROSE_WORDS]
        if broken or sentences:
            raise SystemExit(
                f"{source}: '{present[0]}' is a description, not search terms: "
                + "; ".join(repr(t) for t in (broken + [t for t in sentences if t not in broken])[:5])
                + (" (unpaired bracket or quote after splitting on commas)" if broken else
                   f" (more than {MAX_PROSE_WORDS} words would be searched as one exact phrase)")
                + f". List the search terms and synonyms for {concept}, e.g.\n"
                + f"  {present[0]}:\n    description: <the sentence>\n    terms: [term one, term two]"
            )
        concepts[concept] = terms
    return concepts


def split_field_tag(term: str) -> tuple[str, str]:
    """Split a PubMed-tagged term into (bare_term, normalized_tag).

    PubMed field tags are a PubMed-only construct. Emitting them inside another
    database's field operator produces invalid syntax -- e.g.
    ``TITLE-ABS-KEY("Breast Neoplasms"[MeSH])`` is rejected by Scopus. Every
    non-PubMed builder therefore strips the tag and maps it to that database's
    own field, instead of passing it through verbatim.

    Returns the bare term (quotes preserved) and one of:
    ``ti``, ``tiab``, ``mesh``, ``pt``, or ``""`` when the term carried no tag.
    """
    match = TAG_RE.search(term.strip())
    if not match:
        return term.strip(), ""

    bare = term[: match.start()].strip()
    raw = match.group(1).strip().lower()

    if raw in ("ti", "title"):
        tag = "ti"
    elif raw in ("tiab", "tw", "all fields"):
        tag = "tiab"
    elif raw in ("mesh", "mesh terms", "mh", "majr"):
        tag = "mesh"
    elif raw in ("pt", "publication type"):
        tag = "pt"
    else:
        tag = "tiab"
    return bare, tag


def requote(term: str) -> str:
    """Re-quote a bare term for databases that cannot parse bare commas.

    ``Receptor, ErbB-2`` is a legal unquoted PubMed MeSH term but breaks
    Scopus/Embase parsing, where the comma is a delimiter.
    """
    term = term.strip()
    if term.startswith('"') and term.endswith('"'):
        return term
    if " " in term or "," in term:
        return f'"{term}"'
    return term


def build_pubmed_group(terms: List[str]) -> str:
    """PubMed: untagged terms get [tiab]; a tagged term keeps its tag OUTSIDE the quotes.

    ``Breast Neoplasms[MeSH]`` used to be quoted whole, ``"Breast Neoplasms[MeSH]"``.
    PubMed reads that as the All Fields phrase "breast neoplasms mesh" (2 records on
    2026-12-29, against 391,625 for ``Breast Neoplasms[MeSH]``), so every
    multi-word MeSH heading or tagged phrase silently left the query. A term that
    holds a bracket but does not end in one tag (a hand-written expression) is
    passed through as written.
    """

    def fmt(term: str) -> str:
        term = term.strip()
        if "[" not in term:
            return f"{quote(term)}[tiab]"
        match = TAG_RE.search(term)
        bare = term[: match.start()].strip() if match else ""
        if not match or not bare or "[" in bare:
            return term
        if split_field_tag(term)[1] == "mesh":
            # Unquoted, so that PubMed maps an entry term to its heading: on 2026-12-29
            # `Receptor, ErbB-2[mh]` found 35,124 records and `"Receptor, ErbB-2"[mh]` none.
            return f"{bare.strip(chr(34))}[{match.group(1).strip()}]"
        return f"{quote(bare)}[{match.group(1).strip()}]"

    return group_terms_raw(terms, fmt)


def build_scopus_group(terms: List[str]) -> str:
    """Scopus: strip PubMed tags, map [ti] to TITLE(), everything else to
    TITLE-ABS-KEY(). Publication types have no Scopus field equivalent, so they
    degrade to a free-text TITLE-ABS-KEY match rather than being dropped."""

    def fmt(term: str) -> str:
        bare, tag = split_field_tag(term)
        bare = requote(bare)
        return f"TITLE({bare})" if tag == "ti" else f"TITLE-ABS-KEY({bare})"

    return group_terms_raw(terms, fmt)


def build_embase_group(terms: List[str]) -> str:
    """Embase (Emtree syntax): strip PubMed tags, map [ti] to :ti and MeSH
    descriptors to an exploded Emtree term; everything else to :ti,ab,kw."""

    def fmt(term: str) -> str:
        bare, tag = split_field_tag(term)
        if tag == "mesh":
            return f"{requote(bare).lower()}/exp"
        if tag == "ti":
            return f"{requote(bare)}:ti"
        return f"{requote(bare)}:ti,ab,kw"

    return group_terms_raw(terms, fmt)


def build_cochrane_group(terms: List[str]) -> str:
    """Cochrane CENTRAL: strip PubMed tags, map MeSH to [mh] and [ti] to :ti."""

    def fmt(term: str) -> str:
        bare, tag = split_field_tag(term)
        bare = requote(bare)
        if tag == "mesh":
            return f"[mh {bare}]"
        if tag == "ti":
            return f"{bare}:ti"
        return bare

    return group_terms_raw(terms, fmt)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build database queries from pico.yaml"
    )
    parser.add_argument(
        "--pico", default="01_protocol/pico.yaml", help="Path to pico.yaml"
    )
    parser.add_argument("--expanded", default=None, help="Expanded terms YAML")
    parser.add_argument(
        "--out", default="02_search/round-01/queries.txt", help="Output file"
    )
    args = parser.parse_args()

    source = Path(args.expanded or args.pico)
    if not source.exists():
        raise SystemExit(f"Missing {'expanded terms' if args.expanded else 'PICO'} file: {source}")
    pico = yaml.safe_load(source.read_text(encoding="utf-8")) or {}
    if not isinstance(pico, dict):
        raise SystemExit(f"{source}: not a mapping of PICO elements")
    concepts = read_concepts(pico, source, expanded=bool(args.expanded))
    population, intervention = concepts["population"], concepts["intervention"]
    comparison, outcomes = concepts["comparison"], concepts["outcomes"]
    if not (population or intervention):
        raise SystemExit(f"{source}: no population or intervention terms found")
    used = ", ".join(f"{c} ({len(t)} term{'s' if len(t) != 1 else ''})" for c, t in concepts.items() if t)
    unused = ", ".join(c for c, t in concepts.items() if not t)
    print(f"Concepts combined with AND: {used}")
    if unused:
        print(f"Not in the query (no such element in {source.name}): {unused}")

    # population, intervention, comparison, outcomes populated above

    def join_parts(parts: List[str]) -> str:
        parts = [p for p in parts if p]
        return " AND ".join(parts) if parts else ""

    pubmed = join_parts(
        [
            build_pubmed_group(population),
            build_pubmed_group(intervention),
            build_pubmed_group(comparison),
            build_pubmed_group(outcomes),
        ]
    )

    scopus = join_parts(
        [
            build_scopus_group(population),
            build_scopus_group(intervention),
            build_scopus_group(comparison),
            build_scopus_group(outcomes),
        ]
    )

    embase = join_parts(
        [
            build_embase_group(population),
            build_embase_group(intervention),
            build_embase_group(comparison),
            build_embase_group(outcomes),
        ]
    )

    cochrane = join_parts(
        [
            build_cochrane_group(population),
            build_cochrane_group(intervention),
            build_cochrane_group(comparison),
            build_cochrane_group(outcomes),
        ]
    )

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# Generated from {source}",
        f"# Concepts combined with AND: {used}",
        f"# Not in the query: {unused or 'none'}",
        "",
        "[pubmed]",
        pubmed or "",
        "",
        "[scopus]",
        scopus or "",
        "",
        "[embase]",
        embase or "",
        "",
        "[cochrane]",
        cochrane or "",
        "",
        "# Review and refine queries per database syntax before running searches.",
    ]
    out_path.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
