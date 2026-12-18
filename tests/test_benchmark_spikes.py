from domain.benchmarks import caption_at, spikes


def bucket(s: float, v: float) -> dict[str, float]:
    return {"start_time": s, "end_time": s + 1, "value": v}


def test_spikes_highest_first_and_spaced():
    heat = [bucket(0, 1.0), bucket(1, 0.95), bucket(10, 0.8), bucket(20, 0.3), bucket(25, 0.6)]
    assert spikes(heat) == [(0, 1), (10, 11), (25, 26)]


def test_spikes_empty():
    assert spikes([]) == []


def test_caption_at_window():
    caps = [(0.0, 2.0, "How does a dog"), (2.0, 4.0, "outrank his owner?"), (9.0, 12.0, "He caught a spy")]
    assert caption_at(caps, (10, 11)) == "He caught a spy"
    assert caption_at(caps, (1, 3)) == "How does a dog outrank his owner?"
