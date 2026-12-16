"""Guide අයියා, the character: poses, speech bubble and the CSS that draws him.

Poses live in ui/assets/guide/<pose>.webp. A regional outfit can be added as
ui/assets/guide/<REGION>/<pose>.webp (for example guide/NTH/waving.webp); when that
province is selected it replaces the default picture, and any missing pose falls
back to the default one.
"""

from __future__ import annotations

import base64
from html import escape
from pathlib import Path

from ui.messages import GUIDE_MESSAGES
from ui.regions import REGIONS

GUIDE_DIR = Path(__file__).with_name("assets") / "guide"
POSES = ("waving", "phone", "pointing", "thumbs-up")
POSE_LABEL = {
    "waving": "waving hello",
    "phone": "checking his phone",
    "pointing": "pointing at the answer",
    "thumbs-up": "giving a thumbs up",
}


def _data_uri(path: Path) -> str:
    return "data:image/webp;base64," + base64.b64encode(path.read_bytes()).decode()


def guide_css(folder: Path = GUIDE_DIR) -> str:
    """Embed the pose pictures once, so switching pose only swaps a class."""
    rules = []
    for pose in POSES:
        path = folder / f"{pose}.webp"
        if path.exists():
            rules.append(f'.it-guide[data-pose="{pose}"] .it-guide-img'
                         f'{{background-image:url("{_data_uri(path)}")}}')
    for region in REGIONS:
        for pose in POSES:
            path = folder / region / f"{pose}.webp"
            if path.exists():
                rules.append(
                    f'.gradio-container:has(.it-wall[data-region="{region}"]) '
                    f'.it-guide[data-pose="{pose}"] .it-guide-img'
                    f'{{background-image:url("{_data_uri(path)}")}}')
    avatar = folder / "avatar.webp"
    if avatar.exists():
        rules.append(f'.it-avatar{{background-image:url("{_data_uri(avatar)}")}}')
    return "\n".join(rules)


def guide_html(pose: str, message: str, thinking: bool = False) -> str:
    """The character plus what he is saying. `message` is plain text."""
    pose = pose if pose in POSES else "waving"
    dots = '<span class="it-dots" aria-hidden="true"><i></i><i></i><i></i></span>' \
        if thinking else ""
    return (
        f'<div class="it-guide" data-pose="{pose}" aria-live="polite">'
        f'<div class="it-bubble">{escape(message)}{dots}</div>'
        f'<div class="it-guide-img" role="img" '
        f'aria-label="Guide අයියා {POSE_LABEL[pose]}"></div></div>'
    )


def region_message(code: str | None) -> str:
    r = REGIONS.get(code or "ALL", REGIONS["ALL"])
    if code in (None, "", "ALL"):
        return f"{r['greet']} I'm Guide අයියා. Choose a region or ask about travel in Sri Lanka."
    return f"{r['greet']} Welcome to {r['native']}. {r['line']}"


def welcome() -> str:
    return guide_html("waving", region_message("ALL"))


def thinking() -> str:
    return for_state("searching")


def answered(refused: bool) -> str:
    return for_state("unavailable" if refused else "answer")


def route_ready(stops: int) -> str:
    return guide_html("pointing", f"Here's your route with {stops} stops. "
                                  "Drag the map or hover a pin for its name.")


def ask_start() -> str:
    return guide_html("waving", "Tell me where you're starting from, "
                                "and I'll draw the way on the map.")


def ready() -> str:
    return guide_html("thumbs-up", "Fresh start. Where shall we go next?")


def for_state(state: str) -> str:
    """One consistent companion message per response state."""
    pose, message = GUIDE_MESSAGES.get(state, GUIDE_MESSAGES["info"])
    return guide_html(pose, message, thinking=state == "searching")
