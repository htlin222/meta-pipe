#!/usr/bin/env bash
# One command from frozen data to a rendered manuscript (Word + HTML) and supplement.
#
#   bash papers/validation-ldh/build.sh                    # real data in data/ -> results/, manuscript/build/
#   bash papers/validation-ldh/build.sh --runs runs/       # first collect runs/ and gate logs into data/
#   bash papers/validation-ldh/build.sh --strict           # fail on any missing number or editor placeholder
#   bash papers/validation-ldh/build.sh --demo             # SYNTHETIC data -> build-demo/ (watermarked); tests the build
#   bash papers/validation-ldh/build.sh --demo --scenario poor   # synthetic data that miss the thresholds
#
# Steps: [collect runs + gate logs] -> score.py -> figures -> tables -> fill tokens -> pandoc.
# Needs uv and pandoc >= 2.11. Quarto is not needed (it can render manuscript/build/index.qmd as well).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
S="$HERE/scripts"
demo=0; strict=0; runs=""; scenario="good"
while [ $# -gt 0 ]; do
  case "$1" in
    --demo) demo=1; shift ;;
    --scenario) scenario="$2"; shift 2 ;;
    --strict) strict=1; shift ;;
    --runs) runs="$2"; shift 2 ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
uvr() { uv run --quiet "$@" 2> >(grep -v UV_NATIVE_TLS >&2); }

if [ $demo = 1 ]; then
  OUT="$HERE/build-demo"; rm -rf "$OUT"; mkdir -p "$OUT"
  DATA="$OUT/synthetic"; RES="$OUT/results"; MS="$OUT/manuscript"
  uvr "$S/make_synthetic.py" --out "$DATA" --scenario "$scenario"
else
  DATA="$HERE/data"; RES="$HERE/results"; MS="$HERE/manuscript/build"
  if [ -n "$runs" ]; then
    uvr "$S/agent_events.py" --runs "$runs" --out "$DATA/gate_metrics.csv" --episodes "$DATA/gate_episodes.csv"
    uvr "$S/collect_runs.py" --runs "$runs" --data "$DATA"
  fi
  for f in reference.csv per_study.csv per_review.csv; do
    [ -f "$DATA/$f" ] || { echo "missing $DATA/$f (see data/SCHEMA.md); try --demo to test the build" >&2; exit 2; }
  done
fi

mkdir -p "$RES" "$MS"
uvr "$S/score.py" --data "$DATA" --out "$RES"
uvr "$S/make_figures.py" --data "$DATA" --summary "$RES/summary.json" --frame "$HERE/data/frame.csv" --out "$RES/figures"
uvr "$S/make_tables.py" --data "$DATA" --summary "$RES/summary.json" --out "$RES"
flag=""; [ $strict = 1 ] && flag="--strict"
uvr "$S/fill_results.py" --summary "$RES/summary.json" --src "$HERE/manuscript/index.qmd" --out "$MS/index.qmd" $flag
uvr "$S/fill_results.py" --summary "$RES/summary.json" --src "$HERE/manuscript/supplement.qmd" --out "$MS/supplement.qmd" $flag
uvr "$S/fill_results.py" --summary "$RES/summary.json" --src "$HERE/manuscript/cover_letter.qmd" --out "$MS/cover_letter.qmd" $flag

# Quarto-style author objects -> plain strings for pandoc; demo builds get a watermark line
python3 - "$MS" "$demo" <<'PY'
import re, sys
from pathlib import Path
ms, demo = Path(sys.argv[1]), sys.argv[2] == "1"
for name in ("index.qmd", "supplement.qmd", "cover_letter.qmd"):
    f = ms / name
    t = f.read_text()
    head, body = t.split("\n---\n", 1) if t.startswith("---") else ("", t)
    names = re.findall(r"- name: \"?([^\"\n]+)\"?", head)
    if names:
        head = re.sub(r"author:\n(?:  .*\n?)+", "author:\n" + "".join(f"  - \"{n}\"\n" for n in names), head + "\n")
        head = head.rstrip("\n")
    head = re.sub(r"\ndate: last-modified", "", head)
    if demo:
        body = ("::: {custom-style=\"Warning\"}\n**SYNTHETIC DEMO BUILD — random numbers, not study results.**\n:::\n\n" + body)
    f.write_text(head + "\n---\n" + body)
PY

cd "$MS"
for name in index supplement cover_letter; do
  for fmt in docx html; do
    extra=""; [ $fmt = html ] && extra="--embed-resources --standalone"
    pandoc "$name.qmd" -f markdown -o "$name.$fmt" --citeproc --bibliography references.bib --csl vancouver.csl \
      --resource-path=".:$RES" $extra 2> >(grep -v "^\[WARNING\] Could not convert TeX math" >&2)
  done
done

# What is still missing: unresolved tokens and editor placeholders in square brackets
python3 - "$MS" "$strict" <<'PY'
import re, sys
from pathlib import Path
ms, strict = Path(sys.argv[1]), sys.argv[2] == "1"
pending, editor = [], []
for name in ("index.qmd", "supplement.qmd", "cover_letter.qmd"):
    t = re.sub(r"<!--.*?-->", "", (ms / name).read_text(), flags=re.S)
    t = re.sub(r"```.*?```", "", t, flags=re.S)
    pending += [f"{name}: {m}" for m in re.findall(r"\[\[pending: [^\]]+\]\]", t)]
    editor += [f"{name}: {' '.join(m.split())}" for m in re.findall(r"(?<!\[)\[(?![@\[])[^\]\[]{2,200}\](?![(\[\]])", t)]
print(f"\nunresolved result tokens: {len(pending)}; editor placeholders: {len(editor)}")
from collections import Counter
for x, n in Counter(editor).items():
    print("  ", x, f"(x{n})" if n > 1 else "")
if strict and (pending or editor):
    sys.exit("strict: the manuscript still has missing numbers or placeholders")
PY
echo "built: $MS/index.docx, index.html, supplement.docx, supplement.html, cover_letter.docx"
