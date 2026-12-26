"""The feature-group registry: which model or classifier, at which revision, with which code and params, made each
feature (docs/data-lake.md, "Words used"). group_version hashes all of it, so any change re-versions the group."""

import subprocess
from pathlib import Path
from typing import Any

from nonsensical_studio.adapters.lake.media_codec import ffmpeg_version
from nonsensical_studio.config import PACKAGE
from nonsensical_studio.domain.animation import clip_quality as gate
from nonsensical_studio.domain.llm.context import version

HF_HUB = Path.home() / ".cache" / "huggingface" / "hub"
WORKER = PACKAGE / "adapters" / "animation" / "clip_score_worker.py"
CLIP, AESTHETIC = "openai/clip-vit-large-patch14", "camenduru/improved-aesthetic-predictor"


def hf_revision(repo: str) -> str:
    """The commit sha of a model in the local Hugging Face cache (what actually ran)."""
    ref = HF_HUB / f"models--{repo.replace('/', '--')}" / "refs" / "main"
    return ref.read_text().strip() if ref.exists() else "unknown"


def opencv_version() -> str:
    """OpenCV runs in the worker venv (the studio never imports it): ask that venv for its version."""
    py = Path.home() / "code" / "video-gen" / ".venv" / "bin" / "python"
    out = subprocess.run([str(py), "-c", "import cv2; print(cv2.__version__)"], capture_output=True, text=True)
    return out.stdout.strip() or "unknown"


def blob_sha(path: Path) -> str:
    """git's hash of a file's content: the code version, even before it is committed."""
    return subprocess.run(["git", "hash-object", str(path)], capture_output=True, text=True, check=True).stdout[:12]


def registry(judge_model: str, judge_template: str, judge_lessons: list[str], opencv: str) -> list[dict[str, Any]]:
    worker, judges = blob_sha(WORKER), blob_sha(PACKAGE / "adapters" / "llm" / "judges.py")
    models = lambda *repos: {r: hf_revision(r) for r in repos}  # noqa: E731
    rows: list[tuple[str, str, Any, str, dict[str, Any], list[str]]] = [
        ("red_regrowth", "red-pixel share", [], worker, {"opencv": opencv, "only": "--part"}, ["regrowth"]),
        ("clip_head", "CLIP zero-shot", models(CLIP), worker,
         {"prompts": ["SUBJECT with its PART", "SUBJECT missing its PART"], "only": "--part"}, ["head"]),
        ("clip_drift", "CLIP similarity to the still", models(CLIP), worker, {}, ["drift"]),
        ("laion_aesthetic", "LAION improved aesthetic predictor on CLIP ViT-L/14", models(AESTHETIC, CLIP), worker,
         {"weights": "sac+logos+ava1-l14-linearMSE.pth"}, ["aesthetic"]),
        ("farneback_flow", "OpenCV Farneback optical flow", [], worker, {"opencv": opencv, "width": 256},
         ["motion", "peak_motion"]),
        ("laplacian_sharpness", "OpenCV Laplacian variance", [], worker, {"opencv": opencv}, ["sharpness"]),
        ("subject_track", "OWLv2 box + SAM 2.1 mask tracking",
         models("google/owlv2-base-patch16-ensemble", "facebook/sam2.1-hiera-tiny"), worker, {}, ["grow", "shrink"]),
        ("gate_rules", "domain/animation/clip_quality.py thresholds", [],
         blob_sha(PACKAGE / "domain" / "animation" / "clip_quality.py"),
         {k: v for k, v in vars(gate).items() if k.isupper()}, ["passed", "problems"]),
        ("claude_judge", "open vision model via an OpenAI-compatible server (adapters/llm/llm.py)",
         {judge_model: judge_model}, judges, {"template": judge_template, "lessons": sorted(judge_lessons)},
         ["passed", "categories", "reasons"]),
        ("contact_sheet", "ffmpeg tile + WebP q90", [], judges,
         {"ffmpeg": ffmpeg_version(), "frames": 6, "webp_quality": 90}, ["sheet", "ends"]),
        ("review", "human review (just review)", [], "", {}, ["label", "note", "status"]),
    ]  # fmt: skip
    keys = ("feature_group", "producer", "model_ids", "code_version", "params", "outputs")
    groups = [dict(zip(keys, row, strict=True)) for row in rows]
    for g in groups:
        g["group_version"] = version(g["producer"], g["model_ids"], g["code_version"], g["params"])
    return groups
