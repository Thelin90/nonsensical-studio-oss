"""The continuity judge: reads the outbox past its mark, writes findings and moves the mark in one step."""

from nonsensical_studio.ports import ContinuityJudge, Outbox

CONSUMER = "continuity-judge"


def judge_pending(store: Outbox, judge: ContinuityJudge, topic: str | None = None) -> int:
    """Judge every event after the mark; a killed judge resumes at the first event it had not finished."""
    events = store.events(CONSUMER, topic)
    for event in events:
        store.consume(CONSUMER, event["id"], judge(event))
    return len(events)


def caught_up(store: Outbox, topic: str) -> bool:
    """The render waits until the judge has read every event of the topic."""
    return store.mark(CONSUMER, topic) == 0
