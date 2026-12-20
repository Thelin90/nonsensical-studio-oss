from nonsensical_studio.domain.render.motion import motion_for
from nonsensical_studio.models.render.motion import Motion


def test_opening_shot_gets_strong_eased_zoom() -> None:
    assert motion_for(0) == (Motion.EASED_ZOOM_IN, 0.25)
    assert [motion_for(i)[0] for i in (1, 2, 3)] == [Motion.ZOOM_OUT, Motion.PAN, Motion.ZOOM_IN]
