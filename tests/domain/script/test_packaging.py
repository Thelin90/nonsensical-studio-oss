from nonsensical_studio.domain.script.packaging import counts, estimate_seconds, length, opening, title


def test_packaging_lint_catches_the_vidiq_review_points() -> None:
    myths = [{"claim": "The cat was promoted to captain (and outranked its owner).", "verdict": "legend"}]
    assert title("This Cat was an actual CAPTAIN 🐈", myths) == [
        "title: describes the story ('This X was ...'); tease the payoff instead",
        "title: states a legend as fact (captain): The cat was promoted to captain (and outranked its owner).",
    ]
    assert title("His owner had to salute him", myths) == []
    assert "hashtags" in title("Odd law #shorts", [])[0]
    assert opening([("Long ago, a stray cat joined a ship's crew.", 0.0), ("He liked it.", 4.0)], True)[0].startswith(
        "opening: line 1 states"
    )
    assert opening([("How does a cat outrank its owner?", 0.0)], True) == []
    assert "end line 1 at the '?'" in opening([("How did it live? The story goes on.", 0.0)], True)[0]
    assert opening([("A cat joined.", 0.0), ("But nobody asked him.", 2.5)], False) == [
        "opening: shot 1 is a still (or has no motion plan); frame 1 should already show the payoff moving"
    ]
    assert length(52.0) and not length(38.0)
    facts = [
        "It met the first President.",
        "The second President received it.",
        "It passed review before a third President.",
    ]
    assert counts("It met two presidents.", facts) == [
        "description: 'two presidents' does not match the era dossier (3 facts name a president)"
    ]
    assert counts("It met three presidents in one year.", facts) == []


def test_estimate_seconds_uses_narrator_pace() -> None:
    assert estimate_seconds("word " * 102, 2.92) == 34.9
    assert estimate_seconds("word " * 102, 2.44) == 41.8
