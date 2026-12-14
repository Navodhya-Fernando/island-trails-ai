from ingest.clean import clean


def test_remove_references():
    assert clean("History [12]") == "History"


def test_remove_edit_line():
    assert clean("History\nEdit") == "History"


def test_remove_extra_whitespace():
    assert clean("Ancient   city\n\n\nHistory") == "Ancient city\n\nHistory"

def test_remove_letter_footnotes():
    assert clean("Built in 477 CE.[a] It is a fortress.[b]") == "Built in 477 CE. It is a fortress."


def test_keep_normal_brackets():
    assert clean("Entry fee (foreigners) [see below]") == "Entry fee (foreigners) [see below]"
