"""Runs inside ~/code/video-gen/.venv (torch, transformers, opencv), never imported by the studio.

usage: python clip_score_worker.py CLIP.mp4 SOURCE.png [SUBJECT [REFERENCE.png]] [--part=PART]
  -> prints one JSON line of scores

Only with --part (a body part the subject is missing; 0 otherwise):
- regrowth: largest increase in strongly red pixels versus the first frame, as a share of the frame
- head: rise in CLIP zero-shot "SUBJECT with its PART" vs "SUBJECT missing its PART" over the clip

- motion: mean optical-flow magnitude in pixels per frame at 256 px wide (0 = frozen)
- drift: lowest CLIP similarity of any frame to the source still (1 = identical)
- aesthetic: LAION improved aesthetic predictor (Apache 2.0) on CLIP ViT-L/14, mean over sampled frames (1-10)
- sharpness: mean Laplacian variance of sampled frames, relative to the source still (1 = as sharp)
- grow / shrink: with SUBJECT (e.g. "a white chicken"), OWLv2 (Apache 2.0) finds it in frame 1 and SAM 2.1 tiny
  (Apache 2.0) tracks its mask through the clip; largest and smallest mask area relative to frame 1.
  Catches bodies that morph or sink, which whole-frame optical flow cannot tell from real motion.
- peak_motion: mean over frames of the 99th percentile of flow (frozen shots stay below ~0.3)
- subject_motion: mean flow inside the tracked subject's mask over mean flow outside it (a stiff subject in a moving
  scene stays low; a camera push-in moves both alike)
- jitter: mean absolute second difference of the subject's mask area relative to frame 1, x100: smooth motion stays
  low, parts that change shape from frame to frame (ears flickering) score high
- identity / identity_drop: only with REFERENCE (a project's refs/subject.png): DINOv2-small (Apache 2.0) cosine of
  the subject's crop (mask box) in the first, middle and last frame to the reference's subject; identity is the
  lowest, identity_drop the fall from frame 1 to the lowest: the subject turning into another animal during the take.
  Without a reference it is not measured: a subject missing a part crops too unevenly (good takes fell 0.3-0.5)
"""

import json
import sys
from functools import cache
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import torch
from huggingface_hub import hf_hub_download
from PIL import Image
from transformers import (
    AutoImageProcessor,
    AutoModel,
    CLIPModel,
    CLIPProcessor,
    Owlv2ForObjectDetection,
    Owlv2Processor,
    Sam2VideoModel,
    Sam2VideoProcessor,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the package, for the shared hardware choice
from nonsensical_studio.adapters.project.torch_runtime import DEVICE, HALF, free  # noqa: E402

EMBEDDER = "facebook/dinov2-small"


def part_labels(subject: str, part: str) -> list[str]:
    return [f"{subject} with its {part}", f"{subject} missing its {part}"]


def frames_of(path: str) -> list[np.ndarray]:
    cap, out = cv2.VideoCapture(path), list[np.ndarray]()
    while (frame := cap.read()[1]) is not None:
        out.append(frame)
    return out


def saturation(bgr: np.ndarray) -> float:
    return float(cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)[..., 1].mean())


def red_share(bgr: np.ndarray) -> float:
    h, s, v = cv2.split(cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV))
    return float((((h < 8) | (h > 172)) & (s > 120) & (v > 90)).mean())


def flows(frames: list[np.ndarray]) -> list[np.ndarray]:
    """Farneback flow magnitude between each pair of frames at 256 px wide, computed once and reused."""
    small = [cv2.cvtColor(cv2.resize(f, (256, int(256 * f.shape[0] / f.shape[1]))), cv2.COLOR_BGR2GRAY) for f in frames]
    pairs = zip(small, small[1:], strict=False)
    flow = cv2.calcOpticalFlowFarneback
    return [np.linalg.norm(flow(a, b, None, 0.5, 3, 15, 3, 5, 1.2, 0), axis=2) for a, b in pairs]


def motion(mags: list[np.ndarray]) -> tuple[float, float]:
    """Mean flow (how much moves overall) and peak flow (99th percentile: does anything really move)."""
    if not mags:
        return 0.0, 0.0
    return float(np.mean([m.mean() for m in mags])), float(np.mean([np.percentile(m, 99) for m in mags]))


