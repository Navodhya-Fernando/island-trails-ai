"""Route tool: the best driving order between places, with distance and time.

Places come from data/places/place_meta.csv (written by `python -m ingest.place_meta`).
Routing uses the free OSRM trip service (OpenStreetMap roads, no key):
    https://router.project-osrm.org/trip/v1/driving/{lon,lat;...}
If OSRM cannot be reached, the order is worked out locally (nearest neighbour, then
2-opt) from straight-line distances, and distance and time are estimated. The
response says which method was used.
"""

from __future__ import annotations

import csv
import math
import re
from functools import lru_cache
from itertools import pairwise
from pathlib import Path

import requests
from pydantic import BaseModel, Field

from app.telemetry import failure, stage

ROOT = Path(__file__).resolve().parents[1]
PLACE_META = ROOT / "data" / "places" / "place_meta.csv"
OSRM_TRIP = "https://router.project-osrm.org/trip/v1/driving/"
UA = "IslandTrailsStudentProject/0.1 (NIBM HND Data Science student project)"
ROAD_FACTOR = 1.35          # roads are longer than straight lines (estimate only)
AVERAGE_KMH = 38            # typical Sri Lankan road speed (estimate only)
MAX_STOPS = 8
ROUTE_WORDS = re.compile(
    r"\b(route|routes|trip|itinerary|drive|driving|road trip|order|plan|travel between|"
    r"how do i get from|get from|from .+ to)\b", re.IGNORECASE)


class Stop(BaseModel):
    place_id: str
    place_name: str
    province: str
    lat: float
    lon: float


class Leg(BaseModel):
    from_id: str
    to_id: str
    distance_km: float
    duration_min: float


class Route(BaseModel):
    stops: list[Stop]                      # in visiting order
    legs: list[Leg] = Field(default_factory=list)
    distance_km: float = 0.0
    duration_min: float = 0.0
    geometry: list[list[float]] = Field(default_factory=list)   # [[lat, lon], ...]
    method: str = "osrm"                   # osrm | estimate


# ---- places ----

def _norm(text: str) -> str:
    text = re.sub(r"[^a-z0-9 ]+", " ", text.lower())
    return " ".join(_singular(w) for w in text.split())


