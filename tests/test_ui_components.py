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
    assert "Tools used" not in html and "3 stops" not in html


def test_header_badge_only_in_mock_mode():
    assert "Demo answers" in c.header_html(True)
    assert "Demo answers" not in c.header_html(False)


def test_every_province_has_a_wallpaper_and_colours():
    from app.schemas import PROVINCES
    from ui.regions import REGIONS, region_css, wall_html

    for code in [p for p in PROVINCES if p != "GEN"] + ["ALL"]:
        assert code in REGIONS
        html = wall_html(code)
        assert f'data-region="{code}"' in html and "<svg" in html
    assert wall_html("nonsense").count('data-region="ALL"') == 1
    assert region_css().count(":has(.it-wall") == len(REGIONS)


def test_guide_poses_and_messages():
    from ui import guide

    for pose in guide.POSES:
        assert (guide.GUIDE_DIR / f"{pose}.webp").exists()
    assert 'data-pose="waving"' in guide.welcome()
    assert 'data-pose="phone"' in guide.thinking() and "it-dots" in guide.thinking()
    assert 'data-pose="pointing"' in guide.answered(refused=False)
    assert "more specific travel question" in guide.answered(refused=True)
    assert 'data-pose="waving"' in guide.guide_html("nonsense", "hi")
    assert "&lt;b&gt;" in guide.guide_html("phone", "<b>")
    assert "வணக்கம்" in guide.region_message("NTH")


def test_regional_outfit_overrides_default(tmp_path):
    from ui import guide

    (tmp_path / "waving.webp").write_bytes(b"default")
    (tmp_path / "NTH").mkdir()
    (tmp_path / "NTH" / "waving.webp").write_bytes(b"north")
    css = guide.guide_css(tmp_path)
    assert css.count("background-image") == 2
    assert 'data-region="NTH"' in css


def test_answer_photo_block_has_credit_and_is_stripped_again():
    from ui import photos as ph

    store = {"CEN-05": {"name": "Sigiriya", "url": "https://upload.wikimedia.org/s.jpg",
                        "page": "https://commons.wikimedia.org/wiki/File:S.jpg",
                        "author": "Wrobell", "licence": "CC BY-SA 3.0"},
             "CEN-06": {"name": "Dambulla", "url": "https://upload.wikimedia.org/d.jpg",
                        "page": "", "author": "A (b)", "licence": ""}}
    one = ph.photo_block(["CEN-05", "CEN-05"], store)
    assert one.startswith("![Sigiriya](https://upload.wikimedia.org/s.jpg)")
    assert "*Photo: Sigiriya by [Wrobell](https://commons.wikimedia.org/wiki/File:S.jpg)" in one
    assert "CC BY-SA 3.0, via Wikimedia Commons*" in one
    two = ph.photo_block(["CEN-05", "CEN-06", "XXX-01"], store)
    assert two.count("![") == 2 and "*Photos:" in two and "Dambulla by A b" in two
    assert ph.photo_block(["XXX-01"], store) == ""
    answer = "Sigiriya is a rock fortress [1]."
    assert ph.strip_photos(one + answer) == answer
    assert ph.strip_photos(two + answer) == answer
    assert ph.strip_photos(answer) == answer
    assert ph.place_id_of("CEN-05-wikipedia-001") == "CEN-05"
    brackets = dict(store["CEN-05"], page="https://commons.wikimedia.org/wiki/File:S_(1).jpg")
    assert "File:S_%281%29.jpg)" in ph.photo_block(["X"], {"X": brackets})


def test_source_card_shows_place_thumbnail(monkeypatch):
    from ui import components, photos

    monkeypatch.setattr(photos, "load_photos", lambda: {"CEN-05": {
        "name": "Sigiriya", "url": "https://upload.wikimedia.org/s.jpg", "page": "",
        "author": "Wrobell", "licence": "CC BY-SA 3.0"}})
    html = components.sources_html([{"n": 1, "chunk_id": "CEN-05-wikipedia-001",
                                     "title": "Sigiriya", "section": "Intro",
                                     "source_url": "https://en.wikipedia.org/wiki/Sigiriya"}])
    assert "it-thumb" in html and "upload.wikimedia.org/s.jpg" in html and "Wrobell" in html


