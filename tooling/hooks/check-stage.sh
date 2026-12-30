#!/usr/bin/env bash
# Stage gate: check that a pipeline stage produced its required artifacts.
# Agent-neutral. Run it by hand (`make check-stage STAGE=03`), from any agent's
# task/turn hook, or from CI.
#
# Usage:
#   bash tooling/hooks/check-stage.sh [--project NAME] STAGE [STAGE...]
#   STAGE: 01|protocol 02|search 03|screening 04|fulltext 04b|eligibility 05|extraction
#          06|analysis 07|manuscript 08|grade|review 09|qa 10|submission
#
# Exit 0 = all requested stage checks passed;
# exit 2 = something is missing (the message says what). Exit 2 is what Claude
# Code task hooks read as "reject and send feedback"; other callers treat any
# non-zero exit as failure.

set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

project=""; stages=()
while [ $# -gt 0 ]; do
  case "$1" in
    --project)
      if [ "$#" -lt 2 ] || [ -z "$2" ]; then
        echo "Missing project name after --project" >&2
        exit 2
      fi
      project="$2"; shift 2 ;;
    -h|--help) sed -n '2,15p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) stages+=("$1"); shift ;;
  esac
done
if [ -z "$project" ]; then
  project="$(ls -td "$REPO"/projects/*/ 2>/dev/null | grep -v '/legacy/$' | head -1 | xargs -I{} basename {})"
fi
P="$REPO/projects/$project"
if [ -z "$project" ] || [ ! -d "$P" ]; then
  echo "Project not found: ${project:-<none>}" >&2
  exit 2
fi
if [ "${#stages[@]}" -eq 0 ]; then
  echo "Specify a stage (01–10)" >&2
  exit 2
fi

need() {  # need <kind f|d> <relative path> <why>; f = a non-empty file, d = a directory holding output
  if [ "$1" = d ]; then
    # init_project.py creates these directories empty, so the directory alone proves nothing.
    # nmakit (nma_14) writes to 06_analysis/nmakit/<figures|tables>, which counts as well.
    if [ -z "$(find "$P/$2" "$P/$(dirname "$2")/nmakit/$(basename "$2")" -type f -size +0 2>/dev/null | head -1)" ]; then
      echo "Stage incomplete ($project): no output in $2. $3"
      exit 2
    fi
    return 0
  fi
  if ! [ -s "$P/$2" ]; then
    echo "Stage incomplete ($project): $2 not found. $3"
    exit 2
  fi
}

methods() {  # methods <stage>: content checks (ma-end-to-end/scripts/methods_gate.py)
  # Stage 01 always (a new project must write its methods contract); later stages once the
  # contract exists, so projects that predate it keep their existence-only gates.
  if [ "$1" = 01 ] || grep -q '^analysis_plan:' "$P/01_protocol/pico.yaml" 2>/dev/null; then
    uv run --project "$REPO/tooling/python" --locked --quiet \
      "$REPO/ma-end-to-end/scripts/methods_gate.py" --root "$P" --stage "$1" --quiet || exit 2
  fi
}

assertions() {  # assertions <stage>: data integrity (ma-end-to-end/scripts/stage_assertions.py)
  # Enforced for projects created with gate_version >= 2 in .ma_meta.json; older projects predate
  # the file layout the assertions read, so their failures are printed as warnings.
  local version out
  version="$(jq -r '.gate_version // 0' "$P/.ma_meta.json" 2>/dev/null || echo 0)"
  out="$(uv run --project "$REPO/tooling/python" --locked --quiet \
           "$REPO/ma-end-to-end/scripts/stage_assertions.py" --root "$P" --stage "$1" --quiet 2>&1)"
  [ $? -eq 0 ] && return 0
  if [ "${version:-0}" -ge 2 ] 2>/dev/null; then
    printf '%s\n' "$out"; exit 2
  fi
  printf 'warning (not enforced: set "gate_version": 2 in .ma_meta.json): %s\n' "$out" >&2
}

for s in ${stages[@]+"${stages[@]}"}; do   # bash 3.2-safe empty array
  case "$(printf '%s' "$s" | tr '[:upper:]' '[:lower:]')" in
    01|protocol)   need f 01_protocol/pico.yaml "Protocol must include the PICO framework."
                   need f 01_protocol/eligibility.md "Eligibility criteria required."
                   methods 01 ;;
    02|search)     need f 02_search/round-01/dedupe.bib "Deduplicated bibliography required."
                   assertions 02 ;;
    03|screening)  need f 03_screening/round-01/decisions.csv "Screening decisions required."
                   assertions 03 ;;
    04|fulltext)   need f 04_fulltext/manifest.csv "PDF manifest required."
                   [ -s "$P/04_fulltext/fulltext_decisions.csv" ] && assertions 04 ;;
    04b|eligibility)
                   uv run --project "$REPO/tooling/python" --locked \
                     "$REPO/ma-end-to-end/scripts/validate_stage_transition.py" --root "$P" \
                     --from-stage 04 --to-stage 04b --out 09_qa/fulltext_transition_report.md || exit $? ;;
    05|extraction) if [ ! -s "$P/05_extraction/extraction.csv" ]; then
                     need f 05_extraction/round-01/extraction.csv "Extraction data required."
                   fi
                   methods 05
                   assertions 05 ;;
    06|analysis|meta-analysis)
                   need d 06_analysis/figures "Analysis figures required."
                   need d 06_analysis/tables "Analysis tables required."
                   methods 06 ;;
    07|manuscript) need f 07_manuscript/index.qmd "Manuscript required."
                   for pdf in "$P/07_manuscript/_manuscript/index.pdf" "$P/07_manuscript/index.pdf"; do
                     if [ -s "$pdf" ]; then   # rendered: its layout must pass (no overprinted tables)
                       uv run --project "$REPO/tooling/python" --locked \
                         "$REPO/ma-publication-quality/scripts/pdf_layout_audit.py" --pdf "$pdf" \
                         --png-dir "$P/09_qa/pdf_layout" || exit 2
                       break
                     fi
                   done
                   methods 07 ;;
    08|grade|review) need f 08_reviews/grade_summary.csv "GRADE assessment required."
                   methods 08
                   assertions 08 ;;
    09|qa)         need f 09_qa/pipeline-checklist.md "PRISMA checklist required."
                   assertions 09 ;;
    10|submission) uv run --project "$REPO/tooling/python" --locked \
                     "$REPO/ma-end-to-end/scripts/final_qa_report.py" --root "$P" || exit $? ;;
    *)             echo "Unknown stage: $s" >&2; exit 2 ;;
  esac
done
exit 0
