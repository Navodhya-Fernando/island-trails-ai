"""Guide අයියා's regions: colours, greeting and a drawn scene for each province.

Everything here is hand-drawn SVG (no photos). The page colours follow the selected
province through CSS variables, see region_css().
"""

from __future__ import annotations

import math
from html import escape

# code: (English name, native name, greeting, Guide Aiya's line, palette)
# palette: page tint, accent (buttons), deep (text/near hills), far, mid, sun, sky
REGIONS: dict[str, dict] = {
    "ALL": {
        "name": "All of Sri Lanka", "native": "ශ්‍රී ලංකාව · இலங்கை",
        "greet": "ආයුබෝවන්!",
        "line": "Pick a region and I'll take you there. Temples, beaches, hills, "
                "wildlife: ask me anything.",
        "c": ("#e6f1ef", "#0e6a6f", "#0b3d40", "#9ccfc9", "#3f9a92", "#f2b33d", "#cfe9e5"),
    },
    "CEN": {
        "name": "Central", "native": "මධ්‍යම පළාත",
        "greet": "ආයුබෝවන්!",
        "line": "Hill country: Kandy's Temple of the Tooth, tea estates and misty "
                "Nuwara Eliya.",
        "c": ("#e7f2e6", "#1f6b3f", "#123d25", "#a9d3a2", "#4f9a5a", "#e3a31b", "#d7ecd3"),
    },
    "NCP": {
        "name": "North Central", "native": "උතුරු මැද පළාත",
        "greet": "ආයුබෝවන්!",
        "line": "The ancient kingdoms: Anuradhapura's great dagobas, Polonnaruwa "
                "and the old tanks.",
        "c": ("#f6ebe0", "#a8452a", "#5b2414", "#e9c6a6", "#c98a5e", "#f0a63a", "#f5ddc6"),
    },
    "STH": {
        "name": "Southern", "native": "දකුණු පළාත",
        "greet": "ආයුබෝවන්!",
        "line": "The southern coast: Galle Fort, stilt fishermen, whales off "
                "Mirissa and Yala's leopards.",
        "c": ("#e2f1f6", "#0a6f99", "#073b52", "#8fd0e6", "#2c97bf", "#f47b4f", "#cde9f3"),
    },
    "UVA": {
        "name": "Uva", "native": "ඌව පළාත",
        "greet": "ආයුබෝවන්!",
        "line": "Waterfalls and mountains: Ella Rock, Nine Arches Bridge and "
                "Ravana Falls.",
        "c": ("#e8ecf8", "#3a56a0", "#1d2b57", "#b3c1e8", "#6880c4", "#f2b54b", "#dbe2f6"),
    },
    "WST": {
        "name": "Western", "native": "බස්නාහිර පළාත",
        "greet": "ආයුබෝවන්!",
        "line": "Colombo and the west coast: the Lotus Tower, Galle Face Green "
                "and Kelaniya temple.",
        "c": ("#efe9f6", "#6b2c91", "#2e1442", "#cdb6e3", "#9361b8", "#ef6f9a", "#e6dbf2"),
    },
    "NWP": {
        "name": "North Western", "native": "වයඹ පළාත",
        "greet": "ආයුබෝවන්!",
        "line": "Coconut country: endless palm groves, Kalpitiya's lagoon and "
                "Yapahuwa rock.",
        "c": ("#eef4e2", "#5a7d1e", "#2c3f0c", "#cfe0a6", "#8fb145", "#f1b928", "#e3eecb"),
    },
    "SAB": {
        "name": "Sabaragamuwa", "native": "සබරගමුව පළාත",
        "greet": "ආයුබෝවන්!",
        "line": "Rainforest and gems: Sinharaja, Ratnapura's gem pits and the "
                "climb to Sri Pada.",
        "c": ("#e4f1ea", "#a3214c", "#123a26", "#9fcdb2", "#2f7c55", "#e9b43c", "#d3e9dc"),
    },
    "NTH": {
        "name": "Northern", "native": "வட மாகாணம்",
        "greet": "வணக்கம்!",
        "line": "Jaffna and the north: Nallur Kandaswamy Kovil, palmyra palms and "
                "quiet islands.",
        "c": ("#faecd9", "#c0500f", "#5a2306", "#f0c48f", "#d98a3c", "#e9a91c", "#f8dfbe"),
    },
    "EST": {
        "name": "Eastern", "native": "கிழக்கு மாகாணம் · නැගෙනහිර පළාත",
        "greet": "வணக்கம்! ආයුබෝවන්!",
        "line": "The east coast: Trincomalee, Pasikudah's calm bay and Batticaloa's "
                "lagoon.",
        "c": ("#ddf3ef", "#00806f", "#04403a", "#93d9cd", "#2aa594", "#f4b93f", "#c6ece5"),
    },
}

