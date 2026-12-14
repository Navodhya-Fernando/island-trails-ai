"""Download every source link listed in data/places/*.csv and data/documents.csv.

Wikipedia and Wikivoyage pages are fetched through the official MediaWiki API
(action=parse), other sites with a normal HTTP request. Every download is cached
in data/raw/, so re-running only fetches what is missing (use --refresh to redo).
A manifest (data/raw/manifest.jsonl) records the result of every link.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import time
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests

from app.schemas import PROVINCES

ROOT = Path(__file__).resolve().parents[1]
PLACES_DIR = ROOT / "data" / "places"
DOCUMENTS_CSV = ROOT / "data" / "documents.csv"
RAW_DIR = ROOT / "data" / "raw"
MANIFEST = RAW_DIR / "manifest.jsonl"

DEFAULT_UA = "IslandTrailsStudentProject/0.1 (NIBM HND Data Science student project)"
TIMEOUT = 30
DELAY_SECONDS = 1.0          # pause between requests to the same host
MAX_RETRIES = 3


@dataclass
class SourceLink:
    """One link to download, with the place it belongs to."""

    place_id: str
    place_name: str
    province: str
    url: str
    source_type: str          # wikipedia | wikivoyage | official | pdf (pdf may be corrected after download)


@dataclass
class FetchResult:
    place_id: str
    place_name: str
    province: str
    url: str
    source_type: str
    status: str               # ok | failed | skipped
    format: str = ""          # wiki-json | html | pdf
    path: str = ""            # file under data/raw (relative to repo root)
    http_status: int | None = None
    error: str = ""
    date_downloaded: str = ""


# ----------------------------------------------------------------------------- reading the lists
def classify(url: str) -> str:
    host = urlparse(url).netloc.lower()
    if host.endswith("wikipedia.org"):
        return "wikipedia"
    if host.endswith("wikivoyage.org"):
        return "wikivoyage"
    if urlparse(url).path.lower().endswith(".pdf"):
        return "pdf"
    return "official"


def read_sources(prefixes: set[str] | None = None) -> list[SourceLink]:
    """Read all place CSVs (+ documents.csv) and return the unique links to fetch."""
    links: list[SourceLink] = []
    seen: set[str] = set()
    shared: dict[str, int] = {}

    def add(place_id: str, place_name: str, url: str) -> None:
        url = url.strip()
        if not url.startswith("http"):
            return
        # A page listed under several places (e.g. the Wikivoyage Kandy guide) is fetched and
        # indexed once, under the first place that lists it, so search results are not duplicated.
        if url in seen:
            shared[url] = shared.get(url, 1) + 1
            return
        seen.add(url)
        prefix = place_id.split("-")[0]
        links.append(SourceLink(place_id, place_name, PROVINCES.get(prefix, prefix), url, classify(url)))

    for csv_path in sorted(PLACES_DIR.glob("*.csv")):
        if prefixes and csv_path.stem not in prefixes:
            continue
        with csv_path.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                pid = (row.get("place_id") or "").strip()
                if not pid:
                    continue
                name = (row.get("place_name") or "").strip()
                for col in ("wikipedia_url", "wikivoyage_url", "official_url"):
                    add(pid, name, row.get(col) or "")
                for url in (row.get("other_urls") or "").split("|"):
                    add(pid, name, url)

    if DOCUMENTS_CSV.exists() and not prefixes:
        with DOCUMENTS_CSV.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                pid = (row.get("place_id") or "").strip() or f"GEN-{(row.get('doc_id') or '').strip()}"
                add(pid, (row.get("title") or "").strip(), row.get("url") or "")
    read_sources.shared = shared  # type: ignore[attr-defined]  # for the run summary
    return links


# ----------------------------------------------------------------------------- JavaScript pages
MIN_VISIBLE_CHARS = 400      # less visible text than this = probably a page built by JavaScript


def visible_chars(html: bytes) -> int:
    """Rough amount of readable text in an HTML page (scripts, styles and tags removed)."""
    text = html.decode("utf-8", errors="ignore")
    text = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return len(" ".join(text.split()))


def render_with_browser(url: str) -> bytes | None:
    """Open the page in a headless Chromium (Playwright) and return the HTML after JavaScript ran.

    Some sites (e.g. srilanka.travel) send an empty shell and load their text with JavaScript.
    Returns None when Playwright is not installed; run once:
        pip install playwright && playwright install chromium
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(user_agent=os.getenv("SCRAPER_USER_AGENT", DEFAULT_UA))
            page.goto(url, wait_until="networkidle", timeout=60_000)
            return page.content().encode("utf-8")
        finally:
            browser.close()


# ----------------------------------------------------------------------------- downloading
def _session() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = os.getenv("SCRAPER_USER_AGENT", DEFAULT_UA)
    return s


_last_hit: dict[str, float] = {}


