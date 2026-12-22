"""The feature-group registry: which model or classifier, at which revision, with which code and params, made each
feature (docs/data-lake.md, "Words used"). group_version is a hash of all of it, so any change re-versions the group.
"""

import subprocess
from pathlib import Path
from typing import Any

from nonsensical_studio.adapters.lake.media_codec import ffmpeg_version
from nonsensical_studio.config import PACKAGE
from nonsensical_studio.domain.animation import clip_quality as gate
from nonsensical_studio.domain.llm.context import version

HF_HUB = Path.home() / ".cache" / "huggingface" / "hub"
WORKER = PACKAGE / "adapters" / "animation" / "clip_score_worker.py"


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
    out = subprocess.run(["git", "hash-object", str(path)], capture_output=True, text=True, check=True).stdout
    return out.strip()[:12]


def registry(judge_model: str, judge_template: str, judge_lessons: list[str], opencv: str) -> list[dict[str, Any]]:
    worker = blob_sha(WORKER)
    clip = "openai/clip-vit-large-patch14"
    groups: list[dict[str, Any]] = [
        {
            "feature_group": "red_regrowth",
            "producer": "red-pixel share",
            "model_ids": [],
            "code_version": worker,
            "params": {"opencv": opencv},
            "outputs": ["regrowth"],
        },
        {
            "feature_group": "clip_head",
            "producer": "CLIP zero-shot",
            "model_ids": {clip: hf_revision(clip)},
            "code_version": worker,
            "params": {"prompts": ["a chicken's head with an eye and a beak", "a headless chicken"]},
            "outputs": ["head"],
        },
        {
            "feature_group": "clip_drift",
            "producer": "CLIP similarity to the still",
            "model_ids": {clip: hf_revision(clip)},
            "code_version": worker,
            "params": {},
            "outputs": ["drift"],
        },
        {
            "feature_group": "laion_aesthetic",
            "producer": "LAION improved aesthetic predictor on CLIP ViT-L/14",
            "model_ids": {
                "camenduru/improved-aesthetic-predictor": hf_revision("camenduru/improved-aesthetic-predictor"),
                clip: hf_revision(clip),
            },
            "code_version": worker,
            "params": {"weights": "sac+logos+ava1-l14-linearMSE.pth"},
            "outputs": ["aesthetic"],
        },
        {
            "feature_group": "farneback_flow",
            "producer": "OpenCV Farneback optical flow",
            "model_ids": [],
            "code_version": worker,
            "params": {"opencv": opencv, "width": 256},
            "outputs": ["motion", "peak_motion"],
        },
        {
            "feature_group": "laplacian_sharpness",
            "producer": "OpenCV Laplacian variance",
            "model_ids": [],
            "code_version": worker,
            "params": {"opencv": opencv},
            "outputs": ["sharpness"],
        },
        {
            "feature_group": "subject_track",
            "producer": "OWLv2 box + SAM 2.1 mask tracking",
            "model_ids": {
                m: hf_revision(m) for m in ("google/owlv2-base-patch16-ensemble", "facebook/sam2.1-hiera-tiny")
            },
            "code_version": worker,
            "params": {},
            "outputs": ["grow", "shrink"],
        },
        {
            "feature_group": "gate_rules",
            "producer": "domain/animation/clip_quality.py thresholds",
            "model_ids": [],
            "code_version": blob_sha(PACKAGE / "domain" / "animation" / "clip_quality.py"),
            "params": {k: v for k, v in vars(gate).items() if k.isupper()},
            "outputs": ["passed", "problems"],
        },
        {
            "feature_group": "claude_judge",
            "producer": "open vision model via an OpenAI-compatible server (adapters/llm/llm.py)",
            "model_ids": {judge_model: judge_model},
            "code_version": blob_sha(PACKAGE / "adapters" / "llm" / "judges.py"),
            "params": {"template": judge_template, "lessons": sorted(judge_lessons)},
            "outputs": ["passed", "categories", "reasons"],
        },
        {
            "feature_group": "contact_sheet",
            "producer": "ffmpeg tile + WebP q90",
            "model_ids": [],
            "code_version": blob_sha(PACKAGE / "adapters" / "llm" / "judges.py"),
            "params": {"ffmpeg": ffmpeg_version(), "frames": 6, "webp_quality": 90},
            "outputs": ["sheet", "ends"],
        },
        {
            "feature_group": "review",
            "producer": "human review (just review)",
            "model_ids": [],
            "code_version": "",
            "params": {},
            "outputs": ["label", "note", "status"],
        },
    ]
    for g in groups:
        g["group_version"] = version(g["producer"], g["model_ids"], g["code_version"], g["params"])
    return groups
