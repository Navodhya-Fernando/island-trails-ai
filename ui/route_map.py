"""Live route map for the chat screen (Leaflet + OpenStreetMap tiles).

Gradio does not run <script> tags inside gr.HTML, so the map code is loaded once in
the page <head> (MAP_HEAD). It watches the page for `.it-map` placeholders and
turns each one into an interactive map: road line, numbered stops, pan and zoom.
Map data (c) OpenStreetMap contributors.
"""

from __future__ import annotations

import json
from html import escape

LEAFLET = "https://unpkg.com/leaflet@1.9.4/dist/"

MAP_HEAD = f"""
<link rel="stylesheet" href="{LEAFLET}leaflet.css" crossorigin="">
<script src="{LEAFLET}leaflet.js" crossorigin=""></script>
<script>
(function () {{
  function draw(el) {{
    if (el._itMap) return;
    if (!window.L) {{ setTimeout(function () {{ draw(el); }}, 300); return; }}
    var r = JSON.parse(el.getAttribute("data-route"));
    var accent = getComputedStyle(el).getPropertyValue("--it-accent").trim() || "#0e6a6f";
    var map = L.map(el, {{ scrollWheelZoom: false, zoomControl: true }});
    L.tileLayer("https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png", {{
      maxZoom: 18, attribution: "&copy; OpenStreetMap contributors"
    }}).addTo(map);
    var line = L.polyline(r.geometry, {{ color: accent, weight: 5, opacity: 0.9,
                                          className: "it-route-line", dashArray: r.estimated ? "8 8" : null }}).addTo(map);
    r.stops.forEach(function (s, i) {{
      L.marker([s.lat, s.lon], {{ icon: L.divIcon({{ className: "it-pin",
        html: "<span>" + (i + 1) + "</span>", iconSize: [30, 30], iconAnchor: [15, 15] }}) }})
        .addTo(map).bindTooltip(s.place_name, {{ direction: "top", offset: [0, -14] }});
    }});
    map.fitBounds(line.getBounds(), {{ padding: [36, 36] }});
    el._itMap = map;
    setTimeout(function () {{ map.invalidateSize(); map.fitBounds(line.getBounds(), {{ padding: [36, 36] }}); }}, 250);
  }}
  function scan() {{ document.querySelectorAll(".it-map[data-route]").forEach(draw); }}
  new MutationObserver(scan).observe(document.documentElement, {{ childList: true, subtree: true }});
  window.addEventListener("load", scan);
}})();
</script>
"""


def _hours(minutes: float) -> str:
    h, m = divmod(round(minutes), 60)
    return f"{h} h {m} min" if h else f"{m} min"


def map_html(route: dict | None) -> str:
    """Map card for a route returned by the API, or "" when there is none."""
    if not route or len(route.get("stops", [])) < 2:
        return ""
    data = {
        "stops": [{"place_name": s["place_name"], "lat": s["lat"], "lon": s["lon"]}
                  for s in route["stops"]],
        "geometry": route.get("geometry") or [[s["lat"], s["lon"]] for s in route["stops"]],
        "estimated": route.get("method") != "osrm",
    }
    stops = " → ".join(escape(s["place_name"]) for s in route["stops"])
    how = ("Road route from OpenStreetMap (OSRM)" if route.get("method") == "osrm"
           else "Rough estimate: straight lines, not road directions")
    return (
        '<section class="it-map-card">'
        f'<div class="it-map" data-route="{escape(json.dumps(data), quote=True)}" '
        f'role="img" aria-label="Map of the route: {stops}"></div>'
        f'<p class="it-map-meta"><strong>{route.get("distance_km", 0):g} km</strong> · '
        f'about {_hours(route.get("duration_min", 0))} · {how}</p></section>'
    )
