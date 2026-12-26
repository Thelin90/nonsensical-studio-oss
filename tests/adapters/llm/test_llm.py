import pytest

from nonsensical_studio.adapters.llm.llm import chat_payload, loads_lenient, ollama_payload, parse_answer
from nonsensical_studio.domain.llm.judge_schema import issues_schema


def test_json_missing_comma_is_repaired() -> None:
    assert loads_lenient('{\n "passed": false\n "categories": ["a"]\n}') == {"passed": False, "categories": ["a"]}


def test_chat_payload_puts_images_first_in_order_and_forces_the_schema() -> None:
    schema = issues_schema(["period_wrong"])
    p = chat_payload("m", "judge this", [b"one", b"two"], schema)
    content = p["messages"][0]["content"]
    assert [c["type"] for c in content] == ["image_url", "image_url", "text"]
    assert content[0]["image_url"]["url"] != content[1]["image_url"]["url"]
    assert content[-1] == {"type": "text", "text": "judge this"}
    assert p["response_format"]["json_schema"]["schema"] == schema
    assert "response_format" not in chat_payload("m", "x", [], None)


def test_issues_schema_limits_categories_and_severity() -> None:
    issue = issues_schema(["a", "b"])["properties"]["issues"]["items"]["properties"]
    assert issue["category"]["enum"] == ["a", "b"] and issue["severity"]["enum"] == [1, 2, 3]
    assert issue["what"]["maxLength"] > 0 and issues_schema(["a"])["properties"]["issues"]["maxItems"] > 0


def test_ollama_payload_sets_a_big_context_no_thinking_and_the_schema() -> None:
    schema = issues_schema(["a"])
    p = ollama_payload("m", "judge this", [b"one"], schema)
    assert p["options"]["num_ctx"] >= 16384 and p["think"] is False and p["stream"] is False
    assert p["format"] == schema and p["messages"][0]["content"] == "judge this"
    assert len(p["messages"][0]["images"]) == 1
    assert (
        "format" not in ollama_payload("m", "x", [], None)
        and "images" not in ollama_payload("m", "x", [], None)["messages"][0]
    )


def test_cut_off_judge_answer_keeps_its_complete_issues() -> None:
    text = '{"issues": [{"category": "a", "severity": 3, "what": "x"}, {"category": "b", "severity": 2, "what": "y'
    assert parse_answer(text)["issues"] == [{"category": "a", "severity": 3, "what": "x"}]


def test_answer_without_json_still_fails() -> None:
    with pytest.raises(ValueError):
        parse_answer("no json here")