# ---- drawing helpers (viewBox 0 0 800 150) ----


def _coconut(x: float, base: float, h: float, lean: float, fill: str) -> str:
    tx, ty = x + lean, base - h
    trunk = (f'<path d="M{x} {base} Q{x + lean * 0.3} {base - h * 0.6} {tx} {ty}" '
             f'stroke="{fill}" stroke-width="4" fill="none" stroke-linecap="round"/>')
    fronds = "".join(
        f'<path d="M{tx} {ty} q{dx * 0.5} {dy - 10} {dx} {dy}" stroke="{fill}" '
        f'stroke-width="3" fill="none" stroke-linecap="round"/>'
        for dx, dy in ((-26, 10), (-18, 18), (24, 8), (18, 18), (-6, 20), (8, -6), (-12, -4))
    )
    return trunk + fronds


def _palmyra(x: float, base: float, h: float, fill: str) -> str:
    """Straight trunk with a round crown of fan leaves."""
    ty = base - h
    leaves = "".join(
        f'<path d="M{x} {ty} l{14 * math.cos(a):.1f} {14 * math.sin(a):.1f}" '
        f'stroke="{fill}" stroke-width="3.2" stroke-linecap="round"/>'
        for a in (math.radians(d) for d in range(-180, 181, 24))
    )
    return (f'<path d="M{x} {base} L{x} {ty}" stroke="{fill}" stroke-width="4"/>'
            f'{leaves}<circle cx="{x}" cy="{ty}" r="4" fill="{fill}"/>')


def _dagoba(x: float, base: float, w: float, fill: str) -> str:
    r = w / 2
    return (f'<rect x="{x - r - 8}" y="{base - 8}" width="{w + 16}" height="8" fill="{fill}"/>'
            f'<path d="M{x - r} {base - 8} A{r} {r * 0.95} 0 0 1 {x + r} {base - 8}Z" '
            f'fill="{fill}"/>'
            f'<rect x="{x - w * 0.12}" y="{base - 8 - r * 0.95 - 10}" width="{w * 0.24}" '
            f'height="11" fill="{fill}"/>'
            f'<path d="M{x - w * 0.08} {base - 8 - r * 0.95 - 10} L{x} '
            f'{base - 8 - r * 0.95 - 10 - w * 0.55} L{x + w * 0.08} '
            f'{base - 8 - r * 0.95 - 10}Z" fill="{fill}"/>')


def _waves(y: float, colour: str) -> str:
    return (f'<path d="M0 {y} q25 -6 50 0 t50 0 t50 0 t50 0 t50 0 t50 0 t50 0 t50 0 '
            f't50 0 t50 0 t50 0 t50 0 t50 0 t50 0 t50 0 t50 0" stroke="{colour}" '
            'stroke-width="2" fill="none" opacity=".7"/>')