def _singular(word: str) -> str:
    """Rough plural -> singular, so "Nine Arches" matches "Nine Arch"."""
    if len(word) > 4 and word.endswith(("ches", "shes", "sses", "xes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


@lru_cache(maxsize=1)
def load_places(path: Path = PLACE_META) -> dict[str, Stop]:
    """place_id -> Stop, for places that have coordinates."""
    places: dict[str, Stop] = {}
    if not path.exists():
        return places
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            try:
                lat, lon = float(row["latitude"]), float(row["longitude"])
            except (KeyError, TypeError, ValueError):
                continue
            places[row["place_id"]] = Stop(place_id=row["place_id"], place_name=row["place_name"],
                                           province=row.get("province", ""), lat=lat, lon=lon)
    return places


# Everyday names people use for some of our places (place_id -> extra names)
ALIASES = {
    "CEN-01": ["kandy", "dalada maligawa", "sri dalada maligawa"],
    "CEN-03": ["sri pada", "sripada"],
    "CEN-11": ["nuwara eliya"],
    "STH-01": ["galle"],
    "NTH-01": ["jaffna"],
    "UVA-01": ["ella", "nine arches"],
    "NTH-02": ["nallur"],
}
# Words too common to identify a place on their own
GENERIC = {
    "temple", "national", "park", "falls", "fort", "museum", "botanical", "garden", "gardens",
    "lighthouse", "vihara", "viharaya", "maha", "raja", "statue", "buddha", "forest", "reserve",
    "mountain", "range", "lake", "rock", "cave", "springs", "spring", "castle", "elephant",
    "orphanage", "devalaya", "head", "folk", "maritime", "zoological", "royal", "sri", "lanka",
    "kovil", "bridge", "plains", "tower", "beach",
}


def _names(stop: Stop) -> tuple[set[str], set[str]]:
    """(strong names, weak names). Weak = the town in brackets, e.g. "(Galle)"."""
    raw = stop.place_name
    strong = {raw, raw.split(",")[0], re.sub(r"\(.*?\)", "", raw)}
    strong.update(ALIASES.get(stop.place_id, []))
    weak = set(re.findall(r"\((.*?)\)", raw))

    def clean(names: set[str]) -> set[str]:
        return {n for n in (_norm(x) for x in names) if len(n) >= 4}

    return clean(strong), clean(weak) - clean(strong)


def _key_words(places: dict[str, Stop]) -> dict[str, str]:
    """Distinctive word -> place_id, for words that belong to exactly one place."""
    owners: dict[str, set[str]] = {}
    for stop in places.values():
        for word in _norm(re.sub(r"\(.*?\)", "", stop.place_name)).split():
            if len(word) >= 5 and word not in GENERIC:
                owners.setdefault(word, set()).add(stop.place_id)
    return {w: next(iter(ids)) for w, ids in owners.items() if len(ids) == 1}


def find_places(text: str, places: dict[str, Stop] | None = None) -> list[Stop]:
    """Places named in the text, in the order they are mentioned.

    Matches full names, everyday aliases ("Kandy"), the parts of names like
    "Lake Gregory (Nuwara Eliya)", and distinctive single words ("Dambulla").
    """
    places = load_places() if places is None else places
    hay = f" {_norm(text)} "
    first_seen: dict[str, int] = {}
    names = {pid: _names(stop) for pid, stop in places.items()}
    taken = {n for strong, _ in names.values() for n in strong}
    for pid, (strong, weak) in names.items():
        # a bracketed town counts only when no place is called that outright
        for name in strong | (weak - taken):
            pos = hay.find(f" {name} ")
            if pos >= 0:
                first_seen[pid] = min(pos, first_seen.get(pid, pos))
    for word, place_id in _key_words(places).items():
        pos = hay.find(f" {word} ")
        if pos >= 0 and place_id not in first_seen and word not in taken:
            first_seen[place_id] = pos
    return [places[pid] for pid, _ in sorted(first_seen.items(), key=lambda x: x[1])]


def in_sri_lanka_bounds(lat: float, lon: float) -> bool:
    """Sri Lanka with a little sea around it."""
    return 5.7 <= lat <= 10.0 and 79.4 <= lon <= 82.1


def is_route_question(text: str) -> bool:
    return bool(ROUTE_WORDS.search(text))


# ---- routing ----

def haversine_km(a: Stop, b: Stop) -> float:
    r = 6371.0
    p1, p2 = math.radians(a.lat), math.radians(b.lat)
    dp, dl = p2 - p1, math.radians(b.lon - a.lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def _path_length(order: list[int], dist: list[list[float]]) -> float:
    return sum(dist[order[i]][order[i + 1]] for i in range(len(order) - 1))


def best_order(stops: list[Stop]) -> list[int]:
    """Visiting order starting at stops[0]: nearest neighbour improved with 2-opt."""
    n = len(stops)
    dist = [[haversine_km(a, b) for b in stops] for a in stops]
    order, left = [0], set(range(1, n))
    while left:
        nxt = min(left, key=lambda j: dist[order[-1]][j])
        order.append(nxt)
        left.remove(nxt)
    improved = True
    while improved:
        improved = False
        for i in range(1, n - 1):
            for k in range(i + 1, n):
                candidate = order[:i] + order[i:k + 1][::-1] + order[k + 1:]
                if _path_length(candidate, dist) + 1e-9 < _path_length(order, dist):
                    order, improved = candidate, True
    return order


def estimate_route(stops: list[Stop]) -> Route:
    ordered = [stops[i] for i in best_order(stops)]
    legs = []
    for a, b in pairwise(ordered):
        km = haversine_km(a, b) * ROAD_FACTOR
        legs.append(Leg(from_id=a.place_id, to_id=b.place_id, distance_km=round(km, 1),
                        duration_min=round(km / AVERAGE_KMH * 60)))
    return Route(stops=ordered, legs=legs,
                 distance_km=round(sum(leg.distance_km for leg in legs), 1),
                 duration_min=round(sum(leg.duration_min for leg in legs)),
                 geometry=[[s.lat, s.lon] for s in ordered], method="estimate")


def osrm_route(stops: list[Stop], session: requests.Session | None = None) -> Route:
    """Best order on real roads, starting at stops[0]. Raises on any OSRM problem."""
    coords = ";".join(f"{s.lon:.6f},{s.lat:.6f}" for s in stops)
    http = session or requests
    resp = http.get(OSRM_TRIP + coords, timeout=15, headers={"User-Agent": UA}, params={
        "source": "first", "destination": "any", "roundtrip": "false",
        "geometries": "geojson", "overview": "full", "steps": "false"})
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") != "Ok" or not data.get("trips"):
        raise ValueError(f"OSRM answered {data.get('code')}")
    trip = data["trips"][0]
    order = sorted(range(len(stops)), key=lambda i: data["waypoints"][i]["waypoint_index"])
    ordered = [stops[i] for i in order]
    legs = [Leg(from_id=a.place_id, to_id=b.place_id,
                distance_km=round(leg["distance"] / 1000, 1),
                duration_min=round(leg["duration"] / 60))
            for a, b, leg in zip(ordered, ordered[1:], trip["legs"], strict=False)]
    geometry = [[lat, lon] for lon, lat in trip["geometry"]["coordinates"]]
    return Route(stops=ordered, legs=legs, distance_km=round(trip["distance"] / 1000, 1),
                 duration_min=round(trip["duration"] / 60), geometry=geometry, method="osrm")


def plan_route(stops: list[Stop], session: requests.Session | None = None) -> Route:
    if len(stops) < 2:
        raise ValueError("A route needs at least two places.")
    stops = stops[:MAX_STOPS]
    try:
        with stage("osrm"):
            return osrm_route(stops, session)
    except (requests.RequestException, ValueError, KeyError, IndexError) as exc:
        failure("ROUTING_FALLBACK", exception_type=type(exc).__name__)
        with stage("route_estimate"):
            return estimate_route(stops)


# ---- words ----

def _hours(minutes: float) -> str:
    h, m = divmod(round(minutes), 60)
    return f"{h} h {m} min" if h else f"{m} min"


def describe(route: Route) -> str:
    """Short answer text for the chat."""
    names = {s.place_id: s.place_name for s in route.stops}
    lines = ["Here's the best driving order:"]
    lines.append(f"1. **{route.stops[0].place_name}** (start)")
    for i, leg in enumerate(route.legs, start=2):
        lines.append(f"{i}. **{names[leg.to_id]}**, {leg.distance_km:g} km, about "
                     f"{_hours(leg.duration_min)}")
    total = f"Total: {route.distance_km:g} km, about {_hours(route.duration_min)} of driving"
    if route.method == "estimate":
        total += " (estimated: the road-routing service could not be reached)"
    else:
        total += " (road distances from OpenStreetMap via OSRM)"
    lines.append("")
    lines.append(total + ". Times are without stops or traffic.")
    return "\n".join(lines)
