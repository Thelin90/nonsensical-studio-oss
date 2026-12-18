from pathlib import Path

import pytest

from domain.captions import plan_captions
from domain.hook import plan_hook
from domain.motion import motion_for
from domain.numbers import merge_split_numbers
from domain.sentences import sentence_starts, split_sentences, spoken_text
from domain.shots import END_PADDING, plan_shots
from models.hook import Hook
from models.motion import Motion
from models.word import Word


def words_from(text: str, step: float = 0.5) -> list[Word]:
    return [Word(t, i * step, i * step + step * 0.8) for i, t in enumerate(text.split())]


NARRATION = "So the army sent guns. The emus scattered fast. The emus won."
WORDS = words_from(NARRATION)


def test_split_sentences() -> None:
    assert split_sentences(NARRATION) == ["So the army sent guns.", "The emus scattered fast.", "The emus won."]


def test_one_line_per_picture_lets_sentences_share_a_shot() -> None:
    narration = "So the army sent guns.\nThe emus scattered fast. The emus won."
    assert split_sentences(narration) == ["So the army sent guns.", "The emus scattered fast. The emus won."]
    assert spoken_text(narration) == "So the army sent guns. The emus scattered fast. The emus won."


def test_sentence_start_needs_two_words_not_the_first_the() -> None:
    # regression: "the" inside "So the army" must not be taken as the start of "The emus scattered"
    starts = sentence_starts(split_sentences(NARRATION), WORDS)
    assert [WORDS[i].text for i in starts] == ["So", "The", "The"]
    assert starts == [0, 5, 9]


def test_missing_sentence_raises() -> None:
    with pytest.raises(ValueError):
        sentence_starts(["Nothing like this."], WORDS)


def test_merge_split_numbers() -> None:
    merged = merge_split_numbers([Word("20", 1.0, 1.2), Word(",000", 1.2, 1.5), Word("emus", 1.6, 1.9)])
    assert [w.text for w in merged] == ["20,000", "emus"]
    assert merged[0].end == 1.5


def test_plan_shots_bounds_follow_sentences() -> None:
    shots = plan_shots(["a.png", "b.png", "c.png"], split_sentences(NARRATION), WORDS, audio_duration=6.0)
    assert [s.start for s in shots] == [0.0, WORDS[5].start, WORDS[9].start]
    assert shots[-1].end == pytest.approx(6.0 + END_PADDING)
    assert all(a.end == b.start for a, b in zip(shots, shots[1:], strict=False))


def test_plan_shots_rejects_count_mismatch() -> None:
    with pytest.raises(ValueError):
        plan_shots(["a.png"], split_sentences(NARRATION), WORDS, 6.0)


def test_opening_shot_gets_strong_eased_zoom() -> None:
    assert motion_for(0) == (Motion.EASED_ZOOM_IN, 0.25)
    assert [motion_for(i)[0] for i in (1, 2, 3)] == [Motion.ZOOM_OUT, Motion.PAN, Motion.ZOOM_IN]


def test_hook_lasts_until_first_sentence_ends() -> None:
    hook = plan_hook(["ARMY VS", "EMUS?"], split_sentences(NARRATION), WORDS)
    assert hook is not None
    assert hook.until == pytest.approx(WORDS[4].end + 0.5)
    assert plan_hook([], split_sentences(NARRATION), WORDS) is None


def test_captions_chunk_and_apply_fixes() -> None:
    caps = plan_captions(words_from("twelve years casualty, the pig."), {"casualty,": "casualty?"}, 10.0, None)
    assert [c.text for c in caps] == ["TWELVE YEARS CASUALTY?", "THE PIG."]
    assert caps[0].end <= caps[1].start


def test_captions_hidden_while_hook_shows() -> None:
    caps = plan_captions(WORDS, {}, 10.0, Hook(["X"], until=WORDS[5].start))
    assert caps[0].text.startswith("THE EMUS")


