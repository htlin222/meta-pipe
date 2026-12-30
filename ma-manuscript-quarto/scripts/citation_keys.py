#!/usr/bin/env python3
"""Print the citation keys used in Quarto/Markdown files, one per line (sorted, unique).

Keys are read the way Pandoc reads them: ``@`` followed by a key that starts with a letter,
digit or ``_`` and may contain single internal punctuation characters, or ``@{any key}``.
Whatever follows the key is not part of it, so ``[@Page2021, p. 3]``, ``[see @Page2021; -@Moher2009]``
and an in-text ``@Page2021 [p. 3]`` all give the plain keys. Quarto cross-references
(``@fig-forest``, ``@tbl-sof``...) are not citations and are left out, as are code, HTML comments
and link targets.

Usage:
    uv run ma-manuscript-quarto/scripts/citation_keys.py --follow-includes 07_manuscript/*.qmd
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

# Pandoc citation syntax: not directly after a word character (an e-mail address is not a citation).
KEY_RE = re.compile(r"(?<![\w@\\])@(?:\{([^{}\n]+)\}|(\w(?:[:.#$%&\-+?<>~/]?\w)*))")
CROSSREF_RE = re.compile(
    r"(?:fig|tbl|sec|eq|lst|thm|lem|cor|prp|cnj|def|exm|exr|sol|rem|alg|tip|nte|wrn|imp|cau|suppfig|supptbl)-"
)
NOT_PROSE_RE = re.compile(
    r"^(```|~~~).*?^\1[^\n]*$"  # fenced code block
    r"|<!--.*?-->"  # HTML comment
    r"|`[^`\n]*`"  # inline code
    r"|\]\([^)\n]*\)"  # link or image target
    r"|<[a-z][a-z0-9+.-]*:[^>\s]*>",  # <https://...> or <mailto:...>
    re.S | re.M,
)


def citation_keys(text: str) -> set[str]:
    prose = NOT_PROSE_RE.sub(" ", text)
    keys = {braced or plain for braced, plain in KEY_RE.findall(prose)}
    return {key for key in keys if not CROSSREF_RE.match(key)}


INCLUDE_RE = re.compile(r"^[ \t]*\{\{<\s*include\s+(\S+)\s*>\}\}[ \t]*$", re.M)


def included_files(path: Path, seen: set[Path] | None = None) -> list[Path]:
    """Files that ``path`` pulls in with ``{{< include file >}}``, at any depth.

    The scaffold's Methods and Results include ``_generated/*.md``, the paragraphs the analysis
    scripts write. They are rendered as part of the manuscript, so a key cited only there must be
    in the bibliography too. A path is relative to the including file; a leading ``/`` is the
    manuscript directory (the Quarto project root).
    """
    seen = {path.resolve()} if seen is None else seen
    found: list[Path] = []
    text = NOT_PROSE_RE.sub(" ", path.read_text(encoding="utf-8"))
    for name in INCLUDE_RE.findall(text):
        target = (path.parent / name.lstrip("/")) if name.startswith("/") else (path.parent / name)
        if not target.is_file():
            raise SystemExit(f"{path}: includes {name}, which does not exist")
        if target.resolve() in seen:
            continue
        seen.add(target.resolve())
        found.append(target)
        found.extend(included_files(target, seen))
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("files", nargs="+", type=Path, help="Quarto or Markdown files")
    parser.add_argument("--follow-includes", action="store_true",
                        help="also read every file pulled in with {{< include ... >}}")
    args = parser.parse_args()
    files = list(args.files)
    if args.follow_includes:
        seen = {path.resolve() for path in files}
        for path in args.files:
            files.extend(included_files(path, seen))
    keys: set[str] = set()
    for path in files:
        keys |= citation_keys(path.read_text(encoding="utf-8"))
    for key in sorted(keys):
        print(key)


if __name__ == "__main__":
    main()
