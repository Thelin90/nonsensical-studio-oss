from nonsensical_studio.domain.project.perf import summarise, table


def test_each_kind_gets_the_median_of_its_stages_and_swap():
    spans = [
        {"kind": "traits", "ok": True, "seconds": 4.0, "stages": {"load": 3.0}, "swap_out_gb": 0.0},
        {"kind": "traits", "ok": True, "seconds": 6.0, "stages": {"load": 1.0}, "swap_out_gb": 0.2},
        {"kind": "traits", "ok": False, "seconds": 99.0},
        {"kind": "image_edit", "ok": True, "seconds": 700.0, "stages": {"denoise": 400}},
    ]
    rows = {r["kind"]: r for r in summarise(spans)}
    assert rows["traits"]["calls"] == 2 and rows["traits"]["seconds"] == 5.0 and rows["traits"]["load"] == 2.0
    assert rows["image_edit"]["denoise"] == 400.0 and rows["image_edit"]["load"] is None
    assert "image_edit" in table(list(rows.values()))