def test_audio_without_music_is_padded_narration() -> None:
    from adapters.ffmpeg_renderer import audio_graph

    (graph,) = audio_graph(3, None, 30.0)
    assert graph.startswith("[3:a]") and "loudnorm=I=-14" in graph and graph.endswith("apad[a]")


def test_music_is_ducked_under_narration_and_faded_out() -> None:
    from adapters.ffmpeg_renderer import audio_graph

    graph = ";".join(audio_graph(3, 7, 30.0))
    assert "[7:a]" in graph and "sidechaincompress" in graph
    assert "afade=t=out:st=28.50" in graph
    assert graph.endswith("[a]") and "loudnorm=I=-14" in graph


def test_misheard_names_are_flagged_until_fixed() -> None:
    from domain.mismatches import caption_mismatches

    words = [Word("They", 0, 1), Word("named", 1, 2), Word("him", 2, 3), Word("Wajtek.", 3, 4)]
    assert caption_mismatches(words, "They named him Wojtek.", {}) == ["Wajtek."]
    assert caption_mismatches(words, "They named him Wojtek.", {"Wajtek.": "Wojtek."}) == []


def test_merge_hyphenated_words() -> None:
    words = [Word("His", 7.5, 7.7), Word("mother", 7.78, 8.14), Word("-in", 8.14, 8.3), Word("-law", 8.3, 8.44)]
    merged = merge_split_numbers(words)
    assert [w.text for w in merged] == ["His", "mother-in-law"]
    assert merged[-1].start == 7.78 and merged[-1].end == 8.44


def test_takes_are_keyed_by_prompt_still_and_length() -> None:
    from domain.takes import take_key

    assert take_key("breeze", b"png", 49) == take_key("breeze", b"png", 49)
    assert len({take_key("breeze", b"png", 49), take_key("wind", b"png", 49), take_key("breeze", b"PNG", 49),
                take_key("breeze", b"png", 81)}) == 4  # fmt: skip
    assert take_key("breeze", b"png", 49, "") == take_key("breeze", b"png", 49)  # old takes keep their key
    assert take_key("breeze", b"png", 49, "fastwan") != take_key("breeze", b"png", 49)  # a new model, new takes


def test_manifest_folds_labels_picks_and_evals_and_makes_preference_pairs() -> None:
    from domain.takes import caught, eval_table, labelled, latest, preference_pairs

    events = [
        {"event": "take", "clip": "a", "shot": 5, "problems": []},
        {"event": "take", "clip": "b", "shot": 5, "problems": []},
        {"event": "pick", "clip": "a", "shot": 5},
        {"event": "pick", "clip": "b", "shot": 5},
        {"event": "label", "clip": "a", "shot": 5, "category": "shape_change", "note": "grows upwards"},
        {"event": "label", "clip": "b", "shot": 5, "category": "good"},
        {"event": "eval", "clip": "a", "shot": 5, "problems": [], "judge": {"passed": False}},
    ]
    takes = latest(events)
    assert not takes["a"]["picked"] and takes["b"]["picked"]
    assert caught(takes["a"]) and not caught(takes["b"])
    assert eval_table(labelled(events)) == {
        "shape_change": {"takes": 1, "rejected": 1},
        "good": {"takes": 1, "rejected": 0},
    }
    assert preference_pairs(events) == [{"shot": 5, "chosen": "b", "rejected": "a", "why": "shape_change"}]


def test_review_times_map_to_the_shot_on_screen() -> None:
    from domain.review import parse_time, shot_at
    from models.motion import Motion
    from models.shot import Shot
    from models.timeline import Timeline

    shots = [Shot("a", 0, 29.78, Motion.ZOOM_IN), Shot("b", 29.78, 35.08, Motion.ZOOM_IN)]
    timeline = Timeline(shots, [], None, "", 35.08)
    assert parse_time("0:31") == 31 and parse_time("0.18") == 18 and parse_time("1:19") == 79
    assert shot_at(parse_time("0:31"), timeline) == 2 and shot_at(3, timeline) == 1


