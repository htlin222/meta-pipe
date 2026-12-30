#!/usr/bin/env python3
"""Run multi-DB search, merge, dedupe, and summarize counts."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from env_utils import load_dotenv
from search_audit import MANUAL_SOURCES


def run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, check=False)
    if result.returncode != 0:
        raise SystemExit(result.returncode)


KEY_HELP = (
    "Missing API key(s) for the selected databases: {names}. Nothing was searched.\n"
    "This session cannot see them: a .env written in another session or container does not travel\n"
    "with a delegated agent. Check with\n"
    "  uv run tooling/python/import_keys_csv.py status --require {csv}\n"
    "and import the key sheet here (see .claude/skills/api-keys/SKILL.md), or skip the database\n"
    "(--skip-scopus / --skip-embase / --skip-cochrane)."
)


def required_keys(args: argparse.Namespace) -> list[str]:
    """Keys the selected databases need; checked before any search starts (#114)."""
    names = [] if args.allow_no_pubmed_key else ["PUBMED_API_KEY"]
    if not args.skip_scopus:
        names.append("SCOPUS_API_KEY")
    if not args.skip_embase:
        names.append("EMBASE_API_KEY")
    # Cochrane via ERM proxy needs COCHRANE_LIBRARY_URL, not an API key.
    # That check is handled inside cochrane_erm_fetch.py itself.
    return names


def check_keys(args: argparse.Namespace) -> None:
    missing = [name for name in required_keys(args) if not os.environ.get(name, "").strip()]
    if missing:
        raise SystemExit(KEY_HELP.format(names=", ".join(missing), csv=",".join(missing)))


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Run multi-DB search pipeline.")
    parser.add_argument("--root", default=".", help="Project root")
    parser.add_argument("--round", default="round-01", help="Round name")
    parser.add_argument("--email", required=True, help="Email for PubMed")
    parser.add_argument("--pico", default=None, help="Override PICO path")
    parser.add_argument("--expanded", default=None, help="Expanded terms YAML")
    parser.add_argument("--queries", default=None, help="Use an existing queries.txt")
    parser.add_argument("--skip-scopus", action="store_true")
    parser.add_argument("--skip-embase", action="store_true")
    parser.add_argument("--skip-cochrane", action="store_true")
    parser.add_argument("--cochrane-erm", action="store_true",
                        help="Use cochrane_erm_fetch.py (ego-browser, institutional proxy) "
                             "instead of the public API. Requires COCHRANE_LIBRARY_URL in .env.")
    parser.add_argument("--cochrane-abstracts", action="store_true",
                        help="With --cochrane-erm: visit each review page to extract abstracts.")
    parser.add_argument("--skip-zotero", action="store_true")
    parser.add_argument("--zotero-collection-key", default=None)
    parser.add_argument("--zotero-library-type", default=None)
    parser.add_argument("--zotero-library-id", default=None)
    parser.add_argument("--allow-no-pubmed-key", action="store_true",
                        help="Search PubMed without PUBMED_API_KEY (lower NCBI rate limit)")
    parser.add_argument("--manual-source", action="append", default=[], choices=MANUAL_SOURCES,
                        help="Include a source already imported into this round with import_export.py (repeatable)")
    args = parser.parse_args()
    check_keys(args)

    root = Path(args.root).resolve()
    round_dir = root / "02_search" / args.round
    existing = ("results.bib", "scopus.bib", "embase.bib", "cochrane.bib", "dedupe.bib", "search_audit.json")
    if any((round_dir / name).exists() for name in existing):
        raise SystemExit(f"Search outputs already exist for {args.round}; preserve the round and use a new round for updates")
    for source in args.manual_source:
        for name in (f"{source}.bib", f"{source}.log"):
            if not (round_dir / name).is_file():
                raise SystemExit(f"Missing {round_dir / name}: run import_export.py --source {source} first")
    round_dir.mkdir(parents=True, exist_ok=True)

    pico_path = Path(args.pico) if args.pico else root / "01_protocol" / "pico.yaml"
    queries_path = Path(args.queries) if args.queries else round_dir / "queries.txt"

    if not queries_path.exists():
        cmd = [
            sys.executable,
            str(Path(__file__).resolve().parent / "build_queries.py"),
            "--pico",
            str(pico_path),
            "--out",
            str(queries_path),
        ]
        if args.expanded:
            cmd.extend(["--expanded", str(args.expanded)])
        run(cmd)

    pubmed_bib = round_dir / "results.bib"
    pubmed_log = round_dir / "log.md"
    run(
        [
            sys.executable,
            str(Path(__file__).resolve().parent / "pubmed_fetch.py"),
            "--query",
            read_query(queries_path, "pubmed"),
            "--email",
            args.email,
            "--out-bib",
            str(pubmed_bib),
            "--out-log",
            str(pubmed_log),
        ]
    )

    bibs = [pubmed_bib]
    sources = ["pubmed"]

    if not args.skip_scopus:
        scopus_bib = round_dir / "scopus.bib"
        run(
            [
                sys.executable,
                str(Path(__file__).resolve().parent / "scopus_fetch.py"),
                "--query",
                read_query(queries_path, "scopus"),
                "--out-json",
                str(round_dir / "scopus.json"),
                "--out-bib",
                str(scopus_bib),
                "--out-log",
                str(round_dir / "scopus.log"),
                "--strict-cap",
            ]
        )
        bibs.append(scopus_bib)
        sources.append("scopus")

    if not args.skip_embase:
        embase_bib = round_dir / "embase.bib"
        run(
            [
                sys.executable,
                str(Path(__file__).resolve().parent / "embase_fetch.py"),
                "--query",
                read_query(queries_path, "embase"),
                "--out-json",
                str(round_dir / "embase.json"),
                "--out-bib",
                str(embase_bib),
                "--out-log",
                str(round_dir / "embase.log"),
            ]
        )
        bibs.append(embase_bib)
        sources.append("embase")

    if not args.skip_cochrane:
        cochrane_bib = round_dir / "cochrane.bib"
        cochrane_script = "cochrane_erm_fetch.py" if args.cochrane_erm else "cochrane_fetch.py"
        cmd = [
            sys.executable,
            str(Path(__file__).resolve().parent / cochrane_script),
            "--query",
            read_query(queries_path, "cochrane"),
            "--out-json",
            str(round_dir / "cochrane.json"),
            "--out-bib",
            str(cochrane_bib),
            "--out-log",
            str(round_dir / "cochrane.log"),
        ]
        if args.cochrane_erm:
            cmd.extend(["--include-abstracts"] if args.cochrane_abstracts else [])
        run(cmd)
        bibs.append(cochrane_bib)
        sources.append("cochrane")

    if not args.skip_zotero:
        collection_key = args.zotero_collection_key or os.getenv("ZOTERO_COLLECTION_KEY")
        library_type = args.zotero_library_type or os.getenv("ZOTERO_LIBRARY_TYPE")
        library_id = args.zotero_library_id or os.getenv("ZOTERO_LIBRARY_ID")
        if collection_key:
            if not library_type or not library_id:
                raise SystemExit("Zotero collection key provided but missing library type/id.")
            zotero_bib = round_dir / "zotero.bib"
            cmd = [
                sys.executable,
                str(Path(__file__).resolve().parent / "zotero_fetch.py"),
                "--collection-key",
                collection_key,
                "--library-type",
                library_type,
                "--library-id",
                library_id,
                "--out-bib",
                str(zotero_bib),
                "--out-log",
                str(round_dir / "zotero.log"),
            ]
            run(cmd)
            bibs.append(zotero_bib)
            sources.append("zotero")

    for source in dict.fromkeys(args.manual_source):
        bibs.append(round_dir / f"{source}.bib")
        sources.append(source)

    audit_command = [
        sys.executable, str(Path(__file__).with_name("search_audit.py")),
        "--root", str(root), "--round", args.round, "--queries", str(queries_path),
    ]
    for source in sources:
        audit_command.extend(["--source", source])
    run(audit_command)

    dedupe_cmd = [
        sys.executable,
        str(Path(__file__).resolve().parent / "multi_db_dedupe.py"),
        "--out-merged",
        str(round_dir / "merged.bib"),
        "--out-bib",
        str(round_dir / "dedupe.bib"),
        "--out-log",
        str(round_dir / "dedupe.log"),
    ]
    for bib in bibs:
        if not bib.is_file():
            raise SystemExit(f"Missing selected search export: {bib}")
        dedupe_cmd.extend(["--in-bib", str(bib)])
    # A paper an earlier round already holds is screened there: remove it from this round.
    # Rounds that pico.yaml lists under superseded_search_rounds are not counted, so the
    # round that replaces one keeps its records.
    superseded: set = set()
    pico_file = root / "01_protocol" / "pico.yaml"
    if pico_file.is_file():
        import yaml
        superseded = set((yaml.safe_load(pico_file.read_text(encoding="utf-8")) or {}).get("superseded_search_rounds") or {})
    for earlier in sorted((root / "02_search").glob("round-*/dedupe.bib")):
        if earlier.parent.name < args.round and earlier.parent.name not in superseded:
            dedupe_cmd.extend(["--known-bib", str(earlier)])
    run(dedupe_cmd)

    run(
        [
            sys.executable,
            str(Path(__file__).resolve().parent / "db_counts.py"),
            "--root",
            str(root),
            "--round",
            args.round,
        ]
    )

    run(
        [
            sys.executable,
            str(Path(__file__).resolve().parent / "search_report.py"),
            "--root",
            str(root),
            "--round",
            args.round,
        ]
    )




def read_query(path: Path, section: str) -> str:
    content = path.read_text().splitlines()
    start = None
    for i, line in enumerate(content):
        if line.strip().lower() == f"[{section}]":
            start = i + 1
            break
    if start is None:
        hint = ""
        if any(line.strip().lower().lstrip("# ").startswith(section) for line in content if line.strip().startswith("#")):
            hint = (f' The file has a "# {section}"-style comment heading: queries.txt sections are written '
                    f"[{section}] on a line of their own, and lines starting with # are comments.")
        raise SystemExit(f"Missing [{section}] in {path}.{hint}")
    query_lines = []
    for line in content[start:]:
        if line.strip().startswith("["):
            break
        if line.strip().startswith("#"):
            continue
        if line.strip():
            query_lines.append(line.strip())
    if not query_lines:
        raise SystemExit(f"Empty query for [{section}] in {path}")
    return " ".join(query_lines)


if __name__ == "__main__":
    main()