def _scene_body(code: str, far: str, mid: str, deep: str, sun: str) -> str:
    sea = f'<rect x="0" y="118" width="800" height="32" fill="{mid}" opacity=".55"/>'
    if code == "CEN":
        rows = "".join(
            f'<path d="M{330 + i * 26} 150 q40 -30 120 -36" stroke="{deep}" '
            'stroke-width="2" fill="none" stroke-dasharray="3 5" opacity=".5"/>'
            for i in range(8))
        return (f'<circle cx="250" cy="34" r="20" fill="{sun}"/>'
                f'<path d="M0 90 Q120 40 260 80 T520 60 T800 78 V150 H0Z" fill="{far}"/>'
                f'<path d="M0 120 Q150 80 330 110 T640 95 T800 108 V150 H0Z" fill="{mid}"/>'
                f"{rows}"
                f'<path d="M560 150 V112 H660 V150Z M550 112 L610 92 L670 112Z '
                f'M575 92 L610 78 L645 92Z" fill="{deep}"/>'
                f'<path d="M0 150 Q120 128 260 140 T520 136 V150Z" fill="{deep}"/>')
    if code == "NCP":
        return (f'<circle cx="150" cy="44" r="20" fill="{sun}"/>'
                f'<path d="M0 104 Q200 92 400 100 T800 98 V150 H0Z" fill="{far}"/>'
                f"{_dagoba(420, 118, 120, deep)}{_dagoba(640, 118, 60, mid)}"
                f"{_dagoba(220, 118, 44, mid)}"
                f'<rect x="0" y="118" width="800" height="32" fill="{mid}" opacity=".45"/>'
                f"{_waves(132, deep)}")
    if code == "STH":
        stilts = "".join(
            f'<path d="M{x} 140 V108 M{x - 8} 116 H{x + 8}" stroke="{deep}" '
            f'stroke-width="3"/><circle cx="{x}" cy="102" r="5" fill="{deep}"/>'
            for x in (300, 345, 390))
        return (f'<circle cx="520" cy="64" r="26" fill="{sun}"/>{sea}{_waves(128, deep)}'
                f'<path d="M560 118 Q680 100 800 104 V150 H560Z" fill="{far}"/>'
                f'<path d="M700 108 V50 L708 42 L716 50 V108Z" fill="{deep}"/>'
                f'<rect x="702" y="40" width="12" height="6" fill="{sun}"/>'
                f"{stilts}{_coconut(80, 150, 90, 30, deep)}{_coconut(140, 150, 70, 20, deep)}")
    if code == "UVA":
        arches = "".join(
            f'<path d="M{430 + i * 34} 132 v-14 a14 14 0 0 1 28 0 v14" '
            f'stroke="{deep}" stroke-width="5" fill="none"/>' for i in range(9))
        return (f'<circle cx="180" cy="36" r="18" fill="{sun}"/>'
                f'<path d="M0 120 L90 30 L170 90 L260 18 L360 100 L450 60 L560 110 '
                f'L660 40 L800 104 V150 H0Z" fill="{far}"/>'
                f'<path d="M0 150 V96 Q60 70 120 86 L150 150Z" fill="{mid}"/>'
                f'<path d="M190 150 V70 L232 56 L262 62 L300 150Z" fill="{mid}" '
                'opacity=".9"/>'
                f'<path d="M232 60 V150 M244 60 V150 M256 64 V150" stroke="#ffffff" '
                'stroke-width="5" opacity=".9" stroke-dasharray="14 6"/>'
                f'<rect x="420" y="112" width="330" height="7" fill="{deep}"/>{arches}')
    if code == "WST":
        blocks = [(40, 70), (80, 92), (130, 58), (170, 84), (220, 66), (520, 80), (560, 54),
                  (610, 96), (660, 62), (710, 88)]
        city = "".join(f'<rect x="{x}" y="{150 - h}" width="38" height="{h}" fill="{far}"/>'
                       for x, h in blocks)
        return (f'<circle cx="460" cy="40" r="18" fill="{sun}" opacity=".9"/>{city}'
                f'<path d="M378 150 L386 40 L394 150Z" fill="{deep}"/>'
                f'<path d="M370 52 Q386 20 402 52 Q394 46 386 56 Q378 46 370 52Z" '
                f'fill="{sun}"/>'
                f'<path d="M386 40 V8" stroke="{deep}" stroke-width="3"/>'
                f'<rect x="0" y="132" width="800" height="18" fill="{mid}"/>'
                f"{_waves(140, '#ffffff')}")
    if code == "NWP":
        palms = "".join(_coconut(x, 140, h, lean, deep if i % 2 else mid)
                        for i, (x, h, lean) in enumerate(
                            [(60, 80, 14), (130, 100, -10), (210, 70, 18), (290, 95, 8),
                             (370, 75, -14), (450, 105, 12), (690, 85, -18), (760, 70, 10)]))
        return (f'<circle cx="590" cy="48" r="22" fill="{sun}"/>'
                f'<path d="M500 150 Q560 120 680 126 T800 122 V150Z" fill="{mid}" '
                'opacity=".6"/>'
                f'<path d="M0 140 H800 V150 H0Z" fill="{far}"/>{palms}')
    if code == "SAB":
        canopy = "".join(f'<circle cx="{x}" cy="{136 - (x * 7) % 18}" r="{22 + (x % 3) * 6}" '
                         f'fill="{deep if x % 2 else mid}"/>' for x in range(0, 820, 34))
        return (f'<circle cx="160" cy="40" r="16" fill="{sun}"/>'
                f'<path d="M300 150 L470 22 L640 150Z" fill="{far}"/>'
                f'<path d="M462 28 L470 22 L478 28" stroke="#ffffff" stroke-width="3" '
                'fill="none"/>'
                f'<path d="M0 110 Q200 90 400 112 T800 104" stroke="#ffffff" '
                'stroke-width="10" opacity=".35" fill="none"/>'
                f"{canopy}")
    if code == "NTH":
        gopuram = "".join(
            f'<rect x="{500 + i * 10}" y="{130 - (i + 1) * 16}" width="{120 - i * 20}" '
            f'height="16" fill="{deep if i % 2 else mid}"/>' for i in range(5))
        palms = "".join(_palmyra(x, 140, h, deep)
                        for x, h in [(70, 80), (130, 96), (200, 70), (300, 88), (700, 92),
                                     (760, 74)])
        return (f'<circle cx="400" cy="46" r="22" fill="{sun}"/>'
                f'<rect x="0" y="130" width="800" height="20" fill="{far}"/>'
                f'{gopuram}<path d="M548 50 h24 l-12 -14z" fill="{sun}"/>'
                f'<rect x="530" y="130" width="60" height="20" fill="{deep}"/>{palms}')
    if code == "EST":
        return (f'<circle cx="320" cy="50" r="24" fill="{sun}"/>{sea}{_waves(132, deep)}'
                f'<path d="M0 150 V70 Q30 60 70 74 L120 118 L120 150Z" fill="{deep}"/>'
                f'<path d="M40 70 V54 h12 v16" fill="{deep}"/>'
                f'<path d="M560 118 Q680 104 800 110 V150 H560Z" fill="{far}"/>'
                f'<path d="M630 112 a22 22 0 0 1 44 0Z" fill="{mid}"/>'
                f'<rect x="690" y="60" width="8" height="52" fill="{mid}"/>'
                f'<path d="M688 60 L694 48 L700 60Z" fill="{mid}"/>'
                f'<path d="M740 112 V70 h10 v42" fill="{deep}"/>'
                f"{_coconut(470, 150, 60, 18, deep)}")
    # ALL: rock fortress, dagoba, palms and the sea
    return (f'<circle cx="610" cy="44" r="22" fill="{sun}"/>{sea}{_waves(132, deep)}'
            f'<path d="M120 120 C130 70 160 52 210 50 L270 52 C300 56 310 90 318 120Z" '
            f'fill="{mid}"/>{_dagoba(440, 120, 70, deep)}'
            f"{_coconut(700, 150, 90, -24, deep)}{_coconut(750, 150, 70, -12, deep)}")