def sharpness(bgr: np.ndarray) -> float:
    gray = cv2.cvtColor(cv2.resize(bgr, (480, int(480 * bgr.shape[0] / bgr.shape[1]))), cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


TRACK_WIDTH = 352
DETECTOR = "google/owlv2-base-patch16-ensemble"
TRACKER = "facebook/sam2.1-hiera-tiny"
TRACK_DTYPE = HALF if HALF is torch.float32 else torch.float16  # fp16 masks match fp32; bf16 drifts 2%


def _small(frames: list[np.ndarray]) -> list[np.ndarray]:
    return [
        cv2.cvtColor(cv2.resize(f, (TRACK_WIDTH, int(TRACK_WIDTH * f.shape[0] / f.shape[1]))), cv2.COLOR_BGR2RGB)
        for f in frames
    ]


@cache
def load(model: Any, processor: Any, name: str) -> tuple:
    """(processor, model in eval mode on DEVICE), loaded once per process."""
    return processor.from_pretrained(name), model.from_pretrained(name, attn_implementation="sdpa").to(DEVICE).eval()


def find(first: np.ndarray, query: str) -> list[tuple[float, list[float]]]:
    """OWLv2 boxes (score, [x0, y0, x1, y1]) for a text query in one frame, best first."""
    height, width = first.shape[:2]
    processor, detector = load(Owlv2ForObjectDetection, Owlv2Processor, DETECTOR)
    with torch.inference_mode():
        found = detector(**processor(text=[[query]], images=Image.fromarray(first), return_tensors="pt").to(DEVICE))
    side = max(height, width)  # OWLv2 pads to a square
    hits = processor.post_process_grounded_object_detection(found, threshold=0.15, target_sizes=[(side, side)])[0]
    order = hits["scores"].argsort(descending=True).cpu()
    return list(zip(hits["scores"].cpu()[order].tolist(), hits["boxes"].cpu()[order].tolist(), strict=True))


def track(small: list[np.ndarray], box: list[float]) -> np.ndarray:
    """SAM 2.1 tiny mask of the boxed subject in every frame: bool array [frames, height, width]."""
    processor, tracker = load(Sam2VideoModel, Sam2VideoProcessor, TRACKER)
    session = processor.init_video_session(video=small, inference_device=DEVICE, dtype=TRACK_DTYPE)
    processor.add_inputs_to_inference_session(inference_session=session, frame_idx=0, obj_ids=[1], input_boxes=[[box]])
    with torch.inference_mode():
        tracker.to(TRACK_DTYPE)(inference_session=session, frame_idx=0)
        low = list(torch.cat([o.pred_masks for o in tracker.propagate_in_video_iterator(session)]).float().cpu())
    masks = processor.post_process_masks([m[None] for m in low], original_sizes=[small[0].shape[:2]] * len(low))
    return torch.cat(masks)[:, 0].numpy().astype(bool)


def embed(pictures: list[Image.Image]) -> torch.Tensor:
    """DINOv2 class-token embeddings of all pictures in one forward, L2-normalised, on the CPU."""
    processor, model = load(AutoModel, AutoImageProcessor, EMBEDDER)
    with torch.inference_mode():
        out = model(**processor(images=pictures, return_tensors="pt").to(DEVICE)).last_hidden_state[:, 0]
    return torch.nn.functional.normalize(out, dim=-1).cpu()


def _crop(frame: np.ndarray, mask: np.ndarray) -> Image.Image | None:
    """The subject's box in a full-size BGR frame, from its mask at tracking size."""
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    scale = frame.shape[1] / mask.shape[1]
    x0, x1, y0, y1 = (int(v * scale) for v in (xs.min(), xs.max() + 1, ys.min(), ys.max() + 1))
    return Image.fromarray(cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_BGR2RGB))


