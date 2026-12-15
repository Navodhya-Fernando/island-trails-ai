"""Tests for ui/components.py (pure HTML helpers, no Gradio needed)."""

import json

from ui import components as c


def test_place_id_from_chunk():
    assert c.place_id_from_chunk("CEN-01-wikipedia-003") == "CEN-01"
    assert c.place_id_from_chunk("mock") == "mock"


def test_missing_or_broken_images_file_means_no_photos(tmp_path):
    assert c.load_images(tmp_path / "nope.json") == {"hero": [], "places": {}}
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert c.load_images(bad) == {"hero": [], "places": {}}


def test_load_images_reads_file(tmp_path):
    path = tmp_path / "images.json"
    path.write_text(json.dumps({"hero": [{"url": "u"}], "places": {"CEN-01": {}}}),
                    encoding="utf-8")
    assert c.load_images(path)["places"] == {"CEN-01": {}}


def test_source_cards_are_numbered_escaped_and_use_place_photo():
    sources = [{"n": 1, "chunk_id": "CEN-01-wikipedia-001", "place_name": "Temple <b>",
                "title": "Temple of the Tooth", "section": "History",
                "source_url": "https://en.wikipedia.org/wiki/Temple_of_the_Tooth"}]
    places = {"CEN-01": {"thumb": "https://upload.wikimedia.org/t.jpg",
                         "author": "A", "licence": "CC BY-SA 4.0"}}
    html = c.sources_html(sources, places)
    assert 'class="it-num">1<' in html
    assert "Temple &lt;b&gt;" in html and "<b>" not in html
    assert "upload.wikimedia.org/t.jpg" in html
    assert "en.wikipedia.org ↗" in html


def test_source_card_without_photo_shows_initials():
    html = c.sources_html([{"n": 2, "chunk_id": "x", "place_name": "Galle Fort",
                            "title": "t", "section": "s", "source_url": "https://a.lk"}])
    assert "it-thumb-blank" in html and ">GF<" in html


def test_empty_states():
    assert "Sources for each answer" in c.sources_html([])
    assert "No tools" in c.tool_calls_html([])
    assert c.credits_html([]) == ""


def test_slideshow_has_one_credited_slide_per_photo():
    hero = [{"url": "https://x/1.jpg", "place": "Sigiriya", "author": "Me",
             "licence": "CC BY 2.0", "page": "https://commons.wikimedia.org/wiki/File:1"},
            {"url": "https://x/2.jpg", "place": "Ella", "author": "You",
             "licence": "CC0", "page": "https://commons.wikimedia.org/wiki/File:2"}]
    html = c.slideshow_html(hero)
    assert html.count('class="it-slide"') == 2
    assert "Photo:" in html and "CC BY 2.0" in html
    assert "animation-delay:8s" in html
    assert "@keyframes itFade" in c.slideshow_css(2)
    assert "animation:none" in c.slideshow_css(1)
