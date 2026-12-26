from nonsensical_studio.domain.animation.wan_profile import summarise, table


def take(tag: str, step: float, swap: float, ok: bool = True) -> dict:
    return {"tag": tag, "ok": ok, "phases": {"load": 60.0, "decode": 40.0}, "steps": [step, step + 10],
            "memory": {"swap_peak_gb": swap, "gpu_peak_gb": swap + 1}}  # fmt: skip


def test_medians_per_tag_with_failures_counted_apart() -> None:
    rows = [take("a14b", 200, 8.0), take("a14b", 220, 10.0), take("a14b", 999, 14.0, ok=False), take("1x", 100, 0.5)]
    one, base = summarise(rows)
    assert one == {**one, "tag": "1x", "takes": 1, "failed": 0, "step": 105.0, "swap_peak_gb": 0.5, "gpu_peak_gb": 1.5}
    assert base["takes"] == 2 and base["failed"] == 1 and base["step"] == 215.0 and base["load"] == 60.0
    assert base["total"] == 530.0 and base["swap_peak_gb"] == 10.0  # failed takes still count for memory
    text = table([one, base])
    assert text.splitlines()[0].split()[:4] == ["tag", "takes", "failed", "steps"] and "text_encode" not in text
    assert "gpu_peak_gb" in text and "mps_peak_gb" not in text
