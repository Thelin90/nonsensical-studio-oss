from nonsensical_studio.domain.lake.catalog import cap_rows, changed_words, is_read_only, parse_queries, schema_for


def test_schema_for() -> None:
    assert schema_for("raw_file") == "raw"
    assert schema_for("brz_label") == "bronze"
    assert [schema_for(t) for t in ("entity_media", "asset_sheet", "feat_media")] == ["feature_store"] * 3
    assert schema_for("feat_search", lance=True) == "search"


def test_read_only() -> None:
    assert is_read_only(["SELECT", "EXPLAIN"])
    assert not is_read_only(["SELECT", "DELETE"])
    assert not is_read_only(["ATTACH"]) and not is_read_only(["COPY"]) and not is_read_only([])


def test_cap_rows() -> None:
    assert cap_rows(list(range(5)), 3) == ([0, 1, 2], True)
    assert cap_rows([1], 3) == ([1], False)


def test_changed_words() -> None:
    diff = changed_words("it walks forward slowly", "it shifts its weight slowly")
    assert ("del", "walks forward ") in diff and ("add", "shifts its weight ") in diff
    assert diff[0] == ("same", "it ")


def test_each_seed_query_gets_its_id_title_and_sql() -> None:
    text = "-- header\n-- name: a\n-- First\nselect 1;\n\n-- name: b\n-- Second\nselect 2\n"
    assert parse_queries(text, "engine") == [
        {"query_id": "a", "title": "First", "sql": "-- First\nselect 1;\n", "by": "engine"},
        {"query_id": "b", "title": "Second", "sql": "-- Second\nselect 2\n", "by": "engine"},
    ]


def test_the_engine_seed_has_unique_titled_queries() -> None:
    from nonsensical_studio.config import query_seeds

    rows = parse_queries(query_seeds()["engine"].read_text(), "engine")
    assert len(rows) == len({r["query_id"] for r in rows}) == 8
    assert all(r["title"] and "SELECT" in r["sql"].upper() for r in rows)