def test_photo_shown_only_the_first_time(monkeypatch):
    from ui import photos as ph

    store = {"CEN-05": {"name": "Sigiriya", "url": "https://upload.wikimedia.org/s_(1).jpg",
                        "page": "", "author": "W", "licence": "CC0"}}
    monkeypatch.setattr(ph, "load_photos", lambda: store)
    sources = [{"chunk_id": "CEN-05-wikipedia-001"}]
    first = ph.answer_photo(sources, [])
    assert first.startswith("![Sigiriya]")
    history = [{"role": "user", "content": "What is special about Sigiriya?"},
               {"role": "assistant", "content": first + "Sigiriya is a rock [1]."}]
    assert ph.answer_photo(sources, history) == ""
    route = {"stops": [{"place_id": "START"}, {"place_id": "CEN-05"}]}
    assert ph.route_photos(route, history) == ""
    assert ph.route_photos(route, []).startswith("![Sigiriya]")

def test_clean_history_excludes_failed_exchange():
    from ui.app import ERROR_PREFIX, clean_history

    history = [
        {"role": "user", "content": "Tell me about Sigiriya"},
        {"role": "assistant", "content": "Sigiriya is a rock fortress."},
        {"role": "user", "content": "Where is Galle?"},
        {"role": "assistant", "content": ERROR_PREFIX + "Backend unavailable."},
    ]

    result = clean_history(history)

    assert result == history[:2]
    assert len(history) == 4

def test_source_download_date():
    sources = [{
        "n": 1,
        "title": "Sigiriya",
        "section": "History",
        "source_url": "https://example.com/sigiriya",
        "date_downloaded": "2026-12-12",
    }]

    assert "Downloaded: 2026-12-12" in c.sources_html(sources)


def test_response_time():
    assert "Response time: 0.85 s" in c.sources_html(
        [], latency_ms=850
    )


def test_response_time_missing():
    assert "Response time:" not in c.sources_html([])


def test_clickable_citations():
    sources = [{
        "n": 1,
        "source_url": "https://example.com/sigiriya",
    }]

    result = c.link_citations("Ancient fortress. [1]", sources)

    assert "[[1]](<https://example.com/sigiriya>)" in result


def test_grouped_citations():
    sources = [
        {"n": 1, "source_url": "https://example.com/one"},
        {"n": 2, "source_url": "https://example.com/two"},
    ]

    result = c.link_citations("Ancient fortress. [1, 2]", sources)

    assert "[[1]](<https://example.com/one>)" in result
    assert "[[2]](<https://example.com/two>)" in result


def test_unknown_citation():
    assert c.link_citations("Unknown source. [9]", []) == (
        "Unknown source. [9]"
    )


def test_unsafe_citation_url():
    sources = [{"n": 1, "source_url": "javascript:alert(1)"}]

    assert c.link_citations("Source. [1]", sources) == "Source. [1]"


def test_restore_plain_citations():
    answer = "Ancient fortress. [1]"
    sources = [{"n": 1, "source_url": "https://example.com"}]

    linked = c.link_citations(answer, sources)

    assert c.unlink_citations(linked) == answer


def test_shared_directory_does_not_show_misattributed_photo(monkeypatch):
    from ui import photos

    monkeypatch.setattr(photos, "load_photos", lambda: {"NCP-02": {
        "name": "Ruwanwelisaya", "url": "https://example.com/stupa.jpg",
        "page": "", "author": "A", "licence": "CC0"}})
    source = {"n": 1, "chunk_id": "NCP-02-official-098", "title": "Buddhist Places",
              "section": "Yapahuwa", "source_url": "https://www.srilanka.travel/buddhist-places/attractions"}
    assert photos.answer_photo([source]) == ""
    assert "it-thumb" not in c.sources_html([source])


def test_adjacent_citations_are_linked():
    sources = [
        {"n": 1, "source_url": "https://example.com/one"},
        {"n": 2, "source_url": "https://example.com/two"},
    ]
    result = c.link_citations("Ancient fortress [1][2].", sources)
    assert "[[1]](<https://example.com/one>)" in result
    assert "[[2]](<https://example.com/two>)" in result
