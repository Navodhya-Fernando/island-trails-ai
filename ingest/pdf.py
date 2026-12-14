"""PDF reading: one section per useful page.

Steps for every PDF:
1. read the text of each page (a page that fails to read is skipped, not fatal);
2. drop running headers and footers: a line in the top or bottom lines of a page that
   repeats on many pages (page numbers are ignored when comparing), and bare page
   numbers like "12", "Page 12" or "- 12 -";
3. join words split by a hyphen at a line end ("tour-\\nism" -> "tourism") and lines
   that continue the same sentence;
4. skip pages with almost no text (covers, blank pages, image-only pages).

Signature used by ingest/extract.py (do not change):
    extract_pdf(path) -> list[{"section": "page N", "text": str}]
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

MIN_PAGE_CHARS = 40     # pages with less text than this are skipped
EDGE_LINES = 3          # how many lines at the top and bottom can be header/footer
REPEAT_SHARE = 0.5      # a line on at least this share of pages is a header/footer
REPEAT_MIN_PAGES = 3    # ... and on at least this many pages

_PAGE_NUMBER = re.compile(r"^(?:page\s*)?[-–|]?\s*\d{1,4}\s*[-–|]?(?:\s*(?:of|/)\s*\d{1,4})?$", re.IGNORECASE)
_HYPHEN_BREAK = re.compile(r"(\w)-\n(?=[a-z])")


def _line_key(line: str) -> str:
    """Compare header/footer lines with page numbers and spacing ignored."""
    return re.sub(r"\d+", "#", " ".join(line.lower().split()))


def _edge_size(lines: list[str]) -> int:
    """Lines at each end that may be header/footer (fewer on short pages, so text survives)."""
    return max(1, min(EDGE_LINES, len(lines) // 3))


def _edge_keys(lines: list[str]) -> set[str]:
    k = _edge_size(lines)
    return {_line_key(line) for line in lines[:k] + lines[-k:] if line.strip()}


def _join_lines(lines: list[str]) -> str:
    """Join a page's lines: fix hyphen breaks and continue sentences that wrap."""
    text = _HYPHEN_BREAK.sub(r"\1", "\n".join(lines))
    out: list[str] = []
    for line in text.split("\n"):
        line = " ".join(line.split())
        if not line:
            continue
        # A line that starts in lower case continues the sentence on the line before.
        if out and line[0].islower() and not out[-1].endswith((".", "!", "?", ":")):
            out[-1] += " " + line
        else:
            out.append(line)
    return "\n".join(out)


def clean_pages(pages: list[str]) -> list[dict]:
    """Turn raw page texts (page 1 first) into sections, without headers, footers or empty pages."""
    page_lines = [[ln for ln in (p or "").splitlines() if ln.strip()] for p in pages]
    counts: Counter = Counter()
    for lines in page_lines:
        counts.update(_edge_keys(lines))
    n_pages = sum(1 for lines in page_lines if lines)
    repeated = {
        key for key, c in counts.items()
        if c >= REPEAT_MIN_PAGES and c >= REPEAT_SHARE * n_pages
    }

    sections = []
    for number, lines in enumerate(page_lines, 1):
        kept = []
        k = _edge_size(lines)
        for i, line in enumerate(lines):
            at_edge = i < k or i >= len(lines) - k
            if at_edge and (_line_key(line) in repeated or _PAGE_NUMBER.match(line.strip())):
                continue
            kept.append(line)
        text = _join_lines(kept)
        if len(text) >= MIN_PAGE_CHARS:
            sections.append({"section": f"page {number}", "text": text})
    return sections


def extract_pdf(path: Path) -> list[dict]:
    from pypdf import PdfReader  # imported here so the helpers above work without pypdf

    reader = PdfReader(str(path))
    pages = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:  # noqa: BLE001 - one broken page must not stop the whole PDF
            pages.append("")
    return clean_pages(pages)
