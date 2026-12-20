import pytest

from nonsensical_studio.adapters.llm.qwen_vl import QwenStillJudge, chat_payload, loads_lenient
from nonsensical_studio.domain.llm.judge_schema import issues_schema


def test_qwen_json_missing_comma_is_repaired() -> None:
    assert loads_lenient('{\n "passed": false\n "categories": ["a"]\n}') == {"passed": False, "categories": ["a"]}


def test_chat_payload_puts_images_first_and_forces_the_schema() -> None:
    schema = issues_schema(["period_wrong"])
    p = chat_payload("m", "judge this", [b"png"], schema)
    content = p["messages"][0]["content"]
    assert content[0]["image_url"]["url"].startswith("data:image/png;base64,")
    assert content[-1] == {"type": "text", "text": "judge this"}
    assert p["response_format"]["json_schema"]["schema"] == schema
    assert "response_format" not in chat_payload("m", "x", [], None)


def test_issues_schema_limits_categories_and_severity() -> None:
    issue = issues_schema(["a", "b"])["properties"]["issues"]["items"]["properties"]
    assert issue["category"]["enum"] == ["a", "b"] and issue["severity"]["enum"] == [1, 2, 3]


def test_served_model_gets_its_own_judge_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("QWEN_ENDPOINT", raising=False)
    local = QwenStillJudge("t", ["r"]).version
    monkeypatch.setenv("QWEN_ENDPOINT", "http://x")
    assert QwenStillJudge("t", ["r"]).version != local
