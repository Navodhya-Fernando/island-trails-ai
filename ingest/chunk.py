"""Chunking: split a document's sections into contract chunks.

TODO(Abhimani): minimal placeholder so the pipeline runs end to end. Improve it on
feature/ingest-chunking (sizes, overlap, sentence boundaries). Keep the signature:
chunk_document(doc: dict, start: int = 1) -> list[dict], returning dicts that match
app.schemas.Chunk.
"""

from ingest.clean import clean

MAX_CHARS = 2000
OVERLAP_CHARS = 200


def _split(text: str) -> list[str]:
    """Split on paragraph breaks into pieces of at most MAX_CHARS with a small overlap."""
    paras = [p.strip() for p in text.split("\n") if p.strip()]
    pieces, current = [], ""
    for para in paras:
        if current and len(current) + len(para) + 1 > MAX_CHARS:
            pieces.append(current)
            current = current[-OVERLAP_CHARS:] + "\n" + para
        else:
            current = f"{current}\n{para}" if current else para
        while len(current) > MAX_CHARS:            # one very long paragraph
            pieces.append(current[:MAX_CHARS])
            current = current[MAX_CHARS - OVERLAP_CHARS:]
    if current.strip():
        pieces.append(current)
    return pieces


def chunk_document(doc: dict, start: int = 1) -> list[dict]:
    """Return contract chunks for one document. `start` keeps chunk numbers unique per place + source type."""
    chunks, n = [], start
    for sec in doc["sections"]:
        for piece in _split(clean(sec["text"])):
            chunks.append({
                "chunk_id": f"{doc['place_id']}-{doc['source_type']}-{n:03d}",
                "place_id": doc["place_id"],
                "place_name": doc["place_name"],
                "province": doc["province"],
                "source_type": doc["source_type"],
                "source_url": doc["source_url"],
                "title": doc["title"],
                "section": sec["section"],
                "format": doc["format"],
                "date_downloaded": doc["date_downloaded"],
                "text": piece,
            })
            n += 1
    return chunks
