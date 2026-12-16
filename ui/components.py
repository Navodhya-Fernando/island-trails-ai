"""HTML pieces for the Island Trails screen.

Kept free of Gradio imports so they can be unit-tested on their own.
"""

from __future__ import annotations

import json
import re
from html import escape
from urllib.parse import urlparse

from ui.messages import SOURCE_MESSAGES
from ui.photos import photo_safe_source, thumb


def place_id_from_chunk(chunk_id: str) -> str:
    """'CEN-01-wikipedia-003' -> 'CEN-01'."""
    parts = chunk_id.split("-")
    return "-".join(parts[:2]) if len(parts) >= 2 else chunk_id


def header_html(mock: bool) -> str:
    badge = '<span class="it-badge">Demo answers</span>' if mock else ""
    return (
        '<header class="it-header it-glass">'
        '<span class="it-avatar" role="img" aria-label="Guide අයියා"></span>'
        '<h1 lang="si">Guide <span>අයියා</span></h1>'
        "<p>Your Sri Lankan travel buddy from Island Trails. "
        "Explore attractions and driving routes, with references for factual answers.</p>"
        f"{badge}</header>"
    )


def window_bar(title: str) -> str:
    """macOS-style title bar for the chat window."""
    return (
        '<div class="it-titlebar"><span class="it-lights" aria-hidden="true">'
        "<i></i><i></i><i></i></span>"
        f"<strong>{escape(title)}</strong></div>"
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



def link_citations(answer: str, sources: list[dict]) -> str:
    """Convert numbered citations into clickable Markdown links."""
    urls = {}

    for source in sources:
        url = str(source.get("source_url", ""))
        parsed = urlparse(url)

        if parsed.scheme in ("http", "https") and parsed.netloc:
            urls[str(source["n"])] = url

    def replace(match: re.Match) -> str:
        numbers = match.group(1).split(",")
        links = []

        for number in numbers:
            number = number.strip()
            url = urls.get(number)

            if url:
                links.append(f"[[{number}]](<{url}>)")
            else:
                links.append(f"[{number}]")

        return " ".join(links)

    return re.sub(
        r"(?<!\[)\[(\d+(?:\s*,\s*\d+)*)\](?!\()",
        replace,
        answer,
    )


def unlink_citations(answer: str) -> str:
    """Restore plain citation numbers for backend history."""
    return re.sub(
        r"\[\[(\d+)\]\]\(<https?://[^>\n]+>\)",
        r"[\1]",
        answer,
    )



def sources_html(
    sources: list[dict],
    tool_calls: list[dict] | None = None,
    latency_ms: int | None = None,
    *,
    state: str = "idle",
) -> str:
    """Source list for the side panel. Each number matches an [n] in the answer."""
    if not sources:
        message = SOURCE_MESSAGES.get(state, SOURCE_MESSAGES["info"])
        body = f'<p class="it-empty" role="status">{escape(message)}</p>'
    else:
        items = []
        for src in sources:
            url = str(src.get("source_url", ""))
            downloaded = escape(str(src.get("date_downloaded") or "Not available"))
            photo = thumb(str(src.get("chunk_id", ""))) if photo_safe_source(src) else None
            pic = (f'<span class="it-thumb" style="background-image:url(\'{escape(photo["url"], quote=True)}\')" '
                   f'title="Photo: {escape(photo["author"], quote=True)}, '
                   f'{escape(photo["licence"], quote=True)}, Wikimedia Commons"></span>'
                   if photo else "")
            items.append(
                f'<li><a href="{escape(url, quote=True)}" target="_blank" rel="noopener">'
                f'<span class="it-num">{int(src.get("n", 0))}</span>'
                f"<span class=\"it-src-text\"><strong>{escape(str(src.get('title', '')))}</strong>"
                f"<em>{escape(str(src.get('section', '')))}, {escape(_domain(url))}</em>"
                f'<small class="it-source-date">Downloaded: {downloaded}</small>'
                f"</span>{pic}</a></li>"
            )
        body = '<ol class="it-sources">' + "".join(items) + "</ol>"
    # Technical tool traces belong in developer telemetry, not the public UI.
    tools = ""

    timing = ""
    if latency_ms is not None and state not in ("error", "searching", "social"):
        timing = (
            f'<p class="it-response-time">'
            f'Response time: {latency_ms / 1000:.2f} s</p>'
        )

    return (
        '<div class="it-side"><h2>Sources &amp; travel information</h2>'
        f"{timing}{body}{tools}</div>"
    )