def test_prompt_lint_flags_the_prompts_that_failed_on_mike() -> None:
    from domain.prompt_rules import lint

    shot5 = "the white feathered figure stands upright in the wooden crate on the porch at night"
    shot8 = "the white feathered figure beside him stays exactly the same shape and size"
    shot18 = "the festival crowd cheers and moves through the street"
    assert [c for c, _ in lint(shot5)] == ["shape_change"]
    assert [c for c, _ in lint(shot8)] == ["frozen"]
    assert [c for c, _ in lint(shot18)] == ["limb_loss"]
    assert lint("a chicken pecks", headless=True)[0][0] == "head_regrowth" and lint("a chicken pecks") == []
    assert lint("dust drifts through a warm sunbeam, slow camera push-in") == []


def test_sentence_starts_survives_a_misheard_first_word() -> None:
    from domain.sentences import sentence_starts

    heard = ["under", "his", "coat", "and", "officer", "found", "him", "he", "saluted"]
    words = [Word(t, i, i + 0.5) for i, t in enumerate(heard)]
    assert sentence_starts(["Under his coat.", "An officer found him."], words) == [0, 3]


def test_claude_labels_are_pending_not_ground_truth() -> None:
    from domain.takes import explicit, preference_pairs

    assert not explicit({"by": "claude-by-eye"})
    assert explicit({"by": "human"})
    events = [
        {"event": "take", "clip": "a", "shot": 1},
        {"event": "take", "clip": "b", "shot": 1},
        {"event": "label", "clip": "a", "shot": 1, "category": "good", "by": "human"},
        {"event": "label", "clip": "b", "shot": 1, "category": "limb_loss", "by": "claude-by-eye"},
    ]
    assert preference_pairs(events) == []


def test_judge_gets_every_active_judge_lesson_and_versions_by_them(tmp_path: Path) -> None:
    from adapters.claude_judge import ClaudeJudge
    from domain.context import judge_rules

    lessons = [
        {"id": "a", "rule": "r", "severity_rule": "Extra leg is severity 3.", "roles": ["judge"]},
        {"id": "b", "rule": "r", "severity_rule": "Old rule.", "roles": ["judge"], "status": "retired"},
        {"id": "c", "rule": "thinker only", "roles": ["thinker"]},
    ]
    assert judge_rules(lessons) == ["Extra leg is severity 3."]
    template = (Path(__file__).parent.parent / "prompts" / "judge.md").read_text()
    one = ClaudeJudge(tmp_path, "", template, judge_rules(lessons))
    assert "Extra leg is severity 3." in one.prompt(tmp_path / "s.png", tmp_path / "e.png", ["check"])
    lessons.append({"id": "d", "rule": "r", "severity_rule": "Fused figure is severity 3.", "roles": ["judge"]})
    assert ClaudeJudge(tmp_path, "", template, judge_rules(lessons)).version != one.version


def test_still_identity_threshold_is_learned_from_labels() -> None:
    from domain.still_identity import DEFAULT_THRESHOLD, eval_rows, flagged, learn_threshold

    assert learn_threshold([]) == DEFAULT_THRESHOLD
    assert learn_threshold([(0.54, "wrong_subject"), (0.70, "good")]) == 0.62
    assert learn_threshold([(0.60, "wrong_subject"), (0.55, "good")]) == 0.61  # overlap: catch every wrong one
    assert flagged({1: 1.0, 2: 0.5, 3: None, 4: 0.8}, 0.62, reference=1) == [2, 3]
    rows = eval_rows({2: 0.5, 4: 0.8}, {2: "wrong_subject", 4: "good"}, 0.62)
    assert all(r["ok"] for r in rows)


