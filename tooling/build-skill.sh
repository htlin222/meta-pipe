#!/usr/bin/env bash
# Package the whole pipeline as one Claude skill: dist/meta-pipe.skill
#
# A .skill is a zip whose single top-level folder holds SKILL.md.
# Only git-tracked files go in, so local data, .env and caches never ship.
#
# Usage: tooling/build-skill.sh [version]   (default: git describe)

set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

NAME="meta-pipe"
VERSION="${1:-$(git describe --tags --always --dirty)}"
OUT="dist"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
ROOT="$STAGE/$NAME"
mkdir -p "$ROOT" "$OUT"

# What ships: pipeline modules, shared tooling, setup, and one worked example.
INCLUDE=(
  ma-*/
  tooling/python/ tooling/scripts/ tooling/setup/ tooling/projects/
  projects/ici-breast-cancer/
  CLAUDE.md AGENTS.md README.md LICENSE CITATION.cff CHANGELOG.md
  ENVIRONMENT_QUICK_START.md GETTING_STARTED.md
  setup.sh verify_environment.sh .env.example
)

git ls-files -z -- "${INCLUDE[@]}" \
  | grep -zv -E '(^|/)(__pycache__|\.venv|renv/library)/' \
  | while IFS= read -r -d '' f; do
      [[ -e "$f" ]] || continue
      mkdir -p "$ROOT/$(dirname "$f")"
      cp -P "$f" "$ROOT/$f"
    done

# Extra user-facing skill that lives under .claude/
cp -r .claude/skills/brainstorm-topic "$ROOT/brainstorm-topic"

# Entry point + version stamp
cp tooling/skill/SKILL.md "$ROOT/SKILL.md"
printf '%s\n' "$VERSION" > "$ROOT/VERSION"

# --- validate ---------------------------------------------------------------
fail() { echo "build-skill: $*" >&2; exit 1; }
head -1 "$ROOT/SKILL.md" | grep -qx -- '---' || fail "SKILL.md lacks frontmatter"
grep -qE '^name: [a-z0-9-]+$' "$ROOT/SKILL.md" || fail "SKILL.md name invalid"
desc=$(sed -n 's/^description: //p' "$ROOT/SKILL.md")
[[ -n "$desc" && ${#desc} -le 1024 ]] || fail "description empty or > 1024 chars"
for m in ma-*/; do
  [[ -f "$ROOT/${m}SKILL.md" || -f "$ROOT/${m}README.md" ]] || fail "module ${m} has no SKILL.md or README.md"
  [[ -f "$ROOT/${m}SKILL.md" ]] || echo "::warning::${m} has no SKILL.md (README.md only)"
done
if find "$ROOT" -name '.env' -o -name '*.pem' -o -name 'settings.local.json' | grep -q .; then
  fail "secret-like file in bundle"
fi

# --- pack -------------------------------------------------------------------
rm -f "$OUT/$NAME.skill"
( cd "$STAGE" && zip -qrX "$OLDPWD/$OUT/$NAME.skill" "$NAME" )
( cd "$OUT" && sha256sum "$NAME.skill" > "$NAME.skill.sha256" )

echo "Built $OUT/$NAME.skill ($VERSION): $(find "$ROOT" -type f | wc -l) files, $(du -h "$OUT/$NAME.skill" | cut -f1)"
