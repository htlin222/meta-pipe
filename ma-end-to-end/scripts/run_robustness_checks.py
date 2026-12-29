#!/usr/bin/env python3
"""Generate agreement statistics, a PRISMA flow, and artifact hashes."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Run robustness checks.")
    parser.add_argument("--root", default=None, help="Project root (default: repo root)")
    parser.add_argument("--round", default="round-01", help="Search/screening round")
    parser.add_argument("--decisions-column", default="final_decision", help="Final decision column")
    parser.add_argument("--col-a", default="Reviewer1_Decision", help="Reviewer A column")
    parser.add_argument("--col-b", default="Reviewer2_Decision", help="Reviewer B column")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[2]
    root = Path(args.root).resolve() if args.root else repo_root

    search_audit = root / "02_search" / args.round / "search_audit.json"
    if not search_audit.exists():
        raise SystemExit(f"Missing search audit: {search_audit}")

    # Import scripts by adding their directories to sys.path
    sys.path.append(str(repo_root / "ma-screening-quality" / "scripts"))
    sys.path.append(str(repo_root / "ma-manuscript-quarto" / "scripts"))

    import dual_review_agreement  # type: ignore
    import prisma_flow  # type: ignore

    decisions_csv = root / "03_screening" / args.round / "decisions.csv"
    agreement_out = root / "03_screening" / args.round / "agreement.md"
    agreement_out.parent.mkdir(parents=True, exist_ok=True)

    a_vals = dual_review_agreement.read_column(decisions_csv, args.col_a)
    b_vals = dual_review_agreement.read_column(decisions_csv, args.col_b)
    stats = dual_review_agreement.agreement_stats(a_vals, b_vals)
    agreement_out.write_text("\n".join(dual_review_agreement.report_lines(stats)) + "\n", encoding="utf-8")
    one_sided = stats["only_a"] + stats["only_b"]
    if one_sided:
        raise SystemExit(
            f"{one_sided} record(s) in {decisions_csv} have a decision from only one reviewer "
            f"(see {agreement_out}); complete the dual review first"
        )

    prisma_out = root / "07_manuscript" / "prisma_flow.md"
    prisma_svg = root / "07_manuscript" / "prisma_flow.svg"
    counts = prisma_flow.build_prisma_summary(
        root=root,
        round_name=None,
        decisions_column=args.decisions_column,
        out_md=prisma_out,
        strict=True,
    )
    prisma_flow.render_svg(prisma_svg, counts)

    subprocess.run(
        [sys.executable, str(Path(__file__).with_name("hash_artifacts.py")), "--root", str(root)],
        check=True,
    )


if __name__ == "__main__":
    main()
