import pytest

from nonsensical_studio.adapters.research import archives


def test_a_busy_search_is_tried_3_times_then_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def busy(query: str, limit: int) -> list[dict[str, str]]:
        calls.append(query)
        raise OSError("Commons: Search is currently too busy")

    monkeypatch.setattr(archives, "commons", busy)
    monkeypatch.setattr(archives, "BACKOFF", (0, 0))
    assert archives.search("a subject", 5) == [] and len(calls) == 3


def test_a_search_that_answers_on_a_retry_returns_its_pictures(monkeypatch: pytest.MonkeyPatch) -> None:
    answers: list[object] = [OSError("busy"), [{"url": "u"}]]

    def flaky(query: str, limit: int) -> object:
        if isinstance(answer := answers.pop(0), Exception):
            raise answer
        return answer

    monkeypatch.setattr(archives, "commons", flaky)
    monkeypatch.setattr(archives, "BACKOFF", (0, 0))
    assert archives.search("a subject", 5) == [{"url": "u"}]