def test_lessons_file_loads_and_feeds_the_judge() -> None:
    import yaml

    from domain.context import judge_rules

    lessons = yaml.safe_load((Path(__file__).parent.parent / "knowledge" / "lessons.yaml").read_text())
    assert all({"id", "rule", "roles"} <= set(x) for x in lessons)
    assert len(judge_rules(lessons)) >= 8


def test_years_are_spoken_as_words_and_captioned_as_digits() -> None:
    from domain.numbers import merge_spoken_years, speak_years, year_words
    from models.word import Word

    assert year_words(1917) == "nineteen seventeen"
    assert year_words(1905) == "nineteen oh five"
    assert year_words(1900) == "nineteen hundred"
    assert year_words(1926) == "nineteen twenty-six"
    assert (
        speak_years("In 1917, a dog. He died in 1926.")
        == "In nineteen seventeen, a dog. He died in nineteen twenty-six."
    )
    words = [Word("In", 0, 0.4), Word("nineteen", 0.4, 0.8), Word("twenty-six,", 0.8, 1.4), Word("a", 1.5, 1.6)]
    assert [(w.text, w.start, w.end) for w in merge_spoken_years(words)] == [
        ("In", 0, 0.4),
        ("1926,", 0.4, 1.4),
        ("a", 1.5, 1.6),
    ]
    assert [w.text for w in merge_spoken_years([Word("1917,", 0, 1)])] == ["1917,"]


def test_era_dossier_needs_sources_and_every_line_tied_to_an_event() -> None:
    from domain.era import line_brief, problems

    era = {
        "events": [
            {
                "id": "e1",
                "date": "1918-04-20",
                "place": "Seicheprey",
                "people": ["Stubby"],
                "fact": "wounded by grenade shrapnel",
                "certainty": "documented",
                "sources": ["u"],
            }
        ],
        "characters": [{"name": "Stubby", "look": "brindle bull terrier, white chest", "sources": ["u"]}],
        "places": [
            {"name": "Seicheprey", "show": ["muddy shell-torn trench"], "never": ["clean walls"], "sources": ["u"]}
        ],
        "dress": [
            {
                "who": "US soldiers 1918",
                "show": ["olive drab wool, Brodie helmet"],
                "never": ["red armbands"],
                "sources": ["u"],
            }
        ],
        "mood": [{"where": "Seicheprey", "show": ["smoke and debris"], "sources": ["u"]}],
        "myths": [{"claim": "made sergeant", "verdict": "legend", "say": "the story goes", "sources": ["u"]}],
        "never": ["swastikas"],
        "lines": {"1": ["e1"]},
    }
    assert problems(era, 1) == []
    assert problems(era, 2) == ["line 2 is tied to no event (every line needs a sourced fact)"]
    assert "events: 'e1' has no source" in problems({**era, "events": [{**era["events"][0], "sources": []}]}, 1)
    brief = line_brief(era, 1)
    assert "Stubby: brindle bull terrier, white chest" in brief["show"]
    assert "muddy shell-torn trench" in brief["show"] and "smoke and debris" in brief["show"]
    assert {"red armbands", "clean walls", "swastikas"} <= set(brief["never"])


def test_still_judge_blocks_severity_three_and_is_scored_on_owner_labels() -> None:
    from domain.still_judge import eval_still_judge, verdict

    v = verdict({"issues": [{"category": "period_wrong", "severity": 3, "what": "red insignia"},
                            {"category": "fake_signature", "severity": 1, "what": "tiny"},
                            {"category": "not_a_category", "severity": 3}]})  # fmt: skip
    assert not v.passed and v.categories == ["period_wrong"]
    ok = verdict({"issues": [{"category": "too_clean", "severity": 2}]})
    labels = [{"sha": "a", "shot": 6, "category": "period_wrong", "note": "red badges"},
              {"sha": "b", "shot": 2, "category": "good", "note": ""},
              {"sha": "c", "shot": 7, "category": "too_clean", "note": "clean war"}]  # fmt: skip
    report = eval_still_judge(labels, {"a": v, "b": ok, "c": ok})
    assert (report["caught"], report["faults"], report["false_alarms"], report["goods"]) == (1, 2, 0, 1)


