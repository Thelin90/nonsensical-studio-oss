from nonsensical_studio.domain.script.packaging import counts, estimate_seconds, length, opening, title


def test_packaging_lint_catches_the_vidiq_review_points() -> None:
    myths = [{"claim": "Stubby was promoted to sergeant (and outranked Conroy).", "verdict": "legend"}]
    assert title("This Dog was an actual SERGEANT 🐕", myths) == [
        "title: describes the story ('This X was ...'); tease the payoff instead",
        "title: states a legend as fact (sergeant): Stubby was promoted to sergeant (and outranked Conroy).",
    ]
    assert title("His owner had to salute him", myths) == []
    assert "hashtags" in title("Beer flood #shorts", [])[0]
    assert opening([("In 1917, a stray dog joined a regiment.", 0.0), ("He liked it.", 4.0)], True)[0].startswith(
        "opening: line 1 states"
    )
    assert opening([("How does a dog outrank his owner?", 0.0)], True) == []
    assert opening([("A dog joined.", 0.0), ("But nobody asked him.", 2.5)], False) == [
        "opening: shot 1 is a still (or has no motion plan); frame 1 should already show the payoff moving"
    ]
    assert length(52.0) and not length(38.0)
    facts = [
        "He met President Wilson.",
        "President Harding received him.",
        "He passed review before President Coolidge.",
    ]
    assert counts("He met two presidents.", facts) == [
        "description: 'two presidents' does not match the era dossier (3 facts name a president)"
    ]
    assert counts("He met three presidents in 1921.", facts) == []


def test_estimate_seconds_uses_narrator_pace() -> None:
    assert estimate_seconds("word " * 102, 2.92) == 34.9
    assert estimate_seconds("word " * 102, 2.44) == 41.8
