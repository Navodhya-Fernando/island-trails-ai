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
  <rect width="48" height="48" rx="12" fill="#1E4D3A"/>
  <circle cx="24" cy="21" r="7.5" fill="#E9A13B"/>
  <path d="M8 30c4-3 8-3 12 0s8 3 12 0 8-3 8-3" fill="none" stroke="#F4F7F4"
        stroke-width="2.6" stroke-linecap="round"/>
  <path d="M8 36.5c4-3 8-3 12 0s8 3 12 0 8-3 8-3" fill="none" stroke="#8FC1A9"
        stroke-width="2.6" stroke-linecap="round"/>
</svg>"""


def place_id_from_chunk(chunk_id: str) -> str:
    """'CEN-01-wikipedia-003' -> 'CEN-01'."""
    parts = chunk_id.split("-")
    return "-".join(parts[:2]) if len(parts) >= 2 else chunk_id


def header_html(mock: bool) -> str:
    badge = '<span class="it-badge">Demo answers</span>' if mock else ""
    return (
        '<header class="it-header">'
        f"{LOGO_SVG}<h1>Island Trails</h1>"
        "<p>Ask about places to visit in Sri Lanka. Every answer shows where it came from.</p>"
        f"{badge}</header>"
    )


def _domain(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix("www.")


def _tools_html(tool_calls: list[dict]) -> str:
    rows = []
    for tool in tool_calls:
        args = json.dumps(tool.get("arguments", {}), ensure_ascii=False)
        rows.append(
            f'<li><code>{escape(str(tool.get("name", "")))}</code> '
            f"{escape(str(tool.get('result_summary', '')))}"
            f'<span class="it-args">{escape(args)}</span></li>'
        )
    return '<h3>Tools used</h3><ul class="it-tools">' + "".join(rows) + "</ul>"


def sources_html(sources: list[dict], tool_calls: list[dict] | None = None) -> str:
    """Source list for the side panel. Each number matches an [n] in the answer."""
    if not sources:
        body = (
            '<p class="it-empty">After you ask a question, the pages used for the '
            "answer are listed here. Open one to check the details.</p>"
        )
    else:
        items = []
        for src in sources:
            url = str(src.get("source_url", ""))
            items.append(
                f'<li><a href="{escape(url, quote=True)}" target="_blank" rel="noopener">'
                f'<span class="it-num">{int(src.get("n", 0))}</span>'
                f"<span><strong>{escape(str(src.get('title', '')))}</strong>"
                f"<em>{escape(str(src.get('section', '')))}, {escape(_domain(url))}</em>"
                "</span></a></li>"
            )
        body = '<ol class="it-sources">' + "".join(items) + "</ol>"
    tools = _tools_html(tool_calls) if tool_calls else ""
    return f'<div class="it-side"><h2>Sources</h2>{body}{tools}</div>'
