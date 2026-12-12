"""Tests for ingest/extract.py using small saved pages (no internet needed)."""

import json
from pathlib import Path

from ingest.extract import sections_from_html

FIX = Path(__file__).parent / "fixtures"


def _wiki_sections():
    html = json.loads((FIX / "wiki_sigiriya.json").read_text())["parse"]["text"]
    return sections_from_html(html)


def test_wikipedia_sections_keep_headings_in_order():
    names = [s["section"] for s in _wiki_sections()]
    assert names == ["Introduction", "History", "History > Kashyapa's palace", "Visiting"]


def test_wikipedia_noise_is_removed():
    text = " ".join(s["text"] for s in _wiki_sections())
    for noise in ["[1]", "Navigation box", "Should be skipped", "Matale District</td>"]:
        assert noise not in text
    assert text.count("Lion Gate") == 1  # nested list items are not duplicated


def test_official_page_drops_menus_cookies_and_footer():
    html = (FIX / "official_page.html").read_text()
    sections = sections_from_html(html, intro_name="Overview")
    text = " ".join(s["text"] for s in sections)
    assert [s["section"] for s in sections] == ["Overview", "Ticket information", "Facilities"]
    assert "cookies" not in text and "Copyright" not in text and "Contact" not in text
