"""Tests for ui/components.py (pure HTML helpers, no Gradio needed)."""

from ui import components as c


def test_place_id_from_chunk():
    assert c.place_id_from_chunk("CEN-01-wikipedia-003") == "CEN-01"
    assert c.place_id_from_chunk("mock") == "mock"


def test_sources_are_numbered_and_escaped():
    sources = [{"n": 1, "chunk_id": "CEN-01-wikipedia-001", "place_name": "Temple",
                "title": "Temple <b>", "section": "History",
                "source_url": "https://en.wikipedia.org/wiki/Temple_of_the_Tooth"}]
    html = c.sources_html(sources)
    assert 'class="it-num">1<' in html
    assert "Temple &lt;b&gt;" in html and "<b>" not in html
    assert "History, en.wikipedia.org" in html


def test_empty_sources_and_tools():
    assert "After you ask a question" in c.sources_html([])
    assert "Tools used" not in c.sources_html([])
    html = c.sources_html([], [{"name": "route", "arguments": {"a": 1},
                                "result_summary": "3 stops"}])
    assert "Tools used" in html and "3 stops" in html


def test_header_badge_only_in_mock_mode():
    assert "Demo answers" in c.header_html(True)
    assert "Demo answers" not in c.header_html(False)
