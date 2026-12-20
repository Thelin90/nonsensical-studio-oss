from nonsensical_studio.domain.script.era import line_brief, problems, unhedged


def test_era_dossier_needs_sources_and_every_line_tied_to_an_event() -> None:
    era = {
        "events": [
            {
                "id": "e1",
                "date": "1918-04-20",
                "place": "Seicheprey",
                "people": ["Stubby"],
                "fact": "wounded by grenade shrapnel",
                "certainty": "documented",
                "sources": ["u"],
            }
        ],
        "characters": [{"name": "Stubby", "look": "brindle bull terrier, white chest", "sources": ["u"]}],
        "places": [
            {"name": "Seicheprey", "show": ["muddy shell-torn trench"], "never": ["clean walls"], "sources": ["u"]}
        ],
        "dress": [
            {
                "who": "US soldiers 1918",
                "show": ["olive drab wool, Brodie helmet"],
                "never": ["red armbands"],
                "sources": ["u"],
            }
        ],
        "mood": [{"where": "Seicheprey", "show": ["smoke and debris"], "sources": ["u"]}],
        "myths": [{"claim": "made sergeant", "verdict": "legend", "say": "the story goes", "sources": ["u"]}],
        "never": ["swastikas"],
        "lines": {"1": ["e1"]},
    }
    assert problems(era, 1) == []
    assert problems(era, 2) == ["line 2 is tied to no event (every line needs a sourced fact)"]
    assert "events: 'e1' has no source" in problems({**era, "events": [{**era["events"][0], "sources": []}]}, 1)
    brief = line_brief(era, 1)
    assert "Stubby: brindle bull terrier, white chest" in brief["show"]
    assert "muddy shell-torn trench" in brief["show"] and "smoke and debris" in brief["show"]
    assert {"red armbands", "clean walls", "swastikas"} <= set(brief["never"])


ERA = {
    "events": [{"id": "e4", "certainty": "legend"}, {"id": "e6", "certainty": "documented"}],
    "lines": {"1": ["e4"], "2": ["e4"], "3": ["e6"], "4": ["e4"]},
}


def test_a_legend_needs_a_hedge() -> None:
    lines = ["How does a dog outrank his owner?", "Caught by an officer, Stubby saluted.", "He was gassed.",
             "Caught by an officer, Stubby, the story goes, saluted."]  # fmt: skip
    found = unhedged(ERA, lines)
    assert len(found) == 1 and found[0].startswith("line 2")
