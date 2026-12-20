from nonsensical_studio.domain.lake.scd import as_of, current, history, scd1, scd2

KEY = ("media_id",)


def test_scd2_opens_closes_and_skips_unchanged() -> None:
    t = scd2([], [{"media_id": "a", "label": "shape_change"}], KEY, "t1")
    assert len(t) == 1 and t[0]["is_current"] and t[0]["valid_from"] == "t1"
    assert scd2(t, [{"media_id": "a", "label": "shape_change"}], KEY, "t2") == t  # same hash: nothing written
    t2 = scd2(t, [{"media_id": "a", "label": "good"}], KEY, "t3")  # a correction closes the old row
    assert [(r["label"], r["is_current"], r["valid_to"]) for r in t2] == [
        ("shape_change", False, "t3"),
        ("good", True, None),
    ]
    assert current(t2) == [{"media_id": "a", "label": "good"}]
    assert [r["label"] for r in as_of(t2, "t2")] == ["shape_change"]  # point in time: the label before the fix


def test_scd2_close_missing() -> None:
    t = scd2([], [{"media_id": "a"}, {"media_id": "b"}], KEY, "t1")
    t = scd2(t, [{"media_id": "a"}], KEY, "t2", close_missing=True)
    assert {r["media_id"]: r["is_current"] for r in t} == {"a": True, "b": False}


def test_scd1_overwrites_and_reports_change() -> None:
    new, changed = scd1([{"k": 1, "v": "x"}], [{"k": 1, "v": "y"}], ("k",))
    assert new == [{"k": 1, "v": "y"}] and changed
    assert scd1(new, [{"k": 1, "v": "y"}], ("k",)) == (new, False)


def test_history_rebuilds_versions_in_order() -> None:
    rows = history([("t1", {"prompt_id": "m/01", "text": "walks"}), ("t2", {"prompt_id": "m/01", "text": "wind"})])
    assert [(r["text"], r["valid_to"], r["is_current"]) for r in rows] == [("walks", "t2", False), ("wind", None, True)]


def test_scd2_compares_stored_data_not_stored_hash() -> None:
    t = scd2([], [{"media_id": "a", "seed": 2}], KEY, "t1")
    t[0].pop("seed")  # the column was lost on write, but row_hash still includes it
    t2 = scd2(t, [{"media_id": "a", "seed": 2}], KEY, "t2")
    assert current(t2) == [{"media_id": "a", "seed": 2}]
    assert scd2([{**t2[-1], "extra": None}], [{"media_id": "a", "seed": 2}], KEY, "t3")[-1]["valid_from"] == "t2"
