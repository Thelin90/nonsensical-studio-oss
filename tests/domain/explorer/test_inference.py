from nonsensical_studio.domain.explorer.inference import (
    classify,
    elapsed_seconds,
    estimate,
    gpu_stats,
    headline,
    job_dag,
    job_progress,
    memory_level,
    verdict,
)


def test_classify_names_the_model_project_and_shot() -> None:
    wan = "/x/.venv/bin/python /x/src/adapters/animation/wan_worker.py"
    wan += " /x/projects/mike-headless-chicken/shots/09.png out.mp4"
    assert classify(wan) == {"what": "Wan 2.2 TI2V-5B: image -> video", "timing_model": "wan2.2-ti2v-5b",
                             "project": "mike-headless-chicken", "shot": 9}  # fmt: skip
    job = classify(".venv/bin/python -m nonsensical_studio animate mike-headless-chicken 9 --candidates 3")
    assert job is not None and job["what"] == "studio: animate" and job["project"] == "mike-headless-chicken"
    assert classify("/System/Library/mdworker_shared -s mdworker") is None
    assert classify(".venv/bin/python -m nonsensical_studio lake-ui --no-open") is None


def test_elapsed_and_estimate() -> None:
    assert elapsed_seconds("18:05") == 1085 and elapsed_seconds("03:21:17") == 12077
    assert elapsed_seconds("2-00:00:01") == 172801
    t = [{"model": "wan", "ok": True, "seconds": s, "tag": "a"} for s in (1800, 1900, 2000)]
    assert estimate(t, "wan", 1085) == {"typical": 1900, "left": 815, "runs": 3, "tag": "a"}
    assert estimate(t, None, 5) is None and estimate([], "wan", 5) is None


def test_gpu_stats_from_ioreg() -> None:
    out = (
        '"PerformanceStatistics" = {"Alloc system memory"=22532407296,"Renderer Utilization %"=17,'
        '"Device Utilization %"=95,"In use system memory"=15785132032}'
    )
    assert gpu_stats(out, 24 * 1024**3) == {"busy": 95, "renderer": 17, "memory_gb": 14.7, "allocated_gb": 21.0,
                                            "total_gb": 24.0}  # fmt: skip
    assert gpu_stats("nothing", 1) is None


def test_plain_verdicts_job_progress_and_headline() -> None:
    frozen = {"problems": ["barely moves (motion 0.02)", "nothing really moves (peak motion 0.13)"], "scores": {"m": 1}}
    assert verdict(frozen) == {"ok": False, "by": "check", "text": "almost nothing moves"}
    assert verdict({"judge": False, "judge_categories": ["intruder"]})["text"] == "something extra appears in the frame"
    assert verdict({"judge": True, "scores": {"m": 1}})["text"] == "passed the checks and the judge"
    assert verdict({"label": "shape_change", "judge": True})["by"] == "you"
    p = job_progress("mike 9 --candidates 3 --cache 0.05", [frozen], "Generate video")
    assert p["shots"] == [9] and (p["take"], p["of"]) == (2, 3)
    assert [c["state"] for c in p["chips"]] == ["done", "running", "waiting"]
    assert memory_level(15.5, 16) == "full" and memory_level(13, 16) == "tight" and memory_level(2, 16) == "ok"
    job = {"what": "studio: animate", "project": "mike", "plan": p, "estimate": {"left": 960, "typical": 2400}}
    line = headline(job, None, 0)
    assert line.startswith("Animating shot 9 of mike: take 2 of 3, about 16 min left (done around ")
    assert headline(None, None, 0) == "Nothing is running."


def test_job_dag_lanes() -> None:
    args = "mike 1 9 --candidates 2"
    pre = job_dag(args, [], [], {"kind": "claude", "shot": None}, eval_done=False)
    assert [lane["name"] for lane in pre] == ["Before animating", "Shot 1", "Shot 9"]
    assert pre[0]["steps"][1]["state"] == "running" and pre[1]["steps"][0]["state"] == "waiting"
    frozen = {"shot": 1, "problems": ["barely moves (motion 0.02)"], "scores": {"m": 1}}
    gen = job_dag(args, [frozen], [], {"kind": "wan", "shot": 1}, eval_done=True)
    shot1 = gen[1]["steps"]
    assert shot1[0]["state"] == "failed" and shot1[0]["note"] == "almost nothing moves"
    assert shot1[1]["state"] == "running" and shot1[1]["gpu"] and shot1[2]["label"] == "Pick the best"
    assert gen[2]["steps"][0]["state"] == "waiting"
