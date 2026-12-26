from nonsensical_studio.domain.llm.judge_schema import issues_schema, salvage_issues


def test_salvage_keeps_complete_issues_from_a_cut_off_answer() -> None:
    text = (
        '{"issues": [{"category": "period_wrong", "severity": 3, "what": "modern helmet"},\n'
        ' {"category": "too_clean", "severity": 2, "what": "calm crowd"},\n'
        ' {"category": "wrong_place", "severity": 3, "what": "this reason never ends and'
    )
    assert salvage_issues(text) == {
        "issues": [
            {"category": "period_wrong", "severity": 3, "what": "modern helmet"},
            {"category": "too_clean", "severity": 2, "what": "calm crowd"},
        ],
        "truncated": True,
    }


def test_salvage_with_nothing_complete_is_empty() -> None:
    assert salvage_issues('{"issues": [{"category": "too_clean", "sev')["issues"] == []


def test_compact_schema_caps_issues_and_reason_length() -> None:
    s = issues_schema(["a", "b"], max_issues=2, max_what=80)
    assert s["properties"]["issues"]["maxItems"] == 2
    assert s["properties"]["issues"]["items"]["properties"]["what"]["maxLength"] == 80
