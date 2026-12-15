"""HTML pieces for the Island Trails screen.

Kept free of Gradio imports so they can be unit-tested on their own.
Photos come from ui/assets/images.json, written by `python -m ui.fetch_images`.
Every photo is from Wikimedia Commons and is shown with its author and licence.
"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path
from urllib.parse import urlparse

ASSETS = Path(__file__).with_name("assets")
IMAGES_FILE = ASSETS / "images.json"
SLIDE_SECONDS = 8

LOGO_SVG = """<svg class="it-logo" viewBox="0 0 48 48" aria-hidden="true">
  <defs>
    <linearGradient id="itLogoBg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#0f766e"/><stop offset="1" stop-color="#064e3b"/>
    </linearGradient>
  </defs>
  <rect width="48" height="48" rx="14" fill="url(#itLogoBg)"/>
  <circle cx="24" cy="21" r="7.5" fill="#fbbf24"/>
  <path d="M8 30c4-3 8-3 12 0s8 3 12 0 8-3 8-3" fill="none" stroke="#ecfeff"
        stroke-width="2.6" stroke-linecap="round"/>
  <path d="M8 36.5c4-3 8-3 12 0s8 3 12 0 8-3 8-3" fill="none" stroke="#5eead4"
        stroke-width="2.6" stroke-linecap="round"/>
</svg>"""

# Line-art skyline: rock fortress, stupa, palms and the sea. Drawn by hand.
SKYLINE_SVG = """<svg class="it-skyline" viewBox="0 0 1200 120" preserveAspectRatio="none"
     aria-hidden="true">
  <path d="M0 104 L150 104 C170 104 176 60 196 56 L262 52 C280 52 284 104 304 104
           L470 104 M470 104 C470 78 492 62 520 62 C548 62 570 78 570 104 M514 62
           L520 30 L526 62 M500 44 L540 44 M570 104 L760 104 M790 104 C792 76 786 52
           774 34 M774 34 C760 30 748 36 740 44 M774 34 C786 24 800 24 810 30 M774 34
           C770 22 760 16 748 16 M774 34 C788 36 796 44 800 54 M860 104 C861 84 858 66
           850 52 M850 52 C840 48 830 52 824 58 M850 52 C860 44 872 46 878 52
           M850 52 C846 42 838 38 830 38 M880 104 L1200 104"
        fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"
        stroke-linejoin="round"/>
  <path d="M900 114 C930 108 960 108 990 114 S1050 120 1080 114 1140 108 1200 114
           M0 114 C40 108 80 108 120 114" fill="none" stroke="currentColor"
        stroke-width="2" stroke-linecap="round" opacity=".6"/>
</svg>"""


def load_images(path: Path = IMAGES_FILE) -> dict:
    """Read the photo list. A missing or broken file means 'no photos'."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"hero": [], "places": {}}
    return {"hero": list(data.get("hero", [])), "places": dict(data.get("places", {}))}


def place_id_from_chunk(chunk_id: str) -> str:
    """'CEN-01-wikipedia-003' -> 'CEN-01'."""
    parts = chunk_id.split("-")
    return "-".join(parts[:2]) if len(parts) >= 2 else chunk_id


def _credit(photo: dict) -> str:
    author = escape(photo.get("author") or "Unknown author")
    licence = escape(photo.get("licence") or "see source")
    page = escape(photo.get("page") or "#", quote=True)
    return (f'Photo: <a href="{page}" target="_blank" rel="noopener">{author}</a>'
            f" · {licence} · Wikimedia Commons")


def slideshow_html(hero: list[dict]) -> str:
    """Full-screen background of crossfading photos, each with its own credit."""
    slides = []
    for i, photo in enumerate(hero):
        url = escape(photo["url"], quote=True)
        place = escape(photo.get("place", ""))
        slides.append(
            f'<figure class="it-slide" style="animation-delay:{i * SLIDE_SECONDS}s">'
            f'<div class="it-slide-img" style="background-image:url(\'{url}\');'
            f'animation-delay:{i * SLIDE_SECONDS}s"></div>'
            f'<figcaption><strong>{place}</strong><span>{_credit(photo)}</span>'
            f"</figcaption></figure>"
        )
    return (
        '<div id="it-backdrop" aria-hidden="false">'
        '<div class="it-fallback"></div>' + "".join(slides) +
        '<div class="it-shade"></div></div>'
    )


