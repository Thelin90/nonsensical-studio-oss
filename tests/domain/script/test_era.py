from nonsensical_studio.domain.script.era import line_brief, problems, unhedged


def test_era_dossier_needs_sources_and_every_line_tied_to_an_event() -> None:
    era = {
        "events": [
            {
                "id": "e1",
                "date": "1900-04-20",
                "place": "Riverside",
                "people": ["Rex"],
                "fact": "crossed the river by ferry",
                "certainty": "documented",
                "sources": ["u"],
            }
        ],
        "characters": [{"name": "Rex", "look": "short-haired terrier, white chest", "sources": ["u"]}],
        "places": [{"name": "Riverside", "show": ["muddy river bank"], "never": ["clean walls"], "sources": ["u"]}],
        "dress": [
            {
                "who": "ferry crew 1900",
                "show": ["navy wool coat, peaked cap"],
                "never": ["hi-vis vests"],
                "sources": ["u"],
            }
        ],
        "mood": [{"where": "Riverside", "show": ["smoke and debris"], "sources": ["u"]}],
        "myths": [{"claim": "made captain", "verdict": "legend", "say": "the story goes", "sources": ["u"]}],
        "never": ["plastic signs"],
        "lines": {"1": ["e1"]},
    }
    assert problems(era, 1) == []
    assert problems(era, 2) == ["line 2 is tied to no event (every line needs a sourced fact)"]
    assert "events: 'e1' has no source" in problems({**era, "events": [{**era["events"][0], "sources": []}]}, 1)
    brief = line_brief(era, 1)
    assert "Rex: short-haired terrier, white chest" in brief["show"]
    assert "muddy river bank" in brief["show"] and "smoke and debris" in brief["show"]
    assert {"hi-vis vests", "clean walls", "plastic signs"} <= set(brief["never"])


ERA = {
    "events": [{"id": "e4", "certainty": "legend"}, {"id": "e6", "certainty": "documented"}],
    "lines": {"1": ["e4"], "2": ["e4"], "3": ["e6"], "4": ["e4"]},
}


def test_a_legend_needs_a_hedge() -> None:
    lines = ["How does a cat outrank its owner?", "Caught by an officer, Rex saluted.", "He was soaked.",
             "Caught by an officer, Rex, the story goes, saluted."]  # fmt: skip
    found = unhedged(ERA, lines)
    assert len(found) == 1 and found[0].startswith("line 2")


def test_the_script_lint_wants_a_prompt_per_line_and_the_length() -> None:
    from nonsensical_studio.domain.script.era import script_lint

    era = {"events": [{"id": "e1", "certainty": "documented", "sources": ["u"]}], "lines": {"1": ["e1"]}}
    found = script_lint(era, ["Why did it happen?"], [], 2.9)
    assert "prompts: 0 for 1 lines; write one per line" in found
    assert any(f.startswith("length: ") and "write 96-122 words in all, now 4" in f for f in found)


def test_the_subject_must_be_a_character_of_the_dossier() -> None:
    from nonsensical_studio.domain.script.era import subject_problems

    era = {"characters": [{"look": "black-and-white cat", "role": "ship's cat"}]}
    assert subject_problems(era, "a black-and-white cat") == []
    assert subject_problems(era, "a small brindle dog")[0].startswith("subject: 'a small brindle dog' is no character")


def test_a_count_the_dossier_does_not_back_fails_the_script() -> None:
    era = {"events": [{"id": "e1", "fact": "The cat survived one ship and then another ship."}], "lines": {"1": ["e1"]}}
    from nonsensical_studio.domain.script.era import script_lint

    found = script_lint(era, ["How did a cat survive 5 ships?"], ["p"], 2.9)
    assert any(f.startswith("line 1: '5 ships' does not match the era dossier") for f in found)


def test_a_line_cut_off_mid_sentence_fails_the_script() -> None:
    from nonsensical_studio.domain.script.era import script_lint

    found = script_lint(
        {"events": [], "lines": {}}, ["Why did it sink?", "His portrait is in the Musem"], ["p", "p"], 2.9
    )
    assert "line 2 is cut off mid-sentence" in found and "line 1 is cut off mid-sentence" not in found
