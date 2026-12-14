from ingest.clean import clean


def test_remove_references():
    assert clean("History [12]") == "History"


def test_remove_edit_line():
    assert clean("History\nEdit") == "History"


def test_remove_extra_whitespace():
    assert clean("Ancient   city\n\n\nHistory") == "Ancient city\n\nHistory"