def slideshow_css(count: int) -> str:
    """Keyframes that depend on how many photos there are."""
    if count <= 1:
        return ".it-slide{opacity:1;animation:none}"
    total = count * SLIDE_SECONDS
    fade = 1.5 / total * 100          # 1.5 s cross-fade
    show = SLIDE_SECONDS / total * 100
    return (
        f".it-slide{{animation:itFade {total}s infinite}}"
        f".it-slide-img{{animation:itZoom {total}s infinite}}"
        f"@keyframes itFade{{0%{{opacity:0}}{fade:.2f}%{{opacity:1}}"
        f"{show:.2f}%{{opacity:1}}{show + fade:.2f}%{{opacity:0}}100%{{opacity:0}}}}"
        f"@keyframes itZoom{{0%{{transform:scale(1.12)}}"
        f"{show + fade:.2f}%{{transform:scale(1)}}100%{{transform:scale(1)}}}}"
    )


def header_html(mock: bool) -> str:
    badge = '<span class="it-badge">Demo data</span>' if mock else ""
    return (
        '<header class="it-header glass">'
        f'<div class="it-brand">{LOGO_SVG}<div><h1>Island Trails</h1>'
        "<p>Your guide to Sri Lanka, with sources for every answer</p></div></div>"
        f"{badge}</header>"
    )


def intro_html() -> str:
    return (
        '<section class="it-intro">'
        '<p class="it-eyebrow">Nine provinces · 60 places · 1,600+ passages</p>'
        "<h2>Where to next in <em>Sri Lanka</em>?</h2>"
        f"{SKYLINE_SVG}</section>"
    )


def _domain(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return host.removeprefix("www.")


def sources_html(sources: list[dict], places: dict | None = None) -> str:
    """Numbered source cards. The number matches the [n] in the answer."""
    if not sources:
        return (
            '<div class="it-empty"><svg viewBox="0 0 24 24" aria-hidden="true">'
            '<path d="M4 5h11l5 5v9H4z M15 5v5h5" fill="none" stroke="currentColor"'
            ' stroke-width="1.6" stroke-linejoin="round"/></svg>'
            "<p>Sources for each answer appear here.</p></div>"
        )
    places = places or {}
    cards = []
    for src in sources:
        url = str(src.get("source_url", ""))
        photo = places.get(place_id_from_chunk(str(src.get("chunk_id", ""))))
        place = escape(str(src.get("place_name", "")))
        if photo and photo.get("thumb"):
            thumb = (f'<div class="it-thumb" style="background-image:url(\''
                     f'{escape(photo["thumb"], quote=True)}\')" '
                     f'title="{escape(photo.get("author", ""), quote=True)}, '
                     f'{escape(photo.get("licence", ""), quote=True)}"></div>')
        else:
            initials = "".join(w[0] for w in place.split()[:2]).upper() or "?"
            thumb = f'<div class="it-thumb it-thumb-blank">{escape(initials)}</div>'
        cards.append(
            f'<a class="it-source" href="{escape(url, quote=True)}" target="_blank"'
            f' rel="noopener">{thumb}<div class="it-source-body">'
            f'<span class="it-num">{int(src.get("n", 0))}</span>'
            f"<h4>{escape(str(src.get('title', '')))}</h4>"
            f"<p>{place} · {escape(str(src.get('section', '')))}</p>"
            f'<small>{escape(_domain(url))} ↗</small></div></a>'
        )
    return '<div class="it-sources">' + "".join(cards) + "</div>"


def tool_calls_html(tool_calls: list[dict]) -> str:
    if not tool_calls:
        return '<p class="it-muted">No tools were used for this answer.</p>'
    rows = []
    for tool in tool_calls:
        rows.append(
            f'<div class="it-tool"><code>{escape(str(tool.get("name", "")))}</code>'
            f"<p>{escape(str(tool.get('result_summary', '')))}</p>"
            f"<small>{escape(json.dumps(tool.get('arguments', {}), ensure_ascii=False))}"
            "</small></div>"
        )
    return "".join(rows)


def credits_html(hero: list[dict]) -> str:
    if not hero:
        return ""
    items = "".join(
        f"<li>{escape(p.get('place', ''))}: {_credit(p)}</li>" for p in hero
    )
    return (f'<details class="it-credits"><summary>Photo credits</summary>'
            f"<ul>{items}</ul></details>")
