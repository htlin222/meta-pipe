"""Fetch the published benchmark figures used by the figure review loop.

Reads ma-publication-quality/references/figure-benchmarks.tsv (file, pmcid, version, href) and downloads each
image from the PMC Open Access bucket on AWS (no login, no captcha). Copies figure-benchmarks.yaml next to
the images as manifest.yaml. Images stay outside the repository (licences are CC BY or CC BY-NC; see the YAML).

Usage:
  uv run ma-publication-quality/scripts/fetch_figure_benchmarks.py --out ~/.cache/meta-pipe/figure-benchmarks
"""
from __future__ import annotations

import argparse
import csv
import shutil
import sys
import urllib.request
from pathlib import Path

HOST = "https://pmc-oa-opendata.s3.amazonaws.com"
REF = Path(__file__).resolve().parent.parent / "references"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path.home() / ".cache/meta-pipe/figure-benchmarks")
    ap.add_argument("--force", action="store_true", help="re-download files that already exist")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    shutil.copy(REF / "figure-benchmarks.yaml", a.out / "manifest.yaml")
    fails = 0
    with open(REF / "figure-benchmarks.tsv", newline="") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            dest = a.out / Path(r["file"]).name
            if dest.exists() and not a.force:
                print(f"have {dest.name}")
                continue
            url = f"{HOST}/{r['pmcid']}.{r['pmc_s3_version']}/{r['href']}"
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "meta-pipe-figure-benchmarks"})
                with urllib.request.urlopen(req, timeout=60) as resp:
                    dest.write_bytes(resp.read())
                print(f"ok   {dest.name}")
            except Exception as e:  # network or 404: keep going, report at the end
                fails += 1
                print(f"FAIL {dest.name} <- {url} ({e})", file=sys.stderr)
    print(f"gallery: {a.out} ({fails} failed)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
