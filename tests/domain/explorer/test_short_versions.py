from nonsensical_studio.domain.explorer.short_versions import (
    agreement,
    harness_lineup,
    owner_choices,
    preference_pairs,
    versions,
)


def _p(shot: int, clip: str, by: str = "job", when: str | None = None) -> dict:
    return {"shot": shot, "clip": clip, "by": by, "when": when}


def test_versions_split_on_who_repeat_and_gap() -> None:
    picks = [
        _p(1, "a1", when="2026-12-09T10:00:00"), _p(2, "b1", when="2026-12-09T10:05:00"),  # job run 1
        _p(1, "a2", when="2026-12-09T10:20:00"),  # shot 1 again: a new run
        _p(2, "b2", "claude-by-eye", "2026-12-09T23:00:00"),  # someone else
        _p(3, "c1", "owner-by-eye", "2026-12-10T11:00:00"), _p(2, "b3", "owner-by-eye", "2026-12-10T13:00:00"),  # gap
    ]  # fmt: skip
    v = versions(picks)
    assert [x["by"] for x in v] == ["job", "job", "claude-by-eye", "owner-by-eye", "owner-by-eye"]
    assert v[0]["lineup"] == {1: "a1", 2: "b1"} and v[1]["changed"] == [1] and v[1]["lineup"] == {1: "a2", 2: "b1"}
    assert v[-1]["lineup"] == {1: "a2", 2: "b3", 3: "c1"} and v[-1]["id"] == "v5"


def test_harness_vs_owner_agreement_and_pairs() -> None:
    picks = [_p(1, "a1"), _p(2, "b1"), _p(3, "c1"), _p(2, "b2", "owner-by-eye"), _p(3, "c1", "owner-by-eye")]
    harness, owner = harness_lineup(picks), owner_choices(picks)
    assert harness == {1: "a1", 2: "b1", 3: "c1"} and owner == {2: "b2", 3: "c1"}
    assert agreement(harness, owner) == {"same": 1, "total": 2, "wrong": [2]}
    assert preference_pairs(harness, owner) == [{"shot": 2, "chosen": "b2", "rejected": "b1"}]
    assert versions([]) == []