def _polite_get(session: requests.Session, url: str, **kwargs) -> requests.Response:
    """GET with a delay per host and retries on rate limits / server errors."""
    host = urlparse(url).netloc
    for attempt in range(1, MAX_RETRIES + 1):
        wait = DELAY_SECONDS - (time.time() - _last_hit.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        _last_hit[host] = time.time()
        resp = session.get(url, timeout=TIMEOUT, allow_redirects=True, **kwargs)
        if resp.status_code in (429, 500, 502, 503, 504) and attempt < MAX_RETRIES:
            time.sleep(2 ** attempt)
            continue
        return resp
    return resp


def wiki_api_url(url: str) -> tuple[str, dict]:
    """Turn https://en.wikipedia.org/wiki/Some_Page into a MediaWiki parse API call."""
    parsed = urlparse(url)
    title = unquote(parsed.path.split("/wiki/", 1)[1]) if "/wiki/" in parsed.path else ""
    api = f"{parsed.scheme}://{parsed.netloc}/w/api.php"
    params = {"action": "parse", "page": title, "prop": "text|displaytitle", "format": "json",
              "formatversion": "2", "redirects": "1", "disableeditsection": "1"}
    return api, params


def _digest(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:16]


def _cache_path(link: SourceLink, ext: str) -> Path:
    return RAW_DIR / "files" / f"{_digest(link.url)}.{ext}"


def _existing(link: SourceLink) -> Path | None:
    folder = RAW_DIR / "files"
    if not folder.exists():
        return None
    hits = [p for p in folder.glob(f"{_digest(link.url)}.*") if not p.name.endswith(".meta.json")]
    return hits[0] if hits else None


def fetch_one(session: requests.Session, link: SourceLink, refresh: bool = False) -> FetchResult:
    base = {
        "place_id": link.place_id,
        "place_name": link.place_name,
        "province": link.province,
        "url": link.url,
        "source_type": link.source_type,
    }
    cached = None if refresh else _existing(link)
    if cached and cached.suffix == ".html" and visible_chars(cached.read_bytes()) < MIN_VISIBLE_CHARS:
        cached = None  # an empty JavaScript shell from an earlier run: fetch again (and render)
    if cached:
        meta = json.loads(cached.with_suffix(".meta.json").read_text()) if cached.with_suffix(".meta.json").exists() else {}
        fmt = {"json": "wiki-json", "pdf": "pdf"}.get(cached.suffix.lstrip("."), "html")
        stype = "pdf" if fmt == "pdf" else link.source_type
        return FetchResult(**{**base, "source_type": stype}, status="ok", format=fmt,
                           path=str(cached.relative_to(ROOT)),
                           date_downloaded=meta.get("date_downloaded", date.fromtimestamp(cached.stat().st_mtime).isoformat()))
    try:
        if link.source_type in ("wikipedia", "wikivoyage"):
            api, params = wiki_api_url(link.url)
            resp = _polite_get(session, api, params=params)
            data = resp.json() if resp.ok else {}
            if "error" in data or not resp.ok:
                msg = data.get("error", {}).get("info", f"HTTP {resp.status_code}")
                return FetchResult(**base, status="failed", http_status=resp.status_code, error=msg)
            path, fmt, content = _cache_path(link, "json"), "wiki-json", json.dumps(data).encode()
            stype = link.source_type
        else:
            resp = _polite_get(session, link.url)
            if not resp.ok:
                return FetchResult(**base, status="failed", http_status=resp.status_code, error=f"HTTP {resp.status_code}")
            is_pdf = resp.content[:4] == b"%PDF" or "pdf" in resp.headers.get("content-type", "").lower()
            stype = "pdf" if is_pdf else link.source_type
            fmt = "pdf" if is_pdf else "html"
            link = SourceLink(**{**asdict(link), "source_type": stype})
            path, content = _cache_path(link, "pdf" if is_pdf else "html"), resp.content
            if not is_pdf and visible_chars(content) < MIN_VISIBLE_CHARS:
                rendered = render_with_browser(link.url)
                if rendered is None:
                    _warn_playwright()
                elif visible_chars(rendered) > visible_chars(content):
                    content = rendered
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        today = date.today().isoformat()
        path.with_suffix(".meta.json").write_text(json.dumps({"url": link.url, "date_downloaded": today,
                                                              "final_url": resp.url}))
        return FetchResult(**{**base, "source_type": stype}, status="ok", format=fmt,
                           path=str(path.relative_to(ROOT)), http_status=resp.status_code, date_downloaded=today)
    except (requests.RequestException, ValueError) as exc:
        return FetchResult(**base, status="failed", error=f"{type(exc).__name__}: {exc}"[:300])


_warned = False


def _warn_playwright() -> None:
    global _warned
    if not _warned:
        print("  ! Some pages are built with JavaScript. To read them, run once:\n"
              "      pip install playwright && playwright install chromium\n"
              "    then run the pipeline again (only those pages are fetched again).")
        _warned = True


def fetch_all(links: list[SourceLink], refresh: bool = False, verbose: bool = True) -> list[FetchResult]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    session = _session()
    results = []
    for i, link in enumerate(links, 1):
        res = fetch_one(session, link, refresh=refresh)
        results.append(res)
        if verbose:
            mark = "ok " if res.status == "ok" else "ERR"
            print(f"[{i:>3}/{len(links)}] {mark} {link.place_id:<7} {link.source_type:<10} {link.url[:80]}"
                  + (f"  -> {res.error}" if res.error else ""))
    with MANIFEST.open("w", encoding="utf-8") as fh:
        for r in results:
            fh.write(json.dumps(asdict(r)) + "\n")
    return results
