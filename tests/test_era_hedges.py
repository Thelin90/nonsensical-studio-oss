from domain.era import unhedged

ERA = {
    "events": [{"id": "e4", "certainty": "legend"}, {"id": "e6", "certainty": "documented"}],
    "lines": {"1": ["e4"], "2": ["e4"], "3": ["e6"], "4": ["e4"]},
}


def test_a_legend_needs_a_hedge() -> None:
    lines = ["How does a dog outrank his owner?", "Caught by an officer, Stubby saluted.", "He was gassed.",
             "Caught by an officer, Stubby, the story goes, saluted."]  # fmt: skip
    found = unhedged(ERA, lines)
    assert len(found) == 1 and found[0].startswith("line 2")
