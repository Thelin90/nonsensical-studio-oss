from nonsensical_studio.domain.machine.states import advance, allowed, next_step, within_budget


def test_the_flow_with_an_audience_runs_to_measured() -> None:
    state, steps = "idea", []
    while move := advance(state, audience=True):
        steps.append(move[0])
        state = move[1]
    assert steps == ["research", "script", "produce", "review", "publish", "go_live", "measure"]
    assert state == "measured"


def test_a_folder_target_skips_scheduled_and_measured() -> None:
    assert advance("awaiting_review", audience=False) == ("publish", "published")
    assert advance("published", audience=False) is None


def test_review_waits_for_approval() -> None:
    assert next_step("awaiting_review", approved=False, audience=False) is None
    assert next_step("awaiting_review", approved=True, audience=False) == "publish"
    assert next_step("idea", approved=False, audience=False) == "research"
    assert next_step("failed", approved=True, audience=True) is None


def test_allowed_transitions() -> None:
    assert allowed("idea", "researched") and allowed("idea", "idea") and allowed("produced", "failed")
    assert allowed("awaiting_review", "scheduled") and allowed("awaiting_review", "published")
    assert allowed("awaiting_review", "produced") and not allowed("scheduled", "produced")
    assert not allowed("idea", "produced") and not allowed("produced", "rejected") and not allowed("failed", "failed")


def test_daily_budget() -> None:
    assert within_budget("produce", {}, {"produce": 1})
    assert not within_budget("produce", {"produce": 1}, {"produce": 1})
    assert not within_budget("unknown", {}, {"produce": 1})
