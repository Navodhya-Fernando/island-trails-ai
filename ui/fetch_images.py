"""Collect free-licence Sri Lanka photos (with credits) for the UI.

    python -m ui.fetch_images

Uses the Wikipedia/Wikimedia Commons API. For each place it takes the lead photo of
its Wikipedia article (free licences only) plus the author and licence, and writes
ui/assets/images.json. The UI links to the Commons copies, so no photos are stored
in the repo. Re-run it whenever data/places changes.
"""

from __future__ import annotations

import csv
import json
import re
import time
from html import unescape
from pathlib import Path
from urllib.parse import unquote, urlparse

import httpx

ROOT = Path(__file__).resolve().parents[1]
PLACES_DIR = ROOT / "data" / "places"
OUT = Path(__file__).with_name("assets") / "images.json"
API = "https://en.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": "IslandTrailsStudentProject/1.0 "
           "(https://github.com/Navodhya-Fernando/island-trails-ai)"}

# Background photos: (caption, Wikipedia article). Only wide photos are kept.
HERO_CANDIDATES = [
    ("Sigiriya, Central Province", "Sigiriya"),
    ("Nine Arches Bridge, Ella", "Nine Arches Bridge"),
    ("Galle Fort, Southern Province", "Galle Fort"),
    ("Tea country, Nuwara Eliya", "Nuwara Eliya"),
    ("Ruwanwelisaya, Anuradhapura", "Ruwanwelisaya"),
    ("Mirissa, Southern Province", "Mirissa"),
    ("Temple of the Tooth, Kandy", "Temple of the Tooth"),
    ("Horton Plains", "Horton Plains National Park"),
    ("Yala National Park", "Yala National Park"),
    ("Pasikudah, Eastern Province", "Pasikudah"),
    ("Dambulla cave temple", "Dambulla cave temple"),
    ("Adam's Peak", "Adam's Peak"),
]
HERO_MAX = 7
HERO_WIDTH = 1920
THUMB_WIDTH = 320


def _get(client: httpx.Client, **params) -> dict:
    params |= {"action": "query", "format": "json", "formatversion": "2"}
    for attempt in range(3):
        try:
            resp = client.get(API, params=params)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError:
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))
    return {}


def _chunks(items: list[str], size: int = 40):
    for i in range(0, len(items), size):
        yield items[i:i + size]


def lead_images(client: httpx.Client, titles: list[str]) -> dict[str, str]:
    """Article title -> lead image file name (free licences only)."""
    found: dict[str, str] = {}
    for batch in _chunks(titles):
        data = _get(client, titles="|".join(batch), prop="pageimages",
                    piprop="name", pilicense="free", redirects="1")
        q = data.get("query", {})
        back = {}
        for step in q.get("normalized", []) + q.get("redirects", []):
            back[step["to"]] = back.get(step["from"], step["from"])
        for page in q.get("pages", []):
            if page.get("pageimage"):
                found[back.get(page["title"], page["title"])] = page["pageimage"]
                found[page["title"]] = page["pageimage"]
    return found


def _plain(html_text: str) -> str:
    text = re.sub(r"<[^>]+>", "", html_text or "")
    return re.sub(r"\s+", " ", unescape(text)).strip()


def image_info(client: httpx.Client, files: list[str], width: int) -> dict[str, dict]:
    """File name -> {url, width, height, author, licence, licence_url, page}."""
    info: dict[str, dict] = {}
    for batch in _chunks(sorted(set(files))):
        data = _get(client, titles="|".join(f"File:{f}" for f in batch),
                    prop="imageinfo", iiprop="url|size|extmetadata",
                    iiurlwidth=str(width),
                    iiextmetadatafilter="Artist|LicenseShortName|LicenseUrl")
        for page in data.get("query", {}).get("pages", []):
            ii = (page.get("imageinfo") or [{}])[0]
            meta = ii.get("extmetadata", {})
            if not ii.get("thumburl"):
                continue
            info[page["title"].removeprefix("File:")] = {
                "url": ii["thumburl"],
                "width": ii.get("width", 0),
                "height": ii.get("height", 0),
                "author": _plain(meta.get("Artist", {}).get("value", "")) or "Unknown",
                "licence": _plain(meta.get("LicenseShortName", {}).get("value", "")),
                "licence_url": meta.get("LicenseUrl", {}).get("value", ""),
                "page": ii.get("descriptionurl", ""),
            }
    return info


def place_titles() -> dict[str, str]:
    """place_id -> Wikipedia article title, from data/places/*.csv."""
    titles = {}
    for path in sorted(PLACES_DIR.glob("*.csv")):
        with path.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                url = (row.get("wikipedia_url") or "").strip()
                if "wikipedia.org/wiki/" in url:
                    title = unquote(urlparse(url).path.split("/wiki/", 1)[1])
                    titles[row["place_id"]] = title.replace("_", " ")
    return titles


def main() -> None:
    places = place_titles()
    with httpx.Client(headers=HEADERS, timeout=30) as client:
        hero_titles = [t for _, t in HERO_CANDIDATES]
        leads = lead_images(client, hero_titles + list(places.values()))

        hero_info = image_info(client, [leads[t] for t in hero_titles if t in leads],
                               HERO_WIDTH)
        hero = []
        for caption, title in HERO_CANDIDATES:
            meta = hero_info.get(leads.get(title, ""))
            if meta and meta["width"] >= 1200 and meta["width"] > meta["height"] * 1.2:
                hero.append({"place": caption, **meta})
            if len(hero) == HERO_MAX:
                break

        thumbs = image_info(client, [leads[t] for t in places.values() if t in leads],
                            THUMB_WIDTH)
        place_photos = {}
        for place_id, title in places.items():
            meta = thumbs.get(leads.get(title, ""))
            if meta:
                place_photos[place_id] = {"thumb": meta["url"], **{
                    k: meta[k] for k in ("author", "licence", "licence_url", "page")}}

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"hero": hero, "places": place_photos}, indent=1,
                              ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"background photos: {len(hero)} | place photos: {len(place_photos)}"
          f"/{len(places)} -> {OUT.relative_to(ROOT)}")
    for p in hero:
        print(f"  {p['place']}: {p['author']} ({p['licence']})")


if __name__ == "__main__":
    main()
