#!/usr/bin/env bash
# build_manuscript.sh — Validate, lint, and render any project's manuscript.
# Generalized tool: lives in ma-manuscript-quarto/scripts/, works for any project.
#
# Usage:
#   bash ma-manuscript-quarto/scripts/build_manuscript.sh --project <name> [options]
#
# Options:
#   --project <name>  Project directory name under projects/ (REQUIRED)
#   --fix             Auto-fix lint issues (trailing whitespace, blank lines, etc.)
#   --render          Render to DOCX/HTML/PDF via Quarto
#   --verify-doi      Verify DOIs via Crossref API (slow, ~1s per entry)
#   --patch-doi       Verify + auto-patch missing DOIs (confidence >= 85%)
#   --all             Run everything (fix + render + verify-doi)
#   --formats <list>  Comma-separated render formats (default: docx,html,pdf)
#   (no options)      Validation + lint only (fast, no rendering)
#
# Examples:
#   bash ma-manuscript-quarto/scripts/build_manuscript.sh --project hrd-parp-inhibitors
#   bash ma-manuscript-quarto/scripts/build_manuscript.sh --project ici-breast-cancer --all
#   bash ma-manuscript-quarto/scripts/build_manuscript.sh --project hrd-parp-inhibitors --render --formats docx

set -euo pipefail

# Resolve repo root (this script lives in ma-manuscript-quarto/scripts/)
REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

# -------------------------------------------------------------------
# Parse arguments
# -------------------------------------------------------------------
PROJECT_NAME=""
DO_FIX=false
DO_RENDER=false
DO_VERIFY_DOI=false
DO_PATCH_DOI=false
FORMATS="docx,html,pdf"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project)    PROJECT_NAME="$2"; shift 2 ;;
    --fix)        DO_FIX=true; shift ;;
    --render)     DO_RENDER=true; shift ;;
    --verify-doi) DO_VERIFY_DOI=true; shift ;;
    --patch-doi)  DO_VERIFY_DOI=true; DO_PATCH_DOI=true; shift ;;
    --all)        DO_FIX=true; DO_RENDER=true; DO_VERIFY_DOI=true; shift ;;
    --formats)    FORMATS="$2"; shift 2 ;;
    -h|--help)
      sed -n '2,/^$/p' "$0" | sed 's/^# \?//'
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      echo "Usage: $0 --project <name> [--fix] [--render] [--all] [--formats <list>]" >&2
      exit 1
      ;;
  esac
done

