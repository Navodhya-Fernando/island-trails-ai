"""Tests for ingest/extract.py using small saved pages (no internet needed)."""

import json
from pathlib import Path

from ingest.extract import filter_richmond_castle_sections, sections_from_html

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


def test_no_space_before_punctuation():
    from bs4 import BeautifulSoup

    from ingest.extract import _text
    p = BeautifulSoup("<p>Temple in <a>Kandy</a> , Sri Lanka ( <a>Sinhala</a> ) .</p>", "html.parser").p
    assert _text(p) == "Temple in Kandy, Sri Lanka (Sinhala)."


def test_javascript_shell_is_detected():
    from ingest.fetch import MIN_VISIBLE_CHARS, visible_chars
    shell = b"<html><head><script>var app = 1;</script></head><body><div id='root'></div>Loading</body></html>"
    assert visible_chars(shell) < MIN_VISIBLE_CHARS
    assert visible_chars((FIX / "official_page.html").read_bytes()) >= MIN_VISIBLE_CHARS

def test_richmond_castle_content_relevance():
    sections = sections_from_html(
        """
        <html>
        <body>
            <h1>Kalutara</h1>
            <h2>See</h2>
            <p>Kalutara Vihara is a famous Buddhist temple in Kalutara.</p>
            <p>Richmond Castle is a two-storey mansion, built in 1896, at Palatota.</p>
            <p>Calido Beach is a popular beach among tourists.</p>
        </body>
        </html>
        """
    )

    filtered = filter_richmond_castle_sections(sections)
    text = " ".join(section["text"] for section in filtered)

    assert "Richmond Castle" in text
    assert "Kalutara Vihara" not in text
    assert "Calido Beach" not in text