"""Coordinates and a photo for every place, from Wikipedia.

    python -m ingest.place_meta

For each place in data/places/*.csv it asks the Wikipedia API (one request per 40
places) for the article's coordinates and its lead photo (free licences only),
then asks Wikimedia Commons for the photo's author and licence. The result is
written to data/places/place_meta.csv, one row per place.

- A place with no coordinates on Wikipedia is looked up on OpenStreetMap
  (Nominatim, free, no key; one request per second). Data (c) OpenStreetMap
  contributors, ODbL.
- If that fails too, Wikipedia is searched by name (marked "search").
- Both fallbacks are marked "please check" so a person confirms them.
- Coordinates outside Sri Lanka are flagged and left empty.
- data/places/coords_manual.csv (place_id,latitude,longitude,note) overrides
  anything found, for places Wikipedia gets wrong or has no coordinates for.
"""

from __future__ import annotations

import csv
import os
import re
import time
from dataclasses import asdict, dataclass, fields
from html import unescape
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests

from app.schemas import PROVINCES

ROOT = Path(__file__).resolve().parents[1]
PLACES_DIR = ROOT / "data" / "places"
OUT_CSV = PLACES_DIR / "place_meta.csv"
MANUAL_CSV = PLACES_DIR / "coords_manual.csv"
API = "https://en.wikipedia.org/w/api.php"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
UA = os.getenv("SCRAPER_USER_AGENT",
               "IslandTrailsStudentProject/0.1 (NIBM HND Data Science student project)")
BATCH = 40
PHOTO_WIDTH = 800
# Sri Lanka, with a little sea around it
LAT_RANGE = (5.7, 10.0)
LON_RANGE = (79.4, 82.1)


@dataclass
class PlaceMeta:
    place_id: str
    place_name: str
    province: str
    wikipedia_title: str = ""
    latitude: str = ""
    longitude: str = ""
    coord_source: str = ""      # wikipedia | openstreetmap | search | manual | "" (not found)
    photo_url: str = ""
    photo_page: str = ""
    photo_author: str = ""
    photo_licence: str = ""
    photo_licence_url: str = ""
    note: str = ""


def in_sri_lanka(lat: float, lon: float) -> bool:
    return LAT_RANGE[0] <= lat <= LAT_RANGE[1] and LON_RANGE[0] <= lon <= LON_RANGE[1]


def title_from_url(url: str) -> str:
    """'https://en.wikipedia.org/wiki/Adam%27s_Peak' -> "Adam's Peak"."""
    url = (url or "").strip()
    if "wikipedia.org/wiki/" not in url:
        return ""
    return unquote(urlparse(url).path.split("/wiki/", 1)[1]).replace("_", " ")


def read_places(places_dir: Path = PLACES_DIR) -> list[PlaceMeta]:
    places = []
    for path in sorted(places_dir.glob("*.csv")):
        code = path.stem.upper()
        if code not in PROVINCES:
            continue        # skips place_meta.csv and coords_manual.csv
        with path.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                if not (row.get("place_id") or "").strip():
                    continue
                places.append(PlaceMeta(
                    place_id=row["place_id"].strip(),
                    place_name=(row.get("place_name") or "").strip(),
                    province=PROVINCES[code],
                    wikipedia_title=title_from_url(row.get("wikipedia_url", "")),
                ))
    return places


def _plain(html_text: str) -> str:
    text = re.sub(r"<[^>]+>", "", html_text or "")
    return re.sub(r"\s+", " ", unescape(text)).strip()