def test_coverage_gate_flags_long_stills_unless_intentional() -> None:
    from domain.coverage import still_shots
    from models.motion import Motion
    from models.shot import Shot

    m = next(iter(Motion))
    shots = [Shot("a", 0, 5, m, clip="c.mp4"), Shot("b", 5, 10, m), Shot("c", 10, 11.5, m), Shot("d", 11.5, 16, m)]
    assert still_shots(shots, intentional={4}) == [2]


def test_model_store_keys_licences_and_missing_files() -> None:
    from domain.model_store import licence_ok, missing, model_key

    assert model_key("Qwen/X", "abc", "a/b.safetensors") == "models/Qwen/X/abc/a/b.safetensors"
    assert licence_ok("Apache-2.0") and not licence_ok("other") and not licence_ok("")
    rows = [{"repo_id": "Q", "revision": "r", "path": "a", "sha256": "1"},
            {"repo_id": "Q", "revision": "r", "path": "b", "sha256": "old"}]  # fmt: skip
    assert missing(rows, "Q", "r", {"a": "1", "b": "2", "c": "3"}) == ["b", "c"]


def test_still_fix_builds_an_edit_from_severe_issues_and_keeps_only_improvements() -> None:
    from domain.still_fix import better, instruction, needs_reference, severe_issues

    reasons = (
        "[3] wrong_subject: Centre: a boxer; it should be a stocky brindle bull terrier.; "
        "[1] fake_signature: tiny scribble; "
        "[3] period_wrong: red collar tabs; they should be bronze discs."
    )
    assert [c for c, _ in severe_issues(reasons)] == ["wrong_subject", "period_wrong"]
    text = instruction(reasons)
    assert "1) Centre: a boxer" in text and "2) red collar tabs" in text and "scribble" not in text
    assert needs_reference(reasons) and not needs_reference("[3] too_clean: no smoke")
    assert better(["a", "b"], ["a"]) and not better(["a"], ["a", "c"]) and not better(["a"], ["a"])
    assert better(["a"], [])


def test_a14b_frames_keep_the_clip_length_at_16_fps() -> None:
    from adapters.wan_animator import frames_at

    assert frames_at(121, 16) == 81 and frames_at(49, 16) == 33 and frames_at(121, 24) == 121


def test_packaging_lint_catches_the_vidiq_review_points() -> None:
    from domain.packaging import counts, length, opening, title

    myths = [{"claim": "Stubby was promoted to sergeant (and outranked Conroy).", "verdict": "legend"}]
    assert title("This Dog was an actual SERGEANT 🐕", myths) == [
        "title: describes the story ('This X was ...'); tease the payoff instead",
        "title: states a legend as fact (sergeant): Stubby was promoted to sergeant (and outranked Conroy).",
    ]
    assert title("His owner had to salute him", myths) == []
    assert "hashtags" in title("Beer flood #shorts", [])[0]
    assert opening([("In 1917, a stray dog joined a regiment.", 0.0), ("He liked it.", 4.0)], True)[0].startswith(
        "opening: line 1 states"
    )
    assert opening([("How does a dog outrank his owner?", 0.0)], True) == []
    assert opening([("A dog joined.", 0.0), ("But nobody asked him.", 2.5)], False) == [
        "opening: shot 1 is a still (or has no motion plan); frame 1 should already show the payoff moving"
    ]
    assert length(52.0) and not length(38.0)
    facts = [
        "He met President Wilson.",
        "President Harding received him.",
        "He passed review before President Coolidge.",
    ]
    assert counts("He met two presidents.", facts) == [
        "description: 'two presidents' does not match the era dossier (3 facts name a president)"
    ]
    assert counts("He met three presidents in 1921.", facts) == []