if [ -z "$PROJECT_NAME" ]; then
  echo "Error: --project <name> is required" >&2
  echo "Usage: $0 --project <name> [--fix] [--render] [--all]" >&2
  echo "" >&2
  echo "Available projects:" >&2
  for d in "$REPO_ROOT"/projects/*/07_manuscript; do
    [ -d "$d" ] && echo "  --project $(basename "$(dirname "$d")")" >&2
  done
  exit 1
fi

# Derive paths
PROJECT_ROOT="$REPO_ROOT/projects/$PROJECT_NAME"
ANALYSIS_DIR="$PROJECT_ROOT/06_analysis"
MS_DIR="$PROJECT_ROOT/07_manuscript"

if [ ! -d "$MS_DIR" ]; then
  echo "Error: Manuscript directory not found: $MS_DIR" >&2
  exit 1
fi

# -------------------------------------------------------------------
# Colors and helpers
# -------------------------------------------------------------------
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
RED='\033[0;31m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

ok()   { printf "${GREEN}✓${NC} %s\n" "$1"; }
warn() { printf "${YELLOW}⚠${NC} %s\n" "$1"; }
fail() { printf "${RED}✗${NC} %s\n" "$1"; }
info() { printf "${CYAN}→${NC} %s\n" "$1"; }

echo "============================================"
printf "  ${BOLD}Manuscript Build & Validation Report${NC}\n"
echo "  Project: $PROJECT_NAME"
echo "  $(date '+%Y-%m-%d %H:%M')"
echo "============================================"
echo ""

ERRORS=0

# Every Python step runs in the locked tooling environment. If uv.lock no longer matches
# tooling/python/pyproject.toml (a local `uv add`, another uv version), `uv run --locked` fails
# before the script even starts, which used to look like a failed check (#121). Check once, say
# exactly what is out of step, and fall back to --frozen: the same pinned versions from uv.lock,
# without re-resolving, so the build and a direct run agree.
UV_LOCK="--locked"
set +e
lock_check=$(uv lock --check --project "$REPO_ROOT/tooling/python" 2>&1)
lock_rc=$?
set -e
if [ "$lock_rc" -ne 0 ]; then
  warn "tooling/python/uv.lock is out of step with pyproject.toml; running steps with --frozen (versions from uv.lock)"
  echo "$lock_check" | grep -v UV_NATIVE_TLS | sed 's/^/    /' | tail -5
  echo "    Fix: cd tooling/python && uv lock   (or: git checkout tooling/python/uv.lock pyproject.toml)"
  UV_LOCK="--frozen"
fi

# -------------------------------------------------------------------
# 1. Sync figures/tables from 06_analysis
# -------------------------------------------------------------------
info "Step 1: Syncing figures and tables from 06_analysis"

mkdir -p "$MS_DIR/figures" "$MS_DIR/tables"

fig_count=0
if [ -d "$ANALYSIS_DIR/figures" ]; then
  shopt -s nullglob
  for f in "$ANALYSIS_DIR/figures"/*.png; do
    command cp -f "$f" "$MS_DIR/figures/" && fig_count=$((fig_count+1))
  done
  shopt -u nullglob
fi
# Also copy subgroup figures
if [ -d "$ANALYSIS_DIR/figures/subgroups" ]; then
  mkdir -p "$MS_DIR/figures/subgroups"
  shopt -s nullglob
  for f in "$ANALYSIS_DIR/figures/subgroups"/*.png; do
    command cp -f "$f" "$MS_DIR/figures/subgroups/" && fig_count=$((fig_count+1))
  done
  shopt -u nullglob
fi

tbl_count=0
if [ -d "$ANALYSIS_DIR/tables" ]; then
  shopt -s nullglob
  for f in "$ANALYSIS_DIR/tables"/*.png "$ANALYSIS_DIR/tables"/*.csv; do
    command cp -f "$f" "$MS_DIR/tables/" && tbl_count=$((tbl_count+1))
  done
  shopt -u nullglob
fi
if [ -d "$ANALYSIS_DIR/tables/subgroups" ]; then
  mkdir -p "$MS_DIR/tables/subgroups"
  shopt -s nullglob
  for f in "$ANALYSIS_DIR/tables/subgroups"/*.csv; do
    command cp -f "$f" "$MS_DIR/tables/subgroups/" && tbl_count=$((tbl_count+1))
  done
  shopt -u nullglob
fi

ok "Synced $fig_count figures, $tbl_count table files"

# Methods/Results paragraphs written by the analysis scripts -> _generated/*.md includes
# (always run: the scaffold's .qmd files include _generated/*, so they must exist before render)
set +e
snip_out=$(cd "$REPO_ROOT" && uv run --project "$REPO_ROOT/tooling/python" $UV_LOCK python ma-manuscript-quarto/scripts/collect_snippets.py \
  --project "$PROJECT_NAME" 2>&1 | grep -v UV_NATIVE_TLS)
set -e
echo "$snip_out" | sed 's/^/  /'
if echo "$snip_out" | grep -q "^WARN"; then
  warn "Analysis snippets not yet included in the manuscript (see above)"
fi
echo ""

# -------------------------------------------------------------------
# 2. BibTeX tidy
# -------------------------------------------------------------------
info "Step 2: BibTeX tidy (bibtex-tidy)"

if [ -f "$MS_DIR/references.bib" ] && command -v bibtex-tidy &>/dev/null; then
  tidy_flags="--curly --numeric --sort-fields --trailing-commas --remove-empty-fields --encode-urls --sort"
  if $DO_FIX; then
    info "Tidying references.bib in-place..."
    set +e
    tidy_output=$(bibtex-tidy "$MS_DIR/references.bib" --modify $tidy_flags --quiet 2>&1)
    tidy_rc=$?
    set -e
    if [ $tidy_rc -eq 0 ]; then
      ok "references.bib tidied"
    else
      fail "bibtex-tidy failed"
      echo "$tidy_output"
      ERRORS=$((ERRORS+1))
    fi
  else
    # Dry-run: check if file would change
    set +e
    tidy_output=$(bibtex-tidy "$MS_DIR/references.bib" --no-modify $tidy_flags --quiet 2>&1)
    tidy_rc=$?
    set -e
    if [ $tidy_rc -eq 0 ]; then
      ok "references.bib is valid BibTeX"
    else
      warn "references.bib has formatting issues (use --fix to auto-tidy)"
    fi
  fi
elif [ ! -f "$MS_DIR/references.bib" ]; then
  fail "references.bib not found"
  ERRORS=$((ERRORS+1))
else
  warn "bibtex-tidy not installed (pnpm add -g bibtex-tidy)"
fi
echo ""

# -------------------------------------------------------------------
# 3. Citation coverage check
# -------------------------------------------------------------------
info "Step 3: Citation coverage"

# Citation keys in the QMD files, read the way Pandoc reads them: the key only, without a
# locator or suffix ("[@Page2021, p. 3]" cites Page2021; the old text pipeline glued the locator
# onto the key and rejected the citation, #82). Cross-references (@fig-x, @tbl-x) are not keys.
shopt -s nullglob
qmd_files=("$MS_DIR"/*.qmd)
shopt -u nullglob
cite_keys_in_qmd=""
if [ "${#qmd_files[@]}" -gt 0 ]; then
  set +e
  cite_keys_in_qmd=$(uv run --project "$REPO_ROOT/tooling/python" $UV_LOCK \
    "$REPO_ROOT/ma-manuscript-quarto/scripts/citation_keys.py" "${qmd_files[@]}" 2>&1)
  cite_rc=$?
  set -e
  cite_keys_in_qmd=$(echo "$cite_keys_in_qmd" | grep -v UV_NATIVE_TLS || true)
  if [ "$cite_rc" -ne 0 ]; then
    fail "citation_keys.py could not read the QMD files (exit $cite_rc); citations were not checked"
    echo "$cite_keys_in_qmd" | sed 's/^/    /' | tail -5
    cite_keys_in_qmd=""
    ERRORS=$((ERRORS+1))
  fi
fi
cite_count_qmd=$(echo "$cite_keys_in_qmd" | grep -c . || true)

# Extract all bib entry keys (macOS-compatible)
bib_keys=""
if [ -f "$MS_DIR/references.bib" ]; then
  bib_keys=$(grep '^@' "$MS_DIR/references.bib" | sed 's/^@[a-zA-Z]*{//' | sed 's/,.*//' | grep -v '^$' | sort -u)
