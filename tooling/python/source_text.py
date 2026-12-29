#!/usr/bin/env python3
"""The source text one LLM step sends, and a record of what was left out.

`assess_rob2.py`, `extract_arms_llm.py` and `llm_extract_cli.py` used to send the
first 14 PDF pages / 40,000 characters (8,000 in `llm_extract_cli.py`) and wrote
nothing about it. A trial report longer than that was judged on its opening
pages: "allocation concealment not reported" from a text that stopped before the
methods supplement, an arm table that never reached the model.

Now the whole document is read and sent up to `MA_LLM_SOURCE_CHARS` characters
(default 150,000; a pipeline setting chosen to hold a full trial report with its
tables, lower it for a model with a small context window). When a source is
longer, the model is told where the text stops and the caller gets a note to
write on the output row.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

DEFAULT_SOURCE_CHARS = 150_000
CUT_PREFIX = "SOURCE CUT"


def source_chars() -> int:
    raw = (os.environ.get("MA_LLM_SOURCE_CHARS") or "").strip()
    if not raw:
        return DEFAULT_SOURCE_CHARS
    if not raw.isdecimal() or int(raw) < 1:
        raise SystemExit(f"MA_LLM_SOURCE_CHARS must be a positive whole number, got {raw!r}")
    return int(raw)


def cut(text: str, limit: int | None = None) -> tuple[str, str]:
    """(text to send, note). The note is empty when the whole text is sent."""
    limit = source_chars() if limit is None else limit
    if len(text) <= limit:
        return text, ""
    note = (f"{CUT_PREFIX}: only the first {limit:,} of {len(text):,} characters were sent to the model; "
            "anything after that was not seen (raise MA_LLM_SOURCE_CHARS and rerun, or check by hand)")
    marker = (f"\n\n[THE SOURCE TEXT STOPS HERE: {limit:,} of {len(text):,} characters shown. The rest of the "
              "document was not provided; do not treat what may be in it as not reported.]")
    return text[:limit] + marker, note


def pdf_text(pdff: Path, limit: int | None = None) -> tuple[str, str, str]:
    """(text, problem, note). A PDF on disk that cannot be read is a problem to report, not a missing full text."""
    try:
        from extract_pdf_text import extract_text_from_pdf
        res = extract_text_from_pdf(pdff) or {}
    except Exception as e:  # noqa: BLE001 - the reason goes into the output row
        return "", f"{type(e).__name__}: {e}", ""
    if res.get("error"):
        return "", str(res["error"]), ""
    text = res.get("text") or ""
    if not text.strip():
        return "", "no text layer (a scanned image?)", ""
    sent, note = cut(text, limit)
    return sent, "", note


def xml_text(p: Path, drop: str = "ref-list|back", limit: int | None = None) -> tuple[str, str]:
    """(text, note) from a JATS full-text XML without the elements named in `drop`."""
    raw = p.read_text(encoding="utf-8", errors="replace")
    raw = re.sub(rf"<({drop})\b.*?</\1>", " ", raw, flags=re.S | re.I)
    return cut(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw)), limit)
