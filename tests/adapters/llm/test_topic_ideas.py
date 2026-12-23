from nonsensical_studio.adapters.llm.topic_ideas import topics_schema
from nonsensical_studio.adapters.research.ytdlp_benchmarks import to_video
from nonsensical_studio.models.research.topic import Topic


def test_topic_schema_covers_the_topic_fields_and_the_count() -> None:
    s = topics_schema(5)["properties"]["topics"]
    assert s["maxItems"] == 5
    assert {"name", "wikipedia_title", "channel_fit"} <= set(s["items"]["required"])
    assert set(s["items"]["required"]) <= set(Topic.__dataclass_fields__)


def test_ytdlp_metadata_becomes_a_benchmark_video() -> None:
    info = {"title": "A dog outranks his owner", "view_count": 1060614, "duration": 37, "upload_date": "20261222"}
    v = to_video(info)
    assert (v.views, v.seconds, v.published) == (1060614, 37, "2026-12-22")
    assert to_video({}).published == ""