fi
bib_count=$(echo "$bib_keys" | grep -c . || true)

echo "  QMD files use $cite_count_qmd unique citation keys"
echo "  references.bib has $bib_count entries"
echo ""

# Check for missing bib entries (cited but not in bib)
missing_in_bib=""
if [ -n "$cite_keys_in_qmd" ]; then
  for key in $cite_keys_in_qmd; do
    if ! echo "$bib_keys" | grep -qxF -- "$key"; then
      missing_in_bib="$missing_in_bib $key"
    fi
  done
fi

if [ -n "$missing_in_bib" ]; then
  fail "Citations used in QMD but MISSING from references.bib:"
  for key in $missing_in_bib; do
    echo "    - @$key"
  done
  ERRORS=$((ERRORS+1))
else
  ok "All cited keys found in references.bib"
fi

# Check for unused bib entries (in bib but not cited)
unused_bib=""
if [ -n "$bib_keys" ]; then
  for key in $bib_keys; do
    if [ -z "$cite_keys_in_qmd" ] || ! echo "$cite_keys_in_qmd" | grep -qxF -- "$key"; then
      unused_bib="$unused_bib $key"
    fi
  done
fi

if [ -n "$unused_bib" ]; then
  unused_count=$(echo "$unused_bib" | wc -w | tr -d ' ')
  warn "$unused_count bib entries not cited in any QMD file:"
  for key in $unused_bib; do
    echo "    - @$key"
  done
else
  ok "All bib entries are cited"
fi
echo ""

# -------------------------------------------------------------------
# 3. Per-section word count
# -------------------------------------------------------------------
info "Step 4: Section and paragraph lengths vs published articles"

