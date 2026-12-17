"""Directions: "How do I get to Sigiriya?" -> ask where the traveller starts -> route.

The API is stateless, so the conversation is read back from the chat history:
when Guide Aiya has just asked "where are you starting from?", the next message is
taken as the starting point. Starting points can be one of our 70 places or any
town/area in Sri Lanka, looked up on OpenStreetMap (Nominatim, free, no key).
"""

from __future__ import annotations

import re
from functools import lru_cache

import requests

from app.route import ALIASES, UA, Stop, find_places, in_sri_lanka_bounds, load_places

NOMINATIM = "https://nominatim.openstreetmap.org/search"
# The question Guide Aiya asks; the API recognises its own question in the history.
ASK_ORIGIN = "Happy to help you get to **{place}**! Where are you starting from?"
ASK_ORIGIN_HINT = (" Tell me a town or the area of your hotel, for example Colombo, "
                   "Negombo or Kandy, and I'll look up a driving route.")
_ASK_ORIGIN_MARK = re.compile(r"^Happy to help you get to \*\*(.+?)\*\*!", re.MULTILINE)

DIRECTIONS = re.compile(
    r"\b(how (?:do|can|could|would|should|will) (?:i|we) (?:get|go|reach|travel|drive)"
    r"|how to (?:get|go|reach|travel)|directions?|get there|go there|reach there"
    r"|way to)\b", re.IGNORECASE)
_FROM = re.compile(r"\bfrom\s+(.+?)(?=\s+to\s+|[?.!]|$)", re.IGNORECASE)
_TOWN_ALIASES = {"kandy", "nuwara eliya", "galle", "jaffna", "ella", "nallur"}
_FILLER = re.compile(
    r"^(?:i(?:'m| am)?\s+(?:staying|starting|based|leaving|coming)?\s*(?:in|at|near|from)?"
    r"|(?:we|i)\s+(?:are|will be)\s+(?:staying|starting)\s+(?:in|at|near|from)"
    r"|my\s+(?:hotel|guest\s*house|place|villa)\s+(?:is\s+)?(?:in|at|near)"
    r"|(?:in|at|near|from)|the)\s+", re.IGNORECASE)


def is_directions_question(text: str) -> bool:
    return bool(DIRECTIONS.search(text))


def origin_in_question(text: str) -> str | None:
    """'How do I get to Sigiriya from Colombo?' -> 'Colombo'."""
    m = _FROM.search(text)
    return clean_origin(m.group(1)) if m else None


def destination_query(text: str) -> str:
    """Remove a named origin before matching destinations."""
    return _FROM.sub("", text)


def clean_origin(text: str) -> str:
    """'I'm staying in Negombo.' -> 'Negombo'."""
    text = text.strip().strip(" .!?,")
    for _ in range(3):
        new = _FILLER.sub("", text).strip()
        if new == text:
            break
        text = new
    return text.strip(" .!?,")


def pending_destination(history: list, places: dict[str, Stop] | None = None) -> Stop | None:
    """The place Guide Aiya asked about, if his last message asked for a starting point."""
    last = next((t for t in reversed(history or []) if _role(t) == "assistant"), None)
    if last is None:
        return None
    m = _ASK_ORIGIN_MARK.search(_content(last))
    if not m:
        return None
    places = load_places() if places is None else places
    found = find_places(m.group(1), places)
    return found[0] if found else None


def _role(turn) -> str:
    return turn.get("role", "") if isinstance(turn, dict) else getattr(turn, "role", "")


def _content(turn) -> str:
    return str(turn.get("content", "") if isinstance(turn, dict) else getattr(turn, "content", ""))


@lru_cache(maxsize=256)
def geocode(name: str) -> Stop | None:
    """A town or area in Sri Lanka on OpenStreetMap, or None."""
    if not name or len(name) < 2:
        return None
    try:
        resp = requests.get(NOMINATIM, timeout=10, headers={"User-Agent": UA}, params={
            "q": f"{name}, Sri Lanka", "format": "jsonv2", "countrycodes": "lk", "limit": "1"})
        resp.raise_for_status()
        results = resp.json()
    except (requests.RequestException, ValueError):
        return None
    if not results:
        return None
    lat, lon = float(results[0]["lat"]), float(results[0]["lon"])
    if not in_sri_lanka_bounds(lat, lon):
        return None
    return Stop(place_id="START", place_name=name.title() if name.islower() else name,
                province="", lat=lat, lon=lon)


def resolve_origin(text: str, places: dict[str, Stop] | None = None,
                   lookup=None) -> tuple[Stop | None, str]:
    """(starting point, how it was found) for what the traveller typed."""
    lookup = lookup or geocode
    name = clean_origin(text)
    places = load_places() if places is None else places
    # Exact attraction names (or specific attraction aliases) can be resolved
    # locally. A partial name or town alias must not silently become a landmark.
    def normalized(value: str) -> str:
        return " ".join(re.sub(r"[^\w]+", " ", value.casefold()).split())

    key = normalized(name)
    for place in places.values():
        names = {place.place_name, re.sub(r"\s*\(.*?\)", "", place.place_name)}
        names.update(alias for alias in ALIASES.get(place.place_id, []) if alias not in _TOWN_ALIASES)
        if key and key in {normalized(value) for value in names}:
            return place, "our places"
    stop = lookup(name)
    return stop, ("OpenStreetMap" if stop else "")


def ask_origin_text(destination: Stop) -> str:
    return ASK_ORIGIN.format(place=destination.place_name) + ASK_ORIGIN_HINT
