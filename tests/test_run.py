"""Tests for the corpus-level clean-up in ingest/run.py."""

from ingest.run import remove_boilerplate


def _doc(url: str, text: str, source_type: str = "official") -> dict:
    return {"source_url": url, "source_type": source_type, "sections": [{"section": "Overview", "text": text}]}


def test_paragraph_repeated_on_three_pages_of_one_site_is_removed():
    promo = "Explore top attractions, hidden gems and unforgettable experiences."
    docs = [_doc(f"https://www.srilanka.travel/attractions/{i}", f"{promo}\nReal text about place number {i}, with enough words to keep it.")
            for i in range(3)]
    removed = remove_boilerplate(docs)
    assert removed == 3
    assert all(promo not in d["sections"][0]["text"] for d in docs)
    assert all("Real text about place" in d["sections"][0]["text"] for d in docs)


def test_wikipedia_text_is_never_removed():
    same = "Sri Lanka is an island country in South Asia, in the Indian Ocean."
    docs = [_doc(f"https://en.wikipedia.org/wiki/P{i}", same, "wikipedia") for i in range(4)]
    assert remove_boilerplate(docs) == 0
