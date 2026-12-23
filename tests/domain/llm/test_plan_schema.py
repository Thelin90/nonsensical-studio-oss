from nonsensical_studio.domain.llm.plan_schema import plan_schema


def test_plan_schema_requires_every_key_the_think_command_writes() -> None:
    s = plan_schema()
    assert set(s["required"]) == {"prompt", "checks", "risks", "still_edit", "gate"}
    gate = s["properties"]["gate"]["anyOf"]
    assert {"type": "null"} in gate and "min_peak_motion" in gate[0]["properties"]
    assert s["properties"]["checks"]["maxItems"] > 0