# length_lint.py compares each section, its paragraph count and median paragraph length, and the
# main text with counts measured from published articles (default: BMJ network meta-analyses).
# Set LENGTH_BENCHMARK to another JSON built with build_length_benchmark.py for other journals/designs.
LEN_SCRIPT="$REPO_ROOT/ma-manuscript-quarto/scripts/length_lint.py"
LEN_BENCH="${LENGTH_BENCHMARK:-$REPO_ROOT/ma-manuscript-quarto/references/length-benchmarks/bmj_nma.json}"
if [ -f "$LEN_SCRIPT" ] && [ -f "$LEN_BENCH" ]; then
  set +e
  len_output=$(cd "$REPO_ROOT" && uv run --project "$REPO_ROOT/tooling/python" $UV_LOCK "$LEN_SCRIPT" --dir "$MS_DIR" --benchmark "$LEN_BENCH" 2>&1)
  len_rc=$?
  set -e
  echo "$len_output" | grep -v UV_NATIVE_TLS
  if [ "$len_rc" -eq 0 ]; then
    ok "Lengths: within the published range (check any WARN rows)"
  elif [ "$len_rc" -ne 1 ]; then
    fail "Lengths: length_lint.py could not run (exit $len_rc); see the message above. This is not a length result"
    ERRORS=$((ERRORS+1))
  else
    fail "Lengths: a section or the main text is outside the published range by more than 10%"
    ERRORS=$((ERRORS+1))
  fi
else
  warn "length_lint.py or benchmark not found, skipping length check"
fi
echo ""

# -------------------------------------------------------------------
# 4. QMD Lint
# -------------------------------------------------------------------
info "Step 5: QMD lint check"

LINT_SCRIPT="$REPO_ROOT/ma-manuscript-quarto/scripts/lint_qmd.py"
if [ -f "$LINT_SCRIPT" ]; then
  lint_report="$PROJECT_ROOT/09_qa/qmd_lint.md"
  lint_flags="--dir $MS_DIR --out-md $lint_report"
  if $DO_FIX; then
    lint_flags="$lint_flags --fix"
    info "Auto-fixing lint issues..."
  fi
  # Run lint, capture output and exit code
  set +e
  lint_output=$(cd "$REPO_ROOT" && uv run --project "$REPO_ROOT/tooling/python" $UV_LOCK "$LINT_SCRIPT" $lint_flags 2>&1)
  lint_rc=$?
  set -e

  echo "$lint_output"
  # lint_qmd.py exits 0 clean, 1 warnings only, 2 errors. A run that stopped early (no files,
  # a crash, bad arguments) also exits 1 or 2 but never prints its "Scanned N files" summary:
  # that is not a lint result, and it blocks the build like an error does (#85).
  if ! grep -q '^Scanned [0-9][0-9]* files' <<< "$lint_output"; then
    fail "Lint: lint_qmd.py could not run (exit $lint_rc); see the message above. This is not a lint result"
    ERRORS=$((ERRORS+1))
  elif [ $lint_rc -eq 0 ]; then
    ok "Lint: all clean"
  elif [ $lint_rc -eq 1 ]; then
    warn "Lint: warnings found (non-blocking)"
  else
    fail "Lint: errors found (see $lint_report; --fix repairs the auto-fixable rules)"
    ERRORS=$((ERRORS+1))
  fi
  # These two rules break the PDF without failing the render, so they block the build:
  # L018 detached table caption (@tbl- renders as ?@tbl-), L019 figure + caption taller than the page.
  if [ -f "$lint_report" ] && grep -E '^\| [0-9]+ \| L01[89] \|' "$lint_report" >/dev/null; then
    fail "Lint: L018/L019 found (see $lint_report). Run with --fix for L018; scale the figure or shorten the caption for L019"
    grep -E '^\| [0-9]+ \| L01[89] \|' "$lint_report" | head -10
    ERRORS=$((ERRORS+1))
  fi
else
  warn "lint_qmd.py not found at $LINT_SCRIPT, skipping"
fi
echo ""

# -------------------------------------------------------------------
# 5. DOI verification
# -------------------------------------------------------------------
info "Step 6: DOI coverage check"

DOI_SCRIPT="$REPO_ROOT/ma-manuscript-quarto/scripts/verify_doi.py"
QA_DIR="$PROJECT_ROOT/09_qa"

