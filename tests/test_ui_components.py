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
    assert "find that in my notes" in guide.answered(refused=True)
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
