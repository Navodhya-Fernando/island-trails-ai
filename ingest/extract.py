"""Turn raw downloads (MediaWiki JSON, HTML pages, PDFs) into documents with titled sections.

A document is a dict:
    {place_id, place_name, province, source_type, source_url, title, format,
     date_downloaded, sections: [{"section": str, "text": str}, ...]}
Chunking happens later (ingest/chunk.py).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from bs4 import BeautifulSoup, Tag

from ingest import pdf as pdf_reader

ROOT = Path(__file__).resolve().parents[1]

# Wikipedia/Wikivoyage sections that are not useful for answering travel questions
SKIP_SECTIONS = {
    "references", "external links", "see also", "notes", "further reading", "bibliography",
    "sources", "gallery", "citations", "footnotes", "literature", "works cited", "go next",
    "contents",
}
# Page parts that are never content
NOISE_SELECTORS = [
    "script", "style", "noscript", "sup.reference", ".mw-editsection", ".reference", ".reflist",
    ".navbox", ".vertical-navbox", ".hatnote", ".metadata", ".mw-empty-elt", ".noprint", "figure",
    ".thumb", ".gallery", "table", "nav", "header", "footer", "aside", "form", "iframe",
    ".sidebar", ".menu", ".breadcrumb", ".cookie", "#cookie", ".share", ".social",
    "#toc", ".toc", "#vector-toc", ".vector-toc",
]
MIN_SECTION_CHARS = 40


def _strip_noise(soup: BeautifulSoup | Tag) -> None:
    for sel in NOISE_SELECTORS:
        for el in soup.select(sel):
            el.decompose()


_SPACE_BEFORE = re.compile(r"\s+([,.;:!?%)\]])")
_SPACE_AFTER = re.compile(r"([(\[])\s+")


def _text(el: Tag) -> str:
    """Visible text of an element. Links are joined with spaces by get_text, so remove the
    stray space this leaves before punctuation ("Kandy , Sri Lanka" -> "Kandy, Sri Lanka")."""
    text = " ".join(el.get_text(" ", strip=True).split())
    return _SPACE_AFTER.sub(r"\1", _SPACE_BEFORE.sub(r"\1", text))


def sections_from_html(html: str, intro_name: str = "Introduction") -> list[dict]:
    """Walk headings and paragraphs in page order and group text under the latest heading.

    h2 starts a new section; h3/h4 become "H2 > H3". Lists and paragraphs are kept;
    navigation, tables, references and edit links are removed first.
    """
    soup = BeautifulSoup(html, "html.parser")
    _strip_noise(soup)
    root = soup.select_one("main, article, #content, .mw-parser-output, [role=main]") or soup.body or soup

    sections: list[dict] = []
    current_h2, current_sub = intro_name, ""
    buffer: list[str] = []
    skipping = False

    def flush() -> None:
        text = "\n".join(buffer).strip()
        if len(text) >= MIN_SECTION_CHARS and not skipping:
            name = f"{current_h2} > {current_sub}" if current_sub else current_h2
            sections.append({"section": name, "text": text})
        buffer.clear()

    for el in root.find_all(["h1", "h2", "h3", "h4", "p", "li", "dd"]):
        if el.name in ("h1", "h2", "h3", "h4"):
            heading = _text(el)
            if not heading:
                continue
            flush()
            if el.name in ("h1", "h2"):
                if el.name == "h1" and not sections and not buffer:
                    continue  # the page title, not a section
                current_h2, current_sub = heading, ""
                skipping = heading.strip().lower() in SKIP_SECTIONS
            else:
                current_sub = heading
            continue
        if el.find_parent("li") and el.name in ("li", "p", "dd"):
            continue  # nested inside a list item: already included in its parent's text
        text = _text(el)
        if text:
            buffer.append(text)
    flush()
    return sections


def _page_title(html: str, fallback: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.find("h1")
    if h1 and _text(h1):
        return _text(h1)[:200]
    if soup.title and soup.title.string:
        return " ".join(soup.title.string.split())[:200]
    return fallback


# This destination uses a city-wide Wikivoyage page rather than a dedicated attraction page.
_RICHMOND_HEADINGS = {"richmond castle", "richmond castle (kalutara)"}
_RICHMOND_LEAD = re.compile(r"^(?:\d+[.)]?\s+)?(?:the\s+)?richmond castle\b", re.IGNORECASE)
_RICHMOND_CONTINUATION = re.compile(
    r"^(?:the\s+(?:castle|mansion|estate|property|building)\b|it\b|its\b)",
    re.IGNORECASE,
)


def filter_richmond_castle_sections(sections: list[dict]) -> list[dict]:
    """Keep dedicated castle sections and contiguous castle listings on the mixed city page."""
    filtered = []
    for section in sections:
        paragraphs = [p.strip() for p in section["text"].splitlines() if p.strip()]
        headings = {part.strip().casefold() for part in section["section"].split(" > ")}
        if headings & _RICHMOND_HEADINGS:
            relevant = paragraphs
        else:
            relevant = []
            in_castle = False
            for paragraph in paragraphs:
                if _RICHMOND_LEAD.match(paragraph):
                    in_castle = True
                elif not (in_castle and _RICHMOND_CONTINUATION.match(paragraph)):
                    # A different listing ends the context. An incidental mention is not enough.
                    in_castle = False
                if in_castle:
                    relevant.append(paragraph)
        if relevant:
            filtered.append({**section, "text": "\n".join(relevant)})
    return filtered


def extract(fetch_result: dict) -> dict | None:
    """Build one document from one manifest entry. Returns None if nothing useful was found."""
    if fetch_result.get("status") != "ok":
        return None
    path = ROOT / fetch_result["path"]
    fmt = fetch_result["format"]
    doc = {
        "place_id": fetch_result["place_id"],
        "place_name": fetch_result["place_name"],
        "province": fetch_result["province"],
        "source_type": fetch_result["source_type"],
        "source_url": fetch_result["url"],
        "date_downloaded": fetch_result["date_downloaded"],
    }
    if fmt == "wiki-json":
        data = json.loads(path.read_text(encoding="utf-8"))["parse"]
        title = BeautifulSoup(data.get("displaytitle", data.get("title", "")), "html.parser").get_text()
        sections = sections_from_html(data["text"])
        if fetch_result["place_id"] == "WST-05" and fetch_result["source_type"] == "wikivoyage":
            sections = filter_richmond_castle_sections(sections)
        doc.update(title=title, format="html", sections=sections)
    elif fmt == "html":
        html = path.read_text(encoding="utf-8", errors="ignore")
        sections = sections_from_html(html, intro_name="Overview")
        if sum(len(s["text"]) for s in sections) < 200:   # unusual layout: fall back to trafilatura
            try:
                import trafilatura
                text = trafilatura.extract(html) or ""
            except ImportError:
                text = ""
            sections = [{"section": "Overview", "text": text}] if len(text) >= 200 else sections
        doc.update(title=_page_title(html, fetch_result["place_name"]), format="html", sections=sections)
    elif fmt == "pdf":
        doc.update(title=fetch_result["place_name"] or path.stem, format="pdf",
                   sections=pdf_reader.extract_pdf(path))
    else:
        return None
    return doc if doc["sections"] else None