if [ -f "$MS_DIR/references.bib" ] && [ "$bib_count" -gt 0 ]; then
  # Always show quick local count
  doi_count=$(grep -ci '^\s*doi\s*=' "$MS_DIR/references.bib" || true)
  echo "  $doi_count / $bib_count bib entries have DOI fields (local count)"

  if $DO_VERIFY_DOI && [ -f "$DOI_SCRIPT" ]; then
    # Full Crossref verification
    mkdir -p "$QA_DIR"
    doi_flags="--bib $MS_DIR/references.bib --out $QA_DIR/doi_verification_report.md"
    if $DO_PATCH_DOI; then
      doi_flags="$doi_flags --patch --min-confidence 85"
      info "Verifying DOIs via Crossref + auto-patching (>=85% confidence)..."
    else
      info "Verifying DOIs via Crossref API (~1s per entry)..."
    fi

    set +e
    doi_output=$(cd "$REPO_ROOT" && uv run --project "$REPO_ROOT/tooling/python" $UV_LOCK "$DOI_SCRIPT" $doi_flags 2>&1)
    doi_rc=$?
    set -e

    echo "$doi_output"
    echo ""
    if [ $doi_rc -eq 0 ]; then
      ok "DOI verification passed (>=90% coverage, all DOIs valid)"
    elif [ $doi_rc -eq 1 ]; then
      warn "DOI coverage below 90% — run with --patch-doi to auto-fix"
    else
      fail "Invalid DOIs found — check $QA_DIR/doi_verification_report.md"
      ERRORS=$((ERRORS+1))
    fi
    echo "  Report: $QA_DIR/doi_verification_report.md"
  else
    # Quick local check only
    pct=$((doi_count * 100 / bib_count))
    if [ "$pct" -ge 90 ]; then
      ok "DOI coverage: ${pct}% (local count, target: >=90%)"
    else
      warn "DOI coverage: ${pct}% (local count, target: >=90%)"
    fi
    if ! $DO_VERIFY_DOI; then
      echo "  Tip: use --verify-doi to check DOIs against Crossref API"
      echo "  Tip: use --patch-doi to auto-find and patch missing DOIs"
    fi
  fi
else
  warn "references.bib not found or empty"
fi
echo ""

# -------------------------------------------------------------------
# 6. Figure/table file checks
# -------------------------------------------------------------------
info "Step 7: Figure and table file check"

check_file() {
  local path="$1"
  local label="$2"
  if [ -f "$MS_DIR/$path" ]; then
    ok "$label: $path"
  else
    fail "$label: $path NOT FOUND"
    ERRORS=$((ERRORS+1))
  fi
}

# Check figures referenced in figures.qmd
if [ -f "$MS_DIR/figures.qmd" ]; then
  fig_refs=$(grep -o '(figures/[^)]*' "$MS_DIR/figures.qmd" | sed 's/^(//' || true)
  for ref in $fig_refs; do
    check_file "$ref" "Figure"
  done
fi

# Check table files referenced in tables.qmd
if [ -f "$MS_DIR/tables.qmd" ]; then
  tbl_refs=$(grep -o '(tables/[^)]*' "$MS_DIR/tables.qmd" | sed 's/^(//' || true)
  for ref in $tbl_refs; do
    check_file "$ref" "Table"
  done
fi
echo ""

