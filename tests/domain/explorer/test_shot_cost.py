from nonsensical_studio.domain.explorer.shot_cost import motion_kind, shot_costs


def test_motion_kind() -> None:
    assert motion_kind("The white feathered figure scratches the ground with one foot") == "subject limbs"
    assert motion_kind("The white feathered figure stands still, its feathers flutter; slow push-in") == (
        "subject still + secondary"
    )
    assert motion_kind("the farmer laughs, the hens peck around his boots") == "others move"
    assert motion_kind("an old chart on a wall, slow push-in") == "camera only"


def test_shot_costs_counts_owner_and_gpu() -> None:
    events = [
        {"event": "take", "clip": "a", "shot": 1, "prompt": "the chicken walks", "problems": ["a head appeared"]},
        {"event": "take", "clip": "b", "shot": 1, "prompt": "the chicken walks", "problems": [],
         "judge": {"passed": True}},
        {"event": "label", "clip": "b", "shot": 1, "category": "shape_change", "by": "human"},
        {"event": "take", "clip": "c", "shot": 2, "prompt": "the hens peck", "problems": []},
        {"event": "pick", "clip": "c", "shot": 2, "by": "owner-by-eye"},
    ]  # fmt: skip
    timings = [{"model": "wan2.2", "ok": True, "seconds": 1800}]
    one, two = shot_costs(events, timings)
    assert (one["takes"], one["gpu_hours"], one["gate_passed"], one["owner_ok"], one["owner_flagged"]) == (
        2,
        1.0,
        1,
        0,
        1,
    )
    assert one["kinds"] == ["subject limbs"] and two["owner_ok"] == 1 and two["kinds"] == ["others move"]
