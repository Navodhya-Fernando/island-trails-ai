"""Place photos for answers and source cards.

The photo links come from data/places/place_meta.csv (written by
`python -m ingest.place_meta`): free-licence Wikimedia Commons photos with their author
and licence. The browser loads them straight from Wikimedia, so nothing is stored in
the repo. Every photo shown carries its credit, as the licences require.
"""

from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path

PLACE_META = Path(__file__).resolve().parents[1] / "data" / "places" / "place_meta.csv"
MAX_ROUTE_PHOTOS = 4
# The photo block put in front of an answer; removed again before the chat history
# goes back to the API, so Groq never sees it.
_PHOTO_BLOCK = re.compile(r"\A(?:!\[[^\]]*\]\([^)]*\)\s*)+\n\*Photos?: .*?\*\n\n", re.DOTALL)


@lru_cache(maxsize=1)
def load_photos(path: Path = PLACE_META) -> dict[str, dict]:
    """place_id -> {name, url, page, author, licence} for places that have a photo."""
    photos: dict[str, dict] = {}
    if not path.exists():
        return photos
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            if row.get("photo_url"):
                photos[row["place_id"]] = {
                    "name": row.get("place_name", ""),
                    "url": row["photo_url"],
                    "page": row.get("photo_page", ""),
                    "author": (row.get("photo_author") or "Unknown").strip(),
                    "licence": (row.get("photo_licence") or "").strip(),
                }
    return photos


def place_id_of(chunk_id: str) -> str:
    """'CEN-05-wikipedia-003' -> 'CEN-05'."""
    parts = chunk_id.split("-")
    return "-".join(parts[:2]) if len(parts) >= 2 else chunk_id


def _md_text(text: str) -> str:
    """Make text safe inside markdown link/alt text."""
    return re.sub(r"[\[\]()*_`]", "", text).strip()


def _md_url(url: str) -> str:
    """Brackets end a markdown link early, so encode them."""
    return url.replace("(", "%28").replace(")", "%29").replace(" ", "%20")


def _credit(photo: dict) -> str:
    author = _md_text(photo["author"])[:60] or "Unknown"
    licence = _md_text(photo["licence"])
    who = f"[{author}]({_md_url(photo['page'])})" if photo.get("page") else author
    return f"{_md_text(photo['name'])} by {who}" + (f", {licence}" if licence else "")


def photo_block(place_ids: list[str], photos: dict[str, dict] | None = None) -> str:
    """Markdown photo(s) with credits, to put in front of an answer ("" if none)."""
    photos = load_photos() if photos is None else photos
    chosen, seen = [], set()
    for pid in place_ids:
        if pid in photos and pid not in seen:
            seen.add(pid)
            chosen.append(photos[pid])
    if not chosen:
        return ""
    images = " ".join(f"![{_md_text(p['name'])}]({_md_url(p['url'])})" for p in chosen)
    label = "Photo" if len(chosen) == 1 else "Photos"
    credits = "; ".join(_credit(p) for p in chosen)
    return f"{images}\n*{label}: {credits}, via Wikimedia Commons*\n\n"


def _new_ids(place_ids: list[str], history: list[dict] | None) -> list[str]:
    """Places whose photo has not been shown yet in this chat."""
    photos = load_photos()
    shown = " ".join(str(m.get("content", "")) for m in (history or [])
                     if m.get("role") == "assistant")
    return [pid for pid in place_ids
            if pid in photos and _md_url(photos[pid]["url"]) not in shown]


def photo_safe_source(source: dict) -> bool:
    """Do not attach an attraction photo to a known multi-attraction directory."""
    url = str(source.get("source_url", "")).lower()
    return "/buddhist-places/attractions" not in url


def answer_photo(sources: list[dict], history: list[dict] | None = None) -> str:
    """The photo of the place the answer leans on most (its first source),
    only the first time that place comes up in the chat."""
    if not sources or not photo_safe_source(sources[0]):
        return ""
    return photo_block(_new_ids([place_id_of(str(sources[0].get("chunk_id", "")))], history))


def route_photos(route: dict | None, history: list[dict] | None = None) -> str:
    """Small photos of a route's stops not shown before, in visiting order."""
    if not route:
        return ""
    ids = [s["place_id"] for s in route.get("stops", [])]
    return photo_block(_new_ids(ids, history)[:MAX_ROUTE_PHOTOS])


def strip_photos(content: str) -> str:
    """Remove the photo block from an assistant message (before sending history to the API)."""
    return _PHOTO_BLOCK.sub("", content, count=1)


def thumb(chunk_id: str) -> dict | None:
    return load_photos().get(place_id_of(chunk_id))
