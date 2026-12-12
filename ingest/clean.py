"""Text cleaning.

TODO(Abhimani): this is a minimal placeholder so the pipeline runs end to end.
Replace it on your branch feature/ingest-chunking (see your guide). Keep the
function name and signature: clean(text: str) -> str.
"""

import re

_REFS = re.compile(r"\[(?:\d+|[a-z]|citation needed|note \d+)\]", re.IGNORECASE)


def clean(text: str) -> str:
    """Remove reference marks like [12] and squeeze repeated whitespace."""
    text = _REFS.sub("", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