# -------------------------------------------------------------------
# 7. Quarto render (only with --render or --all)
# -------------------------------------------------------------------
if $DO_RENDER; then
  info "Step 8: Quarto render"

  IFS=',' read -ra fmt_list <<< "$FORMATS"
  for fmt in "${fmt_list[@]}"; do
    fmt=$(echo "$fmt" | tr -d ' ')
    to="$fmt"
    # PDF: use the typst engine when the manuscript declares it (no LaTeX needed),
    # or when no LaTeX engine is installed.
    if [ "$fmt" = "pdf" ] && { grep -qE '^\s*typst:' "$MS_DIR/index.qmd" || ! command -v xelatex >/dev/null 2>&1; }; then
      to="typst"
    fi
    set +e
    render_output=$(cd "$MS_DIR" && quarto render index.qmd --to "$to" 2>&1)
    render_rc=$?
    set -e

    if [ "$render_rc" -ne 0 ] || grep -Eqi 'Could not fetch resource|Could not load include|Could not find (image|resource)|citation .*not found|unresolved (cite|cross)|Unable to resolve crossref' <<< "$render_output"; then
      fail "Render $fmt failed or emitted missing resource warnings"
      echo "$render_output" | tail -15
      ERRORS=$((ERRORS+1))
    elif [ ! -s "$MS_DIR/index.$fmt" ] && [ ! -s "$MS_DIR/_manuscript/index.$fmt" ]; then
      fail "Render $fmt did not produce the expected file"
      ERRORS=$((ERRORS+1))
    elif [ "$to" != "$fmt" ]; then
      ok "Rendered $fmt (via $to)"
    else
      ok "Rendered $fmt"
    fi

    # Unresolved cross-references: a label Pandoc never attached (e.g. a table caption line placed
    # after the footnote paragraph) renders as literal "?@tbl-x" without failing the render (#118).
    out_file="$MS_DIR/_manuscript/index.$fmt"
    [ -s "$out_file" ] || out_file="$MS_DIR/index.$fmt"
    if [ -s "$out_file" ]; then
      set +e
      xref_output=$(cd "$REPO_ROOT" && uv run --project "$REPO_ROOT/tooling/python" $UV_LOCK \
        ma-manuscript-quarto/scripts/rendered_crossrefs.py "$out_file" 2>&1)
      xref_rc=$?
      set -e
      if [ "$xref_rc" -eq 0 ]; then
        ok "No unresolved cross-references in $fmt"
      else
        fail "Unresolved cross-references in $fmt"
        echo "$xref_output"
        ERRORS=$((ERRORS+1))
      fi
    fi

    # PDF layout audit: a render that "succeeds" can still overprint long tables at the page
    # foot or push text off the page. Flagged pages are rasterised into 09_qa/pdf_layout/.
    if [ "$fmt" = "pdf" ]; then
      pdf_file="$MS_DIR/_manuscript/index.pdf"
      [ -s "$pdf_file" ] || pdf_file="$MS_DIR/index.pdf"
      if [ -s "$pdf_file" ]; then
        set +e
        audit_output=$(cd "$REPO_ROOT" && uv run --project "$REPO_ROOT/tooling/python" $UV_LOCK \
          ma-publication-quality/scripts/pdf_layout_audit.py --pdf "$pdf_file" \
          --png-dir "$PROJECT_ROOT/09_qa/pdf_layout" --json "$PROJECT_ROOT/09_qa/pdf_layout_audit.json" 2>&1)
        audit_rc=$?
        set -e
        echo "$audit_output"
        if [ "$audit_rc" -eq 0 ]; then
          ok "PDF layout audit passed"
        else
          fail "PDF layout audit failed: look at 09_qa/pdf_layout/, fix the source, re-render (loop until it passes)"
          ERRORS=$((ERRORS+1))
        fi
      fi
    fi
  done

  # List output files
  echo ""
  echo "  Output files:"
  shopt -s nullglob
  for f in "$MS_DIR"/_manuscript/index.* "$MS_DIR"/_manuscript/*.docx "$MS_DIR"/_manuscript/*.html "$MS_DIR"/_manuscript/*.pdf; do
    [ -f "$f" ] && echo "    $(basename "$f") ($(du -h "$f" | cut -f1 | tr -d ' '))"
  done
  shopt -u nullglob
  echo ""
else
  info "Step 8: Quarto render — SKIPPED (use --render or --all)"
  echo ""
fi

# -------------------------------------------------------------------
# Summary
# -------------------------------------------------------------------
echo "============================================"
if [ $ERRORS -eq 0 ]; then
  printf "${GREEN}  ALL CHECKS PASSED${NC}  (%s)\n" "$PROJECT_NAME"
else
  printf "${RED}  %d ERROR(S) FOUND${NC}  (%s)\n" "$ERRORS" "$PROJECT_NAME"
fi
echo "============================================"
echo ""
echo "Usage:"
echo "  bash ma-manuscript-quarto/scripts/build_manuscript.sh --project $PROJECT_NAME"
echo "  bash ma-manuscript-quarto/scripts/build_manuscript.sh --project $PROJECT_NAME --render"
echo "  bash ma-manuscript-quarto/scripts/build_manuscript.sh --project $PROJECT_NAME --verify-doi"
echo "  bash ma-manuscript-quarto/scripts/build_manuscript.sh --project $PROJECT_NAME --patch-doi"
echo "  bash ma-manuscript-quarto/scripts/build_manuscript.sh --project $PROJECT_NAME --all"
echo ""

if [ "$ERRORS" -eq 0 ] && [ "$DO_RENDER" = true ]; then
  render_digest=$(uv run --project "$REPO_ROOT/tooling/python" $UV_LOCK \
    "$REPO_ROOT/ma-end-to-end/scripts/hash_artifacts.py" --root "$PROJECT_ROOT" --render-digest)
  uv run --project "$REPO_ROOT/tooling/python" $UV_LOCK python - \
    "$PROJECT_ROOT/09_qa/render_validation.json" "$render_digest" "$FORMATS" "$(quarto --version)" <<'RENDER_RECORD'
import json
import sys
from pathlib import Path

path, digest, formats, version = sys.argv[1:]
receipt = {"sha256": digest, "formats": [fmt.strip() for fmt in formats.split(",")], "quarto": version}
output = Path(path)
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(json.dumps(receipt, indent=2) + "\n")
RENDER_RECORD
fi
exit $ERRORS
