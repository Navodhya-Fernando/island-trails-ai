"""HTML pieces for the Island Trails screen.

Kept free of Gradio imports so they can be unit-tested on their own.
"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path
from urllib.parse import urlparse

ASSETS = Path(__file__).with_name("assets")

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


def backdrop_html() -> str:
    """Fixed background: soft teal and gold glow, no photos."""
    return '<div id="it-backdrop" aria-hidden="true"><div class="it-fallback"></div></div>'


def place_id_from_chunk(chunk_id: str) -> str:
    """'CEN-01-wikipedia-003' -> 'CEN-01'."""
    parts = chunk_id.split("-")
    return "-".join(parts[:2]) if len(parts) >= 2 else chunk_id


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
    return urlparse(url).netloc.lower().removeprefix("www.")


def sources_html(sources: list[dict]) -> str:
    """Numbered source cards. The number matches the [n] in the answer."""
    if not sources:
        return (
            '<div class="it-empty"><svg viewBox="0 0 24 24" aria-hidden="true">'
            '<path d="M4 5h11l5 5v9H4z M15 5v5h5" fill="none" stroke="currentColor"'
            ' stroke-width="1.6" stroke-linejoin="round"/></svg>'
            "<p>Sources for each answer appear here.</p></div>"
        )
    cards = []
    for src in sources:
        url = str(src.get("source_url", ""))
        cards.append(
            f'<a class="it-source" href="{escape(url, quote=True)}" target="_blank"'
            f' rel="noopener"><span class="it-num">{int(src.get("n", 0))}</span>'
            '<div class="it-source-body">'
            f"<h4>{escape(str(src.get('title', '')))}</h4>"
            f"<p>{escape(str(src.get('place_name', '')))} · "
            f"{escape(str(src.get('section', '')))}</p>"
            f"<small>{escape(_domain(url))} ↗</small></div></a>"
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
