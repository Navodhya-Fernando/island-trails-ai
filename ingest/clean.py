
"""Text cleaning utilities."""

import re

_REFS = re.compile(
    r"\[(?:\d+|[a-z]|citation needed|note \d+)\]",  # [12], [a], [citation needed]
    re.IGNORECASE,
)

_REMOVE_LINES = [
    re.compile(r"^\s*edit\s*$", re.IGNORECASE),
    re.compile(r"^\s*(jump to navigation|jump to search)\s*$", re.IGNORECASE),
    re.compile(r"^\s*(main menu|personal tools)\s*$", re.IGNORECASE),
]

_COOKIE_PHRASES = [
    "we use cookies",
    "accept all cookies",
    "cookie preferences",
    "manage cookie settings",
]


def clean(text: str) -> str:
    """Remove unwanted references, navigation and cookie notices."""

    if not text:
        return ""

    lines = text.splitlines()
    cleaned_lines = []

    for line in lines:
        line = line.strip()

        if any(pattern.match(line) for pattern in _REMOVE_LINES):
            continue

        if any(phrase in line.lower() for phrase in _COOKIE_PHRASES):
            continue

        cleaned_lines.append(line)

    text = "\n".join(cleaned_lines)
    text = _REFS.sub("", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()
