from nonsensical_studio.domain.lake.catalog import cap_rows, changed_words, is_read_only, media_kind, schema_for


def test_schema_for() -> None:
    assert schema_for("raw_file") == "raw"
    assert schema_for("brz_label") == "bronze"
    assert [schema_for(t) for t in ("entity_media", "asset_sheet", "feat_media")] == ["feature_store"] * 3
    assert schema_for("feat_search", lance=True) == "search"


def test_read_only() -> None:
    assert is_read_only(["SELECT", "EXPLAIN"])
    assert not is_read_only(["SELECT", "DELETE"])
    assert not is_read_only(["ATTACH"]) and not is_read_only(["COPY"]) and not is_read_only([])


def test_media_kind() -> None:
    assert media_kind("raw/mike/shots/01.webp") == "image"
    assert media_kind("mike/takes/01/a-seed1.mp4") == "video"
    assert media_kind("shape_change") is None and media_kind(3.2) is None


def test_cap_rows() -> None:
    assert cap_rows(list(range(5)), 3) == ([0, 1, 2], True)
    assert cap_rows([1], 3) == ([1], False)


def test_changed_words() -> None:
    diff = changed_words("it walks forward slowly", "it shifts its weight slowly")
    assert ("del", "walks forward ") in diff and ("add", "shifts its weight ") in diff
    assert diff[0] == ("same", "it ")