class WikiClient:
    def __init__(self, session: requests.Session | None = None, delay: float = 1.0):
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = UA
        self.delay = delay

    def query(self, **params) -> dict:
        params |= {"action": "query", "format": "json", "formatversion": "2"}
        for attempt in range(3):
            try:
                resp = self.session.get(API, params=params, timeout=30)
                resp.raise_for_status()
                time.sleep(self.delay)
                return resp.json()
            except (requests.RequestException, ValueError):
                if attempt == 2:
                    raise
                time.sleep(2 * (attempt + 1))
        return {}

    def pages(self, titles: list[str]) -> dict[str, dict]:
        """Requested title -> page (coordinates + lead photo), following redirects."""
        found: dict[str, dict] = {}
        for i in range(0, len(titles), BATCH):
            batch = titles[i:i + BATCH]
            data = self.query(titles="|".join(batch), prop="coordinates|pageimages",
                              coprimary="primary", colimit="max", piprop="name",
                              pilicense="free", redirects="1")
            q = data.get("query", {})
            # map every final title back to the title we asked for
            origin = {t: t for t in batch}
            for step in q.get("normalized", []) + q.get("redirects", []):
                origin[step["to"]] = origin.get(step["from"], step["from"])
            for page in q.get("pages", []):
                if page.get("missing"):
                    continue
                found[origin.get(page["title"], page["title"])] = page
        return found

    def search(self, name: str) -> dict | None:
        """Best Wikipedia match for '<name> Sri Lanka' that has coordinates."""
        data = self.query(generator="search", gsrsearch=f"{name} Sri Lanka", gsrlimit="3",
                          prop="coordinates|pageimages", coprimary="primary",
                          piprop="name", pilicense="free")
        pages = sorted(data.get("query", {}).get("pages", []), key=lambda p: p.get("index", 99))
        for page in pages:
            if page.get("coordinates"):
                return page
        return None

    def photo_info(self, files: list[str]) -> dict[str, dict]:
        """File name -> url, page, author, licence."""
        info: dict[str, dict] = {}
        files = sorted(set(files))
        for i in range(0, len(files), BATCH):
            batch = files[i:i + BATCH]
            data = self.query(titles="|".join(f"File:{f}" for f in batch), prop="imageinfo",
                              iiprop="url|extmetadata", iiurlwidth=str(PHOTO_WIDTH),
                              iiextmetadatafilter="Artist|LicenseShortName|LicenseUrl")
            for page in data.get("query", {}).get("pages", []):
                ii = (page.get("imageinfo") or [{}])[0]
                if not ii.get("thumburl"):
                    continue
                meta = ii.get("extmetadata", {})
                info[page["title"].removeprefix("File:").replace("_", " ")] = {
                    "photo_url": ii["thumburl"],
                    "photo_page": ii.get("descriptionurl", ""),
                    "photo_author": _plain(meta.get("Artist", {}).get("value", "")) or "Unknown",
                    "photo_licence": _plain(meta.get("LicenseShortName", {}).get("value", "")),
                    "photo_licence_url": meta.get("LicenseUrl", {}).get("value", ""),
                }
        return info


class OsmClient:
    """OpenStreetMap Nominatim geocoder. Usage policy: max 1 request/second, real UA."""

    def __init__(self, session: requests.Session | None = None, delay: float = 1.1):
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = UA
        self.delay = delay

    def lookup(self, name: str, province: str) -> tuple[float, float, str] | None:
        """(lat, lon, display name) of the best match inside Sri Lanka, or None."""
        for query in (f"{name}, {province} Province, Sri Lanka", f"{name}, Sri Lanka"):
            try:
                resp = self.session.get(NOMINATIM, params={
                    "q": query, "format": "jsonv2", "countrycodes": "lk", "limit": "1"},
                    timeout=30)
                resp.raise_for_status()
                results = resp.json()
            except (requests.RequestException, ValueError):
                results = []
            time.sleep(self.delay)
            if results:
                lat, lon = float(results[0]["lat"]), float(results[0]["lon"])
                if in_sri_lanka(lat, lon):
                    return lat, lon, results[0].get("display_name", "")
        return None