def scene_svg(code: str) -> str:
    r = REGIONS.get(code, REGIONS["ALL"])
    _, _, deep, far, mid, sun, sky = r["c"]
    return (
        '<svg class="it-scene-art" viewBox="0 0 800 150" preserveAspectRatio="xMidYMax slice"'
        ' aria-hidden="true">'
        f'<rect width="800" height="150" fill="{sky}"/>'
        f"{_scene_body(code if code in REGIONS else 'ALL', far, mid, deep, sun)}</svg>"
    )


def scene_html(code: str | None) -> str:
    code = code if code in REGIONS else "ALL"
    r = REGIONS[code]
    return (
        f'<section class="it-scene" data-region="{code}">{scene_svg(code)}'
        f'<div class="it-scene-text"><p class="it-native">{escape(r["native"])}</p>'
        f'<p class="it-say"><span class="it-greet">{escape(r["greet"])}</span> '
        f'{escape(r["line"])}</p></div></section>'
    )


def region_css() -> str:
    """Page colours that follow the selected province (needs :has, all current browsers)."""
    rules = []
    for code, r in REGIONS.items():
        tint, accent, deep, _far, _mid, sun, _sky = r["c"]
        rules.append(
            f'.gradio-container:has(.it-scene[data-region="{code}"]){{'
            f"--it-tint:{tint};--it-accent:{accent};--it-deep:{deep};--it-sun:{sun};}}"
        )
    return "\n".join(rules)
