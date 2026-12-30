#!/usr/bin/env python3
"""Expand PICO terms using MeSH and optional Emtree synonym files."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, List

import yaml

from build_queries import read_concepts
from mesh_expand import expand_terms


def read_emtree_csv(path: Path) -> Dict[str, List[str]]:
    if not path.exists():
        return {}
    mapping: Dict[str, List[str]] = {}
    for line in path.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        if "," not in line:
            continue
        preferred, synonym = line.split(",", 1)
        preferred = preferred.strip()
        synonym = synonym.strip()
        if not preferred or not synonym:
            continue
        mapping.setdefault(preferred, []).append(synonym)
    return mapping


def merge_emtree(terms: List[str], emtree_map: Dict[str, List[str]]) -> List[str]:
    expanded = set(terms)
    for term in terms:
        for synonym in emtree_map.get(term, []):
            expanded.add(synonym)
    return sorted(expanded)


def expand_block(
    base_terms: List[str],
    lookup_url: str,
    match: str,
    emtree_map: Dict[str, List[str]],
    cache_path: Path | None,
) -> List[str]:
    mesh_terms = expand_terms(base_terms, lookup_url, match, None, cache_path=cache_path)
    if emtree_map:
        return merge_emtree(mesh_terms, emtree_map)
    return mesh_terms


def main() -> None:
    parser = argparse.ArgumentParser(description="Expand PICO terms with MeSH and Emtree.")
    parser.add_argument("--pico", default="01_protocol/pico.yaml", help="Path to pico.yaml")
    parser.add_argument("--lookup-url", default=None, help="MeSH lookup URL override")
    parser.add_argument("--match", default="exact", help="MeSH lookup match mode")
    parser.add_argument("--cache", default=None, help="MeSH cache file path")
    parser.add_argument("--emtree-csv", default=None, help="Optional Emtree synonyms CSV")
    parser.add_argument("--out", default="02_search/round-01/expanded_terms.yaml", help="Output YAML")
    args = parser.parse_args()

    pico_path = Path(args.pico)
    if not pico_path.exists():
        raise SystemExit(f"Missing PICO file: {pico_path}")

    pico = yaml.safe_load(pico_path.read_text(encoding="utf-8")) or {}
    if not isinstance(pico, dict):
        raise SystemExit(f"{pico_path}: not a mapping of PICO elements")
    lookup_url = args.lookup_url or "https://id.nlm.nih.gov/mesh/lookup/descriptor"
    emtree_map = read_emtree_csv(Path(args.emtree_csv)) if args.emtree_csv else {}
    cache_path = Path(args.cache) if args.cache else None

    # The same reader as build_queries.py: every shape of pico.yaml it accepts (plain strings,
    # lists, terms / description / name), and the same stops. This script used to read only
    # `<element>.description`, so `terms:` were ignored and a plain-string pico was a crash.
    concepts = read_concepts(pico, pico_path)
    if not any(concepts.values()):
        raise SystemExit(f"{pico_path}: no PICO terms found")
    expanded = {concept: sorted(set(expand_block(terms, lookup_url, args.match, emtree_map, cache_path)))
                for concept, terms in concepts.items()}

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(yaml.safe_dump(expanded, sort_keys=False))


if __name__ == "__main__":
    main()
