import json
from pathlib import Path

from nonsensical_studio.application.research.gather_references import gather_references
from nonsensical_studio.config import REFERENCE_LICENCES

PICS = [
    {"url": "https://a/1.jpg", "archive": "commons", "title": "one", "licence": "CC0", "credit": "x"},
    {"url": "https://a/2.jpg", "archive": "commons", "title": "two", "licence": "CC BY-NC 2.0", "credit": "x"},
    {"url": "https://b/3.png", "archive": "other", "title": "three", "licence": "Public domain", "credit": "y"},
    {"url": "https://b/4.jpg", "archive": "other", "title": "same bytes", "licence": "Public domain", "credit": "y"},
]


def _run(root: Path, real: bool | None, fetched: list[str]) -> str:
    def download(url: str) -> bytes:
        fetched.append(url)
        return b"same" if url.endswith(("3.png", "4.jpg")) else url.encode()

    return gather_references(root, "a subject", real, lambda q, n: PICS, download, REFERENCE_LICENCES)


def test_open_pictures_are_saved_with_one_source_row_each(tmp_path: Path) -> None:
    fetched: list[str] = []
    assert _run(tmp_path, True, fetched).startswith("2 new real pictures")
    rows = [json.loads(x) for x in (tmp_path / "refs" / "real" / "sources.jsonl").read_text().splitlines()]
    assert [r["title"] for r in rows] == ["one", "three"]  # the NC picture is never fetched, the same bytes once
    assert set(rows[0]) == {"url", "archive", "title", "licence", "credit", "sha256", "fetched_at"}
    assert fetched == ["https://a/1.jpg", "https://b/3.png", "https://b/4.jpg"]
    assert len(list((tmp_path / "refs" / "real").glob("*.*"))) == 3  # two pictures and sources.jsonl


def test_a_rerun_fetches_no_listed_picture(tmp_path: Path) -> None:
    _run(tmp_path, True, [])
    fetched: list[str] = []
    assert _run(tmp_path, True, fetched).startswith("0 new real pictures")
    assert fetched == ["https://b/4.jpg"]  # its bytes were listed under another url, so it is not saved


def test_a_fictional_or_unmarked_subject_gathers_nothing(tmp_path: Path) -> None:
    assert "fictional" in _run(tmp_path, False, [])
    assert "neither real nor fictional" in _run(tmp_path, None, [])
    assert not (tmp_path / "refs").exists()
