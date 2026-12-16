"""Tests for ingest/pdf.py page cleaning (no real PDF needed)."""

from ingest.pdf import clean_pages

PLACES = ["Sigiriya", "Kandy", "Galle", "Yala", "Ella", "Jaffna", "Trincomalee", "Anuradhapura"]


def _body(place: str) -> str:
    return "\n".join([
        f"{place} received many visitors during the year.",
        f"Most visitors to {place} came from India and the United Kingdom.",
        f"Hotels near {place} reported higher occupancy than last year.",
        f"The busiest months for {place} were December and January.",
        f"Local guides in {place} were trained by the authority.",
    ])


def _page(n: int, place: str) -> str:
    return (
        "Sri Lanka Tourism Development Authority\nAnnual Statistical Report 2024\n"
        f"{_body(place)}\nPage {n} of 40"
    )


def test_repeating_header_and_footer_are_removed():
    pages = [_page(i, place) for i, place in enumerate(PLACES[:5], 1)]
    sections = clean_pages(pages)
    assert len(sections) == 5
    for s, place in zip(sections, PLACES, strict=False):
        assert "Development Authority" not in s["text"]
        assert "Annual Statistical Report" not in s["text"]
        assert "of 40" not in s["text"]
        assert s["text"].startswith(f"{place} received")
        assert s["text"].endswith("trained by the authority.")


def test_sections_are_named_by_page_number():
    pages = ["", _page(2, "Kandy"), _page(3, "Galle"), _page(4, "Yala")]
    assert [s["section"] for s in clean_pages(pages)] == ["page 2", "page 3", "page 4"]


def test_empty_and_tiny_pages_are_skipped():
    body = "Tourist arrivals in 2024 reached two million visitors from many markets."
    sections = clean_pages(["", "   ", "12", "Cover", body])
    assert sections == [{"section": "page 5", "text": body}]


def test_hyphenated_words_and_wrapped_lines_are_joined():
    page = (
        "The cultural triangle attracts inter-\nnational visitors and local\n"
        "pilgrims every year.\nNew paragraph starts here with enough text."
    )
    text = clean_pages([page])[0]["text"]
    assert "international visitors and local pilgrims every year." in text
    assert text.endswith("\nNew paragraph starts here with enough text.")


def test_line_repeated_on_few_pages_is_kept():
    pages = [f"Visitor numbers\n{_body(place)}" for place in PLACES[:2]]
    pages += [f"Hotel numbers {place}\n{_body(place)}" for place in PLACES[2:8]]
    texts = [s["text"] for s in clean_pages(pages)]
    assert texts[0].startswith("Visitor numbers")


def test_page_number_inside_text_is_kept():
    lines = _body("Kandy").split("\n")
    page = "\n".join([*lines[:3], "1234", *lines[3:], "More text here.", "Last line."])
    assert "1234" in clean_pages([page])[0]["text"]