def subject_scores(
    frames: list[np.ndarray], mags: list[np.ndarray], subject: str, reference: np.ndarray | None
) -> dict:
    """grow, shrink, jitter, subject_motion, identity and identity_drop of the tracked subject (see the docstring
    at the top); {} when the subject is not found or too small to judge."""
    small = _small(frames)
    hits = find(small[0], subject)
    if not hits:
        return {}
    masks = track(small, hits[0][1])
    areas = masks.reshape(len(masks), -1).sum(axis=1).astype(float)
    if areas[0] < 50:
        return {}
    rel = areas / areas[0]
    jitter = float(np.abs(np.diff(rel, 2)).mean()) * 100 if len(rel) > 2 else 0.0
    inside, outside = [], []
    for mag, mask in zip(mags, masks, strict=False):
        m = cv2.resize(mask.astype(np.uint8), (mag.shape[1], mag.shape[0]), interpolation=cv2.INTER_NEAREST) > 0
        if m.any() and (~m).any():
            inside.append(float(mag[m].mean()))
            outside.append(float(mag[~m].mean()))
    subject_motion = float(np.mean(inside) / max(np.mean(outside), 1e-3)) if inside else 1.0
    values = rel.max(), rel.min(), jitter, subject_motion
    shape = {k: round(float(v), 3) for k, v in zip(("grow", "shrink", "jitter", "subject_motion"), values, strict=True)}
    if reference is None:
        return shape
    ref_small = _small([reference])[0]
    ref_hits = find(ref_small, subject)
    ref_box = ref_hits[0][1] if ref_hits else [0, 0, ref_small.shape[1], ref_small.shape[0]]
    ref_mask = np.zeros(ref_small.shape[:2], bool)
    x0, y0, x1, y1 = (int(v) for v in ref_box)
    ref_mask[max(0, y0) : y1, max(0, x0) : x1] = True
    crops = [_crop(frames[i], masks[min(i, len(masks) - 1)]) for i in (0, len(frames) // 2, len(frames) - 1)]
    vecs = iter(embed([_crop(reference, ref_mask), *(c for c in crops if c is not None)]))  # type: ignore[list-item]
    ref = next(vecs)
    sims = [float(next(vecs) @ ref) if c is not None else 0.0 for c in crops]
    return shape | {"identity": round(min(sims), 4), "identity_drop": round(sims[0] - min(sims), 4)}


def aesthetic_head() -> torch.nn.Module:
    """The LAION predictor's MLP (dropouts kept so the checkpoint's layer numbers match), on DEVICE."""
    head = torch.nn.Sequential(
        torch.nn.Linear(768, 1024), torch.nn.Dropout(0.2), torch.nn.Linear(1024, 128), torch.nn.Dropout(0.2),
        torch.nn.Linear(128, 64), torch.nn.Dropout(0.1), torch.nn.Linear(64, 16), torch.nn.Linear(16, 1),
    )  # fmt: skip
    weights = hf_hub_download("camenduru/improved-aesthetic-predictor", "sac+logos+ava1-l14-linearMSE.pth")
    head.load_state_dict({k.removeprefix("layers."): v for k, v in torch.load(weights, map_location="cpu").items()})
    return head.to(DEVICE).eval()


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    part = next((a.removeprefix("--part=") for a in sys.argv if a.startswith("--part=")), "")
    clip_path, source_path = args[:2]
    subject = args[2] if len(args) > 2 else None
    reference_path = args[3] if len(args) > 3 else None
    frames = frames_of(clip_path)
    source = cv2.imread(source_path)
    if source is None:
        raise SystemExit(f"cannot read {source_path}")
    sampled = frames[:: max(1, len(frames) // 6)]

    processor, model = load(CLIPModel, CLIPProcessor, "openai/clip-vit-large-patch14")
    pictures = [Image.fromarray(cv2.cvtColor(f, cv2.COLOR_BGR2RGB)) for f in [source, *sampled]]
    norm = torch.nn.functional.normalize
    with torch.inference_mode():  # pooled output -> projection: get_*_features changed return type across versions
        inputs = processor(images=pictures, return_tensors="pt").to(DEVICE)
        emb = norm(model.visual_projection(model.vision_model(**inputs).pooler_output), dim=-1)
        text = processor(text=part_labels(subject or "the subject", part or "head"), return_tensors="pt",
                         padding=True).to(DEVICE)  # fmt: skip
        words = norm(model.text_projection(model.text_model(**text).pooler_output), dim=-1)
        heads = (model.logit_scale.exp() * emb[1:] @ words.T).softmax(-1)[:, 0]
        aesthetic, head_rise, drift = torch.stack([
            aesthetic_head()(emb[1:]).mean(), heads.max() - heads[0], (emb[1:] @ emb[0]).min()
        ]).tolist()  # fmt: skip
    free()

    mags = flows(frames)
    mean_motion, peak_motion = motion(mags)
    scores = {
        "regrowth": round(max(red_share(f) for f in frames) - red_share(frames[0]), 5) if part else 0.0,
        "head": round(head_rise, 3) if part else 0.0,
        "motion": round(mean_motion, 3),
        "peak_motion": round(peak_motion, 3),
        "drift": round(drift, 4),
        "aesthetic": round(aesthetic, 3),
        "restyle": round(abs(saturation(frames[min(6, len(frames) - 1)]) - saturation(frames[0])), 2),
        "sharpness": round(float(np.mean([sharpness(f) for f in sampled])) / max(sharpness(source), 1e-6), 3),
    }
    if subject:
        reference = cv2.imread(reference_path) if reference_path else None
        if reference_path and reference is None:
            raise SystemExit(f"cannot read {reference_path}")
        scores |= subject_scores(frames, mags, subject, reference)
    print(json.dumps(scores))


if __name__ == "__main__":
    main()
