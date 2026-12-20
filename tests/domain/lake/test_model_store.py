from nonsensical_studio.domain.lake.model_store import licence_ok, missing, model_key


def test_model_store_keys_licences_and_missing_files() -> None:
    assert model_key("Qwen/X", "abc", "a/b.safetensors") == "models/Qwen/X/abc/a/b.safetensors"
    assert licence_ok("Apache-2.0") and not licence_ok("other") and not licence_ok("")
    rows = [{"repo_id": "Q", "revision": "r", "path": "a", "sha256": "1"},
            {"repo_id": "Q", "revision": "r", "path": "b", "sha256": "old"}]  # fmt: skip
    assert missing(rows, "Q", "r", {"a": "1", "b": "2", "c": "3"}) == ["b", "c"]
