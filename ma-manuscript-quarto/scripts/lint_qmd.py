#!/usr/bin/env python3
"""Lint and format QMD/MD files for Quarto manuscript best practices."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Lint rule definitions
# ---------------------------------------------------------------------------

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"
SEVERITY_STYLE = "style"

RULES = {
    "L001": ("Cross-ref label uses underscores instead of hyphens", SEVERITY_ERROR),
    "L002": ("Cross-ref label has uppercase characters", SEVERITY_ERROR),
    "L003": ("Figure without #fig- label", SEVERITY_WARNING),
    "L004": ("Table caption without #tbl- label", SEVERITY_WARNING),
    "L005": (
        "Citation uses footnote superscript numbers instead of [@key]",
        SEVERITY_WARNING,
    ),
    "L006": ("\\newpage instead of {{< pagebreak >}}", SEVERITY_WARNING),
    "L007": ("Bare URL not wrapped in <url> or markdown link", SEVERITY_WARNING),
    "L008": ("Trailing whitespace", SEVERITY_STYLE),
    "L009": ("No blank line before heading", SEVERITY_STYLE),
    "L010": ("Inconsistent heading hierarchy (skipped level)", SEVERITY_WARNING),
    "L011": ("Missing YAML frontmatter in .qmd file", SEVERITY_ERROR),
    "L012": ("Bibliography file referenced but not found", SEVERITY_ERROR),
    "L013": ("Include file referenced but not found", SEVERITY_ERROR),
    "L014": ("Figure file referenced but not found", SEVERITY_WARNING),
    "L015": ("Double blank lines", SEVERITY_STYLE),
    "L016": ("No blank line before list (Pandoc merges it into the paragraph)", SEVERITY_WARNING),
    "L017": ("Typst format lets long tables overflow the page (no breakable rule for table floats)", SEVERITY_ERROR),
    "L019": ("Figure plus caption taller than the page text height (caption tail gets cut off in the PDF)", SEVERITY_ERROR),
    "L018": ("Table caption {#tbl-} not attached to its table (renders every @tbl- reference as ?@tbl-)", SEVERITY_ERROR),
}

# Fixable rules
FIXABLE = {"L006", "L008", "L009", "L015", "L016", "L017", "L018"}

# A Pandoc table caption that carries a cross-reference label: ": Caption {#tbl-x}" / "Table: ...".
RE_LABELLED_CAPTION = re.compile(r"^\s*(?:Table)?:\s+\S.*\{#tbl-[^}]*\}")


def _is_table_line(line: str) -> bool:
    stripped = line.strip()
    return bool(stripped) and (stripped.startswith("|") or stripped.startswith("+"))


# Page geometry for L019. Read from the manuscript's index.qmd (typst/pdf format: papersize, margin,
# fontsize) when present; --text-height/--text-width override it.
PAGE: dict = {"text_height_in": None, "text_width_in": None, "font_pt": None}
PAPER_IN = {"a4": (8.27, 11.69), "us-letter": (8.5, 11.0), "letter": (8.5, 11.0), "a5": (5.83, 8.27),
            "us-legal": (8.5, 14.0), "legal": (8.5, 14.0)}
# Calibrated on a rendered Typst manuscript (A4, 10.5 pt body): captions set at ~0.85 x body size,
# ~0.42 em per character, 1.3 em line pitch, ~0.1 in between figure and caption; Typst lets the last
# caption line reach slightly into the bottom margin, hence the tolerance. L019 flags clear overflows.
CAPTION_SCALE = 0.85
CHAR_EM = 0.42
LINE_EM = 1.3
FIGURE_GAP_IN = 0.1
FIT_TOLERANCE_IN = 0.4
RE_ATTR_LENGTH = r"(\d+(?:\.\d+)?)\s*(in|cm|mm|pt|px|%)"
UNIT_IN = {"in": 1.0, "cm": 1 / 2.54, "mm": 1 / 25.4, "pt": 1 / 72, "px": 1 / 96}


def _yaml_length(value) -> float | None:
    m = re.fullmatch(RE_ATTR_LENGTH, str(value).strip()) if value is not None else None
    return float(m.group(1)) * UNIT_IN[m.group(2)] if m and m.group(2) != "%" else None


def page_geometry(base_dir: Path) -> dict:
    """Text block (inches) and caption font size from index.qmd, overridden by PAGE values."""
    paper, margin_x, margin_y, font_pt = "us-letter", 1.0, 1.0, 11.0
    index = base_dir / "index.qmd"
    try:
        import yaml

        text = index.read_text(encoding="utf-8") if index.is_file() else ""
        front = yaml.safe_load(text.split("---", 2)[1]) if text.startswith("---") else {}
        formats = (front or {}).get("format") or {}
        block = next((formats[k] for k in ("typst", "pdf") if isinstance(formats, dict) and isinstance(formats.get(k), dict)), {})
        settings = {**(front or {}), **block}
        paper = str(settings.get("papersize", paper)).lower()
        margin = settings.get("margin", settings.get("geometry"))
        if isinstance(margin, dict):
            margin_x = _yaml_length(margin.get("x", margin.get("left"))) or margin_x
            margin_y = _yaml_length(margin.get("y", margin.get("top"))) or margin_y
        elif _yaml_length(margin):
            margin_x = margin_y = _yaml_length(margin)
        font_pt = (_yaml_length(settings.get("fontsize")) or font_pt / 72) * 72
    except Exception:
        pass
    width, height = PAPER_IN.get(paper, PAPER_IN["us-letter"])
    return {
        "text_width_in": PAGE["text_width_in"] or width - 2 * margin_x,
        "text_height_in": PAGE["text_height_in"] or height - 2 * margin_y,
        "font_pt": PAGE["font_pt"] or font_pt,
    }


def _length_in(attrs: str, key: str, reference_in: float) -> float | None:
    m = re.search(rf"(?<![\w-]){key}\s*=\s*[\"']?{RE_ATTR_LENGTH}", attrs)
    if not m:
        return None
    value, unit = float(m.group(1)), m.group(2)
    return reference_in * value / 100 if unit == "%" else value * UNIT_IN[unit]


def _image_aspect(path: Path) -> float | None:
    """height / width of a raster image, or None if it cannot be read."""
    try:
        from PIL import Image

        with Image.open(path) as image:
            width, height = image.size
        return height / width if width else None
    except Exception:
        return None


def figure_page_fit(caption: str, target: str, attrs: str, base_dir: Path,
                    geometry: dict | None = None) -> tuple[float, float] | None:
    """(figure height, figure + caption height) in inches, when the figure height can be estimated (#119)."""
    geometry = geometry or page_geometry(base_dir)
    width_in = geometry["text_width_in"]
    height = _length_in(attrs, "height", geometry["text_height_in"])
    if height is None:
        width = _length_in(attrs, "width", width_in) or width_in
        aspect = _image_aspect((base_dir / target.split()[0]).resolve())
        if aspect is None:
            return None
        height = min(width, width_in) * aspect
    caption_text = re.sub(r"\[@[^\]]*\]|@\S+|[*_`]", "", caption)
    caption_pt = geometry["font_pt"] * CAPTION_SCALE
    chars_per_line = max(20, int(width_in * 72 / (caption_pt * CHAR_EM)))
    lines = max(1, -(-len(caption_text) // chars_per_line))
    return height, height + FIGURE_GAP_IN + lines * caption_pt * LINE_EM / 72


def detached_table_captions(lines: list[str]) -> list[tuple[int, int | None]]:
    """(caption line index, index of the last line of the table it belongs to, or None).

    Pandoc attaches a caption only when it sits directly before or after the table (blank
    lines allowed). A caption written after the table's footnote paragraph is parsed as a
    plain paragraph: the label is never defined and every @tbl- reference renders as ?@tbl-
    (#118).
    """
    found = []
    in_code = False
    code_lines = set()
    for i, line in enumerate(lines):
        if line.startswith("```"):
            in_code = not in_code
            code_lines.add(i)
        elif in_code:
            code_lines.add(i)
    for i, line in enumerate(lines):
        if i in code_lines or not RE_LABELLED_CAPTION.match(line):
            continue
        before = next((j for j in range(i - 1, -1, -1) if lines[j].strip()), None)
        after = next((j for j in range(i + 1, len(lines)) if lines[j].strip()), None)
        if (before is not None and _is_table_line(lines[before])) or (after is not None and _is_table_line(lines[after])):
            continue
        # Walk back over the paragraph(s) in between to the table the caption was meant for.
        table_end = None
        j = before
        while j is not None and j >= 0:
            text = lines[j]
            if _is_table_line(text):
                table_end = j
                break
            if text.lstrip().startswith("#") or RE_LABELLED_CAPTION.match(text) or j in code_lines:
                break
            j -= 1
        found.append((i, table_end))
    return found


def fix_detached_table_captions(text: str) -> tuple[int, str]:
    """Move each detached caption line to directly after its table (L018)."""
    lines = text.split("\n")
    moves = [(cap, end) for cap, end in detached_table_captions(lines) if end is not None]
    for cap, end in sorted(moves, reverse=True):
        caption = lines.pop(cap)
        if cap < len(lines) and cap > 0 and not lines[cap].strip() and not lines[cap - 1].strip():
            lines.pop(cap)  # drop the blank line the caption leaves behind
        lines[end + 1:end + 1] = ["", caption]
    return len(moves), "\n".join(lines)

# Quarto writes captioned tables as `#figure(..., kind: "quarto-float-tbl")`. Typst figures do
# not break across pages, so a long table piles its overflow rows on top of each other at the
# foot of the page. These rules (also in assets/quarto/index.qmd) let it break and keep cells ragged.
TYPST_TABLE_RULES = (
    '#show figure.where(kind: "quarto-float-tbl"): set block(breakable: true)',
    "#show table: set par(justify: false)",
)
RE_TYPST_KEY = re.compile(r"^(\s*)typst:\s*$")


def _typst_block(yaml_lines: list[str]) -> tuple[int, int, str] | None:
    """(start, end, child indent) of the `typst:` format block inside YAML lines, if any."""
    for i, line in enumerate(yaml_lines):
        m = RE_TYPST_KEY.match(line)
        if not m:
            continue
        indent = len(m.group(1))
        end, child, seen_child = len(yaml_lines), " " * (indent + 2), False
        for j in range(i + 1, len(yaml_lines)):
            stripped = yaml_lines[j].strip()
            if not stripped:
                continue
            cur = len(yaml_lines[j]) - len(yaml_lines[j].lstrip())
            if cur <= indent:
                end = j
                break
            if not seen_child:
                child, seen_child = " " * cur, True
        return i, end, child
    return None


def typst_table_rule_missing(yaml_text: str) -> bool:
    lines = yaml_text.split("\n")
    block = _typst_block(lines)
    if block is None:
        return bool(re.search(r"^\s*format:\s*typst\s*$", yaml_text, re.M))
    body = "\n".join(lines[block[0]:block[1]])
    return "quarto-float-tbl" not in body or "breakable: true" not in body


def fix_typst_table_rules(text: str) -> tuple[int, str]:
    """Insert TYPST_TABLE_RULES as include-in-header of the typst block (only when it has none)."""
    lines = text.split("\n")
    if not lines or not RE_YAML_FENCE.match(lines[0]):
        return 0, text
    try:
        close = next(i for i in range(1, len(lines)) if RE_YAML_FENCE.match(lines[i]))
    except StopIteration:
        return 0, text
    yaml_lines = lines[1:close]
    block = _typst_block(yaml_lines)
    if block is None or not typst_table_rule_missing("\n".join(yaml_lines)):
        return 0, text
    start, end, child = block
    if any(l.strip().startswith("include-in-header:") for l in yaml_lines[start:end]):
        return 0, text  # existing header include: user merges by hand (L017 stays reported)
    insert = [f"{child}include-in-header:", f"{child}  text: |"] + [f"{child}    {r}" for r in TYPST_TABLE_RULES]
    at = 1 + start + 1
    return 1, "\n".join(lines[:at] + insert + lines[at:])

# Regex patterns
RE_CROSSREF_LABEL = re.compile(r"\{#(fig-|tbl-|sec-|eq-|lst-|thm-|lem-|def-)([^}]+)\}")
RE_FIGURE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
RE_TABLE_CAPTION = re.compile(r"^:\s+(.+?)(?:\s+\{[^}]*\})?\s*$")
RE_TABLE_LABEL = re.compile(r"\{[^}]*#tbl-[^}]*\}")
RE_FOOTNOTE_SUPERSCRIPT = re.compile(r"[\u00b9\u00b2\u00b3\u2074-\u2079\u2070\u2071]+")
# Exponents, not footnotes: a superscript straight after a one/two-letter symbol or a unit
# (tau², I², R², chi², cm², m²) is a statistic or unit and is not flagged by L005.
RE_EXPONENT_BASE = re.compile(r"(?:(?<![A-Za-z\u0370-\u03ff])[A-Za-z\u0370-\u03ff]{1,2}|cm|mm|kg|mg)$")
RE_NEWPAGE = re.compile(r"\\newpage\b")
RE_BARE_URL = re.compile(r"(?<![(<\[\"'])(?:https?://[^\s)>\]\"']+)(?![)>\]\"'])")
RE_HEADING = re.compile(r"^(#{1,6})\s")
RE_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+\S")


def _list_needs_blank(line: str, prev: str) -> bool:
    """True when a list item directly follows a plain paragraph line."""
    if not RE_LIST_ITEM.match(line) or not prev.strip():
        return False
    if RE_LIST_ITEM.match(prev) or prev[:1] in (" ", "\t"):
        return False  # inside a list or a continuation line
    return not prev.lstrip().startswith(("|", ":::", "#", "---", ">", "```"))
RE_YAML_FENCE = re.compile(r"^---\s*$")
RE_INCLUDE = re.compile(r"\{\{<\s*include\s+(\S+)\s*>\}\}")
RE_BIB_KEY = re.compile(r"^bibliography:\s*(.+)$", re.MULTILINE)


# ---------------------------------------------------------------------------
# Diagnostic type
# ---------------------------------------------------------------------------


class Diagnostic:
    __slots__ = ("rule", "line", "col", "message", "severity")

    def __init__(self, rule: str, line: int, message: str, severity: str, col: int = 0):
        self.rule = rule
        self.line = line
        self.col = col
        self.message = message
        self.severity = severity

    def __repr__(self) -> str:
        return f"L{self.line}:{self.col} [{self.rule}] {self.message}"


# ---------------------------------------------------------------------------
# Lint checks
# ---------------------------------------------------------------------------


def lint_file(path: Path) -> list[Diagnostic]:
    """Run all lint checks on a single file."""
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    diagnostics: list[Diagnostic] = []

    is_qmd = path.suffix == ".qmd"
    base_dir = path.parent

    # Track state
    in_yaml = False
    yaml_started = False
    yaml_ended = False
    yaml_content = ""
    prev_heading_level = 0
    in_code_block = False
    geometry: dict | None = None

    for i, line in enumerate(lines):
        lineno = i + 1

        # Track fenced code blocks
        if line.startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue

        # Track YAML frontmatter
        if i == 0 and RE_YAML_FENCE.match(line):
            in_yaml = True
            yaml_started = True
            continue
        if in_yaml:
            if RE_YAML_FENCE.match(line):
                in_yaml = False
                yaml_ended = True
            else:
                yaml_content += line + "\n"
            continue

        # L001: Cross-ref labels with underscores
        for m in RE_CROSSREF_LABEL.finditer(line):
            label_body = m.group(2)
            if "_" in label_body:
                diagnostics.append(
                    Diagnostic(
                        "L001",
                        lineno,
                        f"Label '#{m.group(1)}{label_body}' uses underscores; use hyphens",
                        SEVERITY_ERROR,
                        m.start(),
                    )
                )

        # L002: Cross-ref labels with uppercase
        for m in RE_CROSSREF_LABEL.finditer(line):
            label_body = m.group(2)
            if label_body != label_body.lower():
                diagnostics.append(
                    Diagnostic(
                        "L002",
                        lineno,
                        f"Label '#{m.group(1)}{label_body}' has uppercase; use lowercase only",
                        SEVERITY_ERROR,
                        m.start(),
                    )
                )

        # L003: Figure without #fig- label
        for m in RE_FIGURE.finditer(line):
            rest = line[m.end() :]
            # an image with empty alt text is deliberately uncaptioned (e.g. a supplementary
            # figure captioned by a bold paragraph above it), so it needs no #fig- label
            if m.group(1).strip() and not re.match(r"\s*\{[^}]*#fig-", rest):
                diagnostics.append(
                    Diagnostic(
                        "L003",
                        lineno,
                        f"Figure '{m.group(2)}' missing {{#fig-label}}",
                        SEVERITY_WARNING,
                        m.start(),
                    )
                )

        # L019: figure + caption taller than the page can hold
        for m in RE_FIGURE.finditer(line):
            geometry = geometry or page_geometry(base_dir)
            attrs_match = re.match(r"\s*\{([^}]*)\}", line[m.end():])
            fit = figure_page_fit(m.group(1), m.group(2), attrs_match.group(1) if attrs_match else "", base_dir,
                                  geometry)
            if fit and fit[1] > geometry["text_height_in"] + FIT_TOLERANCE_IN:
                room = geometry["text_height_in"] - (fit[1] - fit[0])
                diagnostics.append(
                    Diagnostic(
                        "L019",
                        lineno,
                        f"Figure '{m.group(2)}' is ~{fit[0]:.1f} in tall and with its caption needs "
                        f"~{fit[1]:.1f} in, more than the {geometry['text_height_in']:.1f} in text height: the caption "
                        f"tail is cut off in the PDF. Set height={max(room, 1):.1f}in (or less) in its "
                        "{...} attributes, or shorten the caption, then check the rendered page",
                        SEVERITY_ERROR,
                        m.start(),
                    )
                )

        # L004: Table caption without #tbl- label
        if RE_TABLE_CAPTION.match(line) and not RE_TABLE_LABEL.search(line):
            # Only flag lines that look like standalone table captions
            # (start with ": " and previous lines had table content)
            if i > 0 and ("|" in lines[i - 1] or "+" in lines[i - 1]):
                diagnostics.append(
                    Diagnostic(
                        "L004",
                        lineno,
                        "Table caption missing {#tbl-label}",
                        SEVERITY_WARNING,
                    )
                )

        # L005: Footnote superscript numbers
        for m in RE_FOOTNOTE_SUPERSCRIPT.finditer(line):
            if RE_EXPONENT_BASE.search(line[: m.start()]):
                continue
            diagnostics.append(
                Diagnostic(
                    "L005",
                    lineno,
                    f"Superscript number '{m.group()}' -- use [@citation-key] instead",
                    SEVERITY_WARNING,
                    m.start(),
                )
            )

        # L006: \newpage
        for m in RE_NEWPAGE.finditer(line):
            diagnostics.append(
                Diagnostic(
                    "L006",
                    lineno,
                    "Use {{< pagebreak >}} instead of \\newpage",
                    SEVERITY_WARNING,
                    m.start(),
                )
            )

        # L007: Bare URL
        for m in RE_BARE_URL.finditer(line):
            url = m.group()
            # Skip URLs inside include shortcodes and YAML
            if "{{<" in line or line.strip().startswith("#"):
                continue
            diagnostics.append(
                Diagnostic(
                    "L007",
                    lineno,
                    f"Bare URL: wrap in <{url}> or [text]({url})",
                    SEVERITY_WARNING,
                    m.start(),
                )
            )

        # L008: Trailing whitespace
        if line != line.rstrip():
            diagnostics.append(
                Diagnostic(
                    "L008",
                    lineno,
                    "Trailing whitespace",
                    SEVERITY_STYLE,
                    len(line.rstrip()),
                )
            )

        # L009: No blank line before heading
        heading_match = RE_HEADING.match(line)
        if heading_match and i > 0 and lines[i - 1].strip() != "":
            # Allow headings at line 1 or after YAML fence
            if not (i > 0 and RE_YAML_FENCE.match(lines[i - 1])):
                diagnostics.append(
                    Diagnostic(
                        "L009",
                        lineno,
                        "Add a blank line before heading",
                        SEVERITY_STYLE,
                    )
                )

        # L016: List item directly after a paragraph line
        if i > 0 and _list_needs_blank(line, lines[i - 1]):
            diagnostics.append(
                Diagnostic(
                    "L016",
                    lineno,
                    "Add a blank line before the list; otherwise it renders as running text",
                    SEVERITY_WARNING,
                )
            )

        # L010: Skipped heading level
        if heading_match:
            level = len(heading_match.group(1))
            if prev_heading_level > 0 and level > prev_heading_level + 1:
                diagnostics.append(
                    Diagnostic(
                        "L010",
                        lineno,
                        f"Heading jumps from h{prev_heading_level} to h{level}",
                        SEVERITY_WARNING,
                    )
                )
            prev_heading_level = level

        # L013: Include file not found
        for m in RE_INCLUDE.finditer(line):
            inc_path = base_dir / m.group(1)
            if not inc_path.exists():
                diagnostics.append(
                    Diagnostic(
                        "L013",
                        lineno,
                        f"Include file not found: {m.group(1)}",
                        SEVERITY_ERROR,
                        m.start(),
                    )
                )

        # L014: Figure file not found
        for m in RE_FIGURE.finditer(line):
            fig_path = base_dir / m.group(2)
            if not fig_path.exists() and not m.group(2).startswith("http"):
                diagnostics.append(
                    Diagnostic(
                        "L014",
                        lineno,
                        f"Figure file not found: {m.group(2)}",
                        SEVERITY_WARNING,
                        m.start(),
                    )
                )

        # L015: Double blank lines
        if i > 0 and line.strip() == "" and lines[i - 1].strip() == "":
            # Only flag the second blank line
            if i > 1 and lines[i - 2].strip() != "":
                pass  # First double is OK to flag once
            diagnostics.append(
                Diagnostic(
                    "L015",
                    lineno,
                    "Consecutive blank lines; collapse to single",
                    SEVERITY_STYLE,
                )
            )

    # L011: Missing YAML frontmatter in .qmd
    # Skip section include files (00_abstract.qmd, 01_introduction.qmd, etc.)
    is_section_include = bool(re.match(r"^\d{2}_", path.name)) or any(
        re.search(r"\{\{<\s*include\s+" + re.escape(path.name) + r"\s*>\}\}", q.read_text(encoding="utf-8", errors="ignore"))
        for q in path.parent.glob("*.qmd")
        if q != path
    )
    if is_qmd and not yaml_started and not is_section_include:
        diagnostics.append(
            Diagnostic(
                "L011",
                1,
                "QMD file missing YAML frontmatter (---)",
                SEVERITY_ERROR,
            )
        )

    # L018: labelled table caption that Pandoc will not attach to its table
    for cap, end in detached_table_captions(lines):
        where = f"; its table ends on line {end + 1} (run with --fix to move it there)" if end is not None else ""
        diagnostics.append(
            Diagnostic(
                "L018",
                cap + 1,
                "Table caption is separated from its table by other text, so Pandoc never attaches "
                "the {#tbl-} label and every @tbl- reference renders as '?@tbl-'. Put the caption line "
                "directly after the table, then the footnote paragraph" + where,
                SEVERITY_ERROR,
            )
        )

    # L017: Typst output whose table floats cannot break across pages
    if yaml_content and typst_table_rule_missing(yaml_content):
        diagnostics.append(
            Diagnostic(
                "L017",
                1,
                "typst format has no `#show figure.where(kind: \"quarto-float-tbl\"): set block(breakable: true)`; "
                "long tables will overprint at the page foot (run with --fix, or copy include-in-header "
                "from ma-manuscript-quarto/assets/quarto/index.qmd)",
                SEVERITY_ERROR,
            )
        )

    # L012: Bibliography file not found
    if yaml_content:
        bib_match = RE_BIB_KEY.search(yaml_content)
        if bib_match:
            bib_val = bib_match.group(1).strip().strip('"').strip("'")
            bib_path = base_dir / bib_val
            if not bib_path.exists():
                diagnostics.append(
                    Diagnostic(
                        "L012",
                        1,
                        f"Bibliography file not found: {bib_val}",
                        SEVERITY_ERROR,
                    )
                )

    return diagnostics


# ---------------------------------------------------------------------------
# Auto-fix
# ---------------------------------------------------------------------------


def fix_file(path: Path) -> tuple[int, str]:
    """Apply auto-fixes and return (fix_count, fixed_text)."""
    caption_fixes, text = fix_detached_table_captions(path.read_text(encoding="utf-8"))
    lines = text.split("\n")
    fixed_lines: list[str] = []
    fixes = caption_fixes
    in_code_block = False
    in_yaml = False
    yaml_started = False

    for i, line in enumerate(lines):
        # Track fenced code blocks
        if line.startswith("```"):
            in_code_block = not in_code_block
            fixed_lines.append(line)
            continue
        if in_code_block:
            fixed_lines.append(line)
            continue

        # Track YAML frontmatter
        if i == 0 and RE_YAML_FENCE.match(line):
            in_yaml = True
            yaml_started = True
            fixed_lines.append(line)
            continue
        if in_yaml:
            if RE_YAML_FENCE.match(line):
                in_yaml = False
            fixed_lines.append(line)
            continue

        original = line

        # L006: \newpage -> {{< pagebreak >}}
        if RE_NEWPAGE.search(line):
            line = RE_NEWPAGE.sub("{{< pagebreak >}}", line)

        # L008: Trailing whitespace
        line = line.rstrip()

        # L009: No blank line before heading
        if RE_HEADING.match(line) and fixed_lines and fixed_lines[-1].strip() != "":
            fixed_lines.append("")
            fixes += 1

        # L016: No blank line before list
        if fixed_lines and _list_needs_blank(line, fixed_lines[-1]):
            fixed_lines.append("")
            fixes += 1

        # L015: Double blank lines
        if line.strip() == "" and fixed_lines and fixed_lines[-1].strip() == "":
            if original != line:
                fixes += 1
            continue

        if original != line:
            fixes += 1

        fixed_lines.append(line)

    typst_fixes, fixed_text = fix_typst_table_rules("\n".join(fixed_lines))
    return fixes + typst_fixes, fixed_text


# ---------------------------------------------------------------------------
# Report generation
# ---------------------------------------------------------------------------


def format_report(results: dict[Path, list[Diagnostic]]) -> str:
    """Generate a markdown lint report."""
    lines = ["# QMD Lint Report", ""]

    total_errors = 0
    total_warnings = 0
    total_style = 0

    for path, diags in sorted(results.items()):
        if not diags:
            continue
        lines.append(f"## `{path}`")
        lines.append("")
        lines.append("| Line | Rule | Severity | Message |")
        lines.append("|-----:|------|----------|---------|")
        for d in sorted(diags, key=lambda x: x.line):
            fix_hint = " (fixable)" if d.rule in FIXABLE else ""
            lines.append(
                f"| {d.line} | {d.rule} | {d.severity}{fix_hint} | {d.message} |"
            )
            if d.severity == SEVERITY_ERROR:
                total_errors += 1
            elif d.severity == SEVERITY_WARNING:
                total_warnings += 1
            else:
                total_style += 1
        lines.append("")

    # Summary
    total = total_errors + total_warnings + total_style
    lines.insert(
        2,
        f"**{total} issues**: {total_errors} errors, {total_warnings} warnings, {total_style} style",
    )
    lines.insert(3, "")

    if total == 0:
        lines.insert(2, "All files clean.")
        lines.insert(3, "")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Lint and format QMD/MD manuscript files",
    )
    parser.add_argument(
        "--dir",
        required=True,
        help="Directory containing .qmd/.md files to lint",
    )
    parser.add_argument(
        "--fix",
        action="store_true",
        default=False,
        help="Auto-fix fixable issues (L006, L008, L009, L015, L016, L017, L018)",
    )
    parser.add_argument(
        "--out-md",
        help="Write markdown report to this path",
    )
    parser.add_argument("--text-height", type=float, default=None,
                        help="Text height in inches for the figure page-fit rule L019 "
                             "(default: from index.qmd papersize and margin, else US Letter with 1 in margins)")
    parser.add_argument("--text-width", type=float, default=None, help="Text width in inches for L019 (default: as above)")
    args = parser.parse_args()
    PAGE.update(text_height_in=args.text_height, text_width_in=args.text_width)

    target = Path(args.dir)
    if not target.is_dir():
        raise SystemExit(f"Not a directory: {target}")

    files = sorted(
        p
        for p in target.rglob("*")
        if p.suffix in (".qmd", ".md") and not p.name.startswith("_")
    )

    if not files:
        raise SystemExit(f"No .qmd/.md files found in {target}")

    results: dict[Path, list[Diagnostic]] = {}
    total_fixes = 0

    for path in files:
        diags = lint_file(path)
        results[path] = diags

        if args.fix:
            fix_count, fixed_text = fix_file(path)
            if fix_count > 0:
                path.write_text(fixed_text, encoding="utf-8")
                total_fixes += fix_count
                print(f"  Fixed {fix_count} issues in {path}")
                # Re-lint after fixing
                results[path] = lint_file(path)

    report = format_report(results)

    if args.out_md:
        out_path = Path(args.out_md)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report, encoding="utf-8")
        print(f"Report written to {out_path}")

    # Print summary
    has_errors = False
    has_warnings = False
    for diags in results.values():
        for d in diags:
            if d.severity == SEVERITY_ERROR:
                has_errors = True
            elif d.severity == SEVERITY_WARNING:
                has_warnings = True

    total_issues = sum(len(d) for d in results.values())
    print(f"Scanned {len(files)} files, found {total_issues} issues")
    if total_fixes:
        print(f"Auto-fixed {total_fixes} issues")

    if has_errors:
        sys.exit(2)
    elif has_warnings:
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
