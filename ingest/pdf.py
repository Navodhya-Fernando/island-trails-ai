"""PDF reading.

TODO(Abhimani): minimal placeholder. Improve on feature/ingest-pdf (e.g. skip empty
pages, join hyphenated words, drop headers/footers). Keep the signature:
extract_pdf(path) -> list[{"section": "page N", "text": str}].
"""

from pathlib import Path

from pypdf import PdfReader


def extract_pdf(path: Path) -> list[dict]:
    reader = PdfReader(str(path))
    sections = []
    for i, page in enumerate(reader.pages, 1):
        text = (page.extract_text() or "").strip()
        if len(text) >= 40:
            sections.append({"section": f"page {i}", "text": text})
    return sections
