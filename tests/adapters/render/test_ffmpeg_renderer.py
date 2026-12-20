from nonsensical_studio.adapters.render.ffmpeg_renderer import audio_graph


def test_audio_without_music_is_padded_narration() -> None:
    (graph,) = audio_graph(3, None, 30.0)
    assert graph.startswith("[3:a]") and "loudnorm=I=-14" in graph and graph.endswith("apad[a]")


def test_music_is_ducked_under_narration_and_faded_out() -> None:
    graph = ";".join(audio_graph(3, 7, 30.0))
    assert "[7:a]" in graph and "sidechaincompress" in graph
    assert "afade=t=out:st=28.50" in graph
    assert graph.endswith("[a]") and "loudnorm=I=-14" in graph