def _apply_page(place: PlaceMeta, page: dict, source: str) -> str:
    """Fill coordinates from a page. Returns the lead photo file name, if any."""
    coords = (page.get("coordinates") or [{}])[0]
    if "lat" in coords and "lon" in coords:
        lat, lon = float(coords["lat"]), float(coords["lon"])
        if in_sri_lanka(lat, lon):
            place.latitude, place.longitude = f"{lat:.6f}", f"{lon:.6f}"
            place.coord_source = source
        else:
            place.note = f"coordinates outside Sri Lanka ({lat:.3f}, {lon:.3f}) ignored"
    elif not place.note:
        place.note = "Wikipedia page has no coordinates"
    if source == "search":
        place.wikipedia_title = page.get("title", "")
        place.note = (place.note + "; " if place.note else "") + "found by name search, please check"
    return (page.get("pageimage") or "").replace("_", " ")


def read_manual(path: Path = MANUAL_CSV) -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as fh:
        return {r["place_id"].strip(): r for r in csv.DictReader(fh) if r.get("place_id")}


def collect(places: list[PlaceMeta], client: WikiClient,
            manual: dict[str, dict] | None = None,
            osm: OsmClient | None = None) -> list[PlaceMeta]:
    titles = [p.wikipedia_title for p in places if p.wikipedia_title]
    pages = client.pages(titles)
    photos: dict[str, str] = {}          # place_id -> file name

    for place in places:
        page = pages.get(place.wikipedia_title) if place.wikipedia_title else None
        if page is not None:
            photos[place.place_id] = _apply_page(place, page, "wikipedia")
        elif place.wikipedia_title:
            place.note = "Wikipedia page not found"
        if not place.latitude and place.place_name and osm is not None:
            found = osm.lookup(place.place_name, place.province)
            if found is not None:
                lat, lon, label = found
                place.latitude, place.longitude = f"{lat:.6f}", f"{lon:.6f}"
                place.coord_source = "openstreetmap"
                place.note = f"from OpenStreetMap ({label[:60]}), please check"
        if not place.latitude and place.place_name:
            hit = client.search(place.place_name)
            if hit is not None:
                file = _apply_page(place, hit, "search")
                photos[place.place_id] = photos.get(place.place_id) or file

    info = client.photo_info([f for f in photos.values() if f])
    for place in places:
        meta = info.get(photos.get(place.place_id, ""))
        if meta:
            for key, value in meta.items():
                setattr(place, key, value)

    for place_id, row in (manual or {}).items():
        place = next((p for p in places if p.place_id == place_id), None)
        if place is None:
            continue
        try:
            lat, lon = float(row["latitude"]), float(row["longitude"])
        except (KeyError, TypeError, ValueError):
            continue
        if in_sri_lanka(lat, lon):
            place.latitude, place.longitude = f"{lat:.6f}", f"{lon:.6f}"
            place.coord_source = "manual"
            place.note = (row.get("note") or "").strip()
    return places


def write_csv(places: list[PlaceMeta], path: Path = OUT_CSV) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=[f.name for f in fields(PlaceMeta)])
        writer.writeheader()
        for place in places:
            writer.writerow(asdict(place))


def main() -> None:
    places = read_places()
    print(f"places: {len(places)} (with a Wikipedia link: "
          f"{sum(1 for p in places if p.wikipedia_title)})")
    collect(places, WikiClient(), read_manual(), OsmClient())
    write_csv(places)

    with_coords = [p for p in places if p.latitude]
    with_photo = [p for p in places if p.photo_url]
    print(f"coordinates: {len(with_coords)}/{len(places)} | photos: {len(with_photo)}/{len(places)}"
          f" -> {OUT_CSV.relative_to(ROOT)}")
    to_check = [p for p in places if not p.latitude or p.coord_source != "wikipedia"]
    to_check = [p for p in to_check if p.coord_source != "manual"]
    if to_check:
        print("\nPlease check (add missing ones to data/places/coords_manual.csv):")
        for p in to_check:
            where = f"{p.latitude}, {p.longitude}" if p.latitude else "no coordinates"
            print(f"  {p.place_id:7} {p.place_name[:34]:34} {where:24} {p.note}")


if __name__ == "__main__":
    main()
