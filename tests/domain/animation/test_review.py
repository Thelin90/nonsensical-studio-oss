from nonsensical_studio.domain.animation.review import parse_time, shot_at
from nonsensical_studio.models.render.motion import Motion
from nonsensical_studio.models.render.shot import Shot
from nonsensical_studio.models.render.timeline import Timeline


def test_review_times_map_to_the_shot_on_screen() -> None:
    shots = [Shot("a", 0, 29.78, Motion.ZOOM_IN), Shot("b", 29.78, 35.08, Motion.ZOOM_IN)]
    timeline = Timeline(shots, [], None, "", 35.08)
    assert parse_time("0:31") == 31 and parse_time("0.18") == 18 and parse_time("1:19") == 79
    assert shot_at(parse_time("0:31"), timeline) == 2 and shot_at(3, timeline) == 1
