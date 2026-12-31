from nonsensical_studio.domain.animation.people import people, people_faults

TIMES = [0.0, 0.5, 1.0, 1.5, 2.0, 2.5]
STILL = [[0.6, 0.40, 0.30, 0.55, 0.90]]  # one person in the middle of the picture


def _same(n: int) -> list[list[list[float]]]:
    return [[list(STILL[0])] for _ in range(n)]


def test_a_person_walking_in_is_found_with_its_time() -> None:
    frames = _same(6)
    for f in frames[3:]:
        f.append([0.5, 0.05, 0.40, 0.20, 0.95])
    assert people_faults(STILL, frames, TIMES) == [
        {"at": 1.5, "what": "a person appears who is not in the still (2 people, still 1)"}
    ]


def test_one_frame_with_an_extra_person_is_not_enough() -> None:
    frames = _same(6)
    frames[2].append([0.5, 0.05, 0.40, 0.20, 0.95])
    assert people_faults(STILL, frames, TIMES) == []


def test_a_person_fading_like_a_ghost_is_found() -> None:
    frames = _same(6)
    frames[2][0][0], frames[3][0][0] = 0.2, 0.15
    frames[4], frames[5] = [], []  # gone from the middle of the frame
    assert [f["at"] for f in people_faults(STILL, frames, TIMES)] == [1.0]
    assert "fades" in people_faults(STILL, frames, TIMES)[0]["what"]


def test_a_person_walking_out_of_frame_is_not_a_fade() -> None:
    xs = [0.40, 0.52, 0.64, 0.76, 0.86]
    frames = [[[0.6, x, 0.30, min(x + 0.15, 1.0), 0.90]] for x in xs]
    frames[-1][0][0] = 0.2  # half out of the frame: a weak score at the border
    frames += [[]]
    assert people_faults(STILL, frames, TIMES) == []


def test_box_jitter_and_a_wobbling_score_are_not_a_fade() -> None:
    frames = [[[s, 0.40 + d, 0.30 - d, 0.55 + d, 0.90]] for s, d in
              [(0.55, 0.01), (0.25, -0.01), (0.5, 0.02), (0.45, 0.0), (0.28, 0.01), (0.6, -0.02)]]  # fmt: skip
    assert people_faults(STILL, frames, TIMES) == []


def test_two_boxes_on_one_person_count_once() -> None:
    assert len(people([[0.6, 0.40, 0.30, 0.55, 0.90], [0.4, 0.41, 0.31, 0.56, 0.88], [0.1, 0, 0, 0.1, 0.1]])) == 1
