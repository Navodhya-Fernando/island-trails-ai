"""Tests for ui/components.py (pure HTML helpers, no Gradio needed)."""

from ui import components as c


def test_place_id_from_chunk():
    assert c.place_id_from_chunk("CEN-01-wikipedia-003") == "CEN-01"
    assert c.place_id_from_chunk("mock") == "mock"


def test_source_cards_are_numbered_and_escaped():
    sources = [{"n": 1, "chunk_id": "CEN-01-wikipedia-001", "place_name": "Temple <b>",
                "title": "Temple of the Tooth", "section": "History",
                "source_url": "https://en.wikipedia.org/wiki/Temple_of_the_Tooth"}]
    html = c.sources_html(sources)
    assert 'class="it-num">1<' in html
    assert "Temple &lt;b&gt;" in html and "<b>" not in html
    assert "en.wikipedia.org ↗" in html


def test_empty_states():
    assert "Sources for each answer" in c.sources_html([])
    assert "No tools" in c.tool_calls_html([])
    assert "it-backdrop" in c.backdrop_html()
