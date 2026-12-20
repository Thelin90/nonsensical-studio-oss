from nonsensical_studio.adapters.llm.qwen_vl import loads_lenient


def test_qwen_json_missing_comma_is_repaired() -> None:
    assert loads_lenient('{\n "passed": false\n "categories": ["a"]\n}') == {"passed": False, "categories": ["a"]}
