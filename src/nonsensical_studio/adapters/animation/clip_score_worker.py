"""Runs inside ~/code/video-gen/.venv (torch, transformers, opencv), never imported by the studio.

usage: python clip_score_worker.py CLIP.mp4 SOURCE.png [SUBJECT [REFERENCE.png]]  -> prints one JSON line of scores

- regrowth: largest increase in strongly red pixels (comb, wattles) versus the first frame, as a share of the frame
- motion: mean optical-flow magnitude in pixels per frame at 256 px wide (0 = frozen)
- head: rise in CLIP zero-shot "a chicken's head with an eye and a beak" vs "a headless chicken" over the clip
  (measured: heads growing back 0.55-0.70, headless clips 0.06-0.14)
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
  Without a reference it is not measured: a headless chicken's crop is not stable enough (good takes fell 0.3-0.5)
"""

import json
import sys

import cv2
import numpy as np
import torch
from huggingface_hub import hf_hub_download
from PIL import Image
from transformers import (
    CLIPModel,
    CLIPProcessor,
    Owlv2ForObjectDetection,
    Owlv2Processor,
    Sam2VideoModel,
    Sam2VideoProcessor,
)

DEVICE = "mps"
EMBEDDER = "facebook/dinov2-small"
HEAD_LABELS = ["a chicken's head with an eye and a beak", "a headless chicken"]


def frames_of(path: str) -> list[np.ndarray]:
    cap, out = cv2.VideoCapture(path), list[np.ndarray]()
    while True:
        ok, frame = cap.read()
        if not ok:
            return out
        out.append(frame)


def saturation(bgr: np.ndarray) -> float:
    return float(cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)[..., 1].mean())


def red_share(bgr: np.ndarray) -> float:
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    red = ((h < 8) | (h > 172)) & (s > 120) & (v > 90)
    return float(red.mean())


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


def _small(frames: list[np.ndarray]) -> list[np.ndarray]:
    return [
        cv2.cvtColor(cv2.resize(f, (TRACK_WIDTH, int(TRACK_WIDTH * f.shape[0] / f.shape[1]))), cv2.COLOR_BGR2RGB)
        for f in frames
    ]


def find(first: np.ndarray, query: str) -> list[tuple[float, list[float]]]:
    """OWLv2 boxes (score, [x0, y0, x1, y1]) for a text query in one frame, best first."""
    height, width = first.shape[:2]
    processor = Owlv2Processor.from_pretrained(DETECTOR)
    detector = Owlv2ForObjectDetection.from_pretrained(DETECTOR).eval()
    with torch.no_grad():
        found = detector(**processor(text=[[query]], images=Image.fromarray(first), return_tensors="pt"))
    side = max(height, width)  # OWLv2 pads to a square
    hits = processor.post_process_grounded_object_detection(found, threshold=0.15, target_sizes=[(side, side)])[0]
    order = hits["scores"].argsort(descending=True)
    return [(float(hits["scores"][i]), [float(v) for v in hits["boxes"][i]]) for i in order]


def track(small: list[np.ndarray], box: list[float]) -> np.ndarray:
    """SAM 2.1 tiny mask of the boxed subject in every frame: bool array [frames, height, width]. On the GPU: the
    same masks as on the CPU in half the time (57 s -> 28 s for 65 frames, 2026-12-24)."""
    height, width = small[0].shape[:2]
    processor = Sam2VideoProcessor.from_pretrained(TRACKER)
    tracker = Sam2VideoModel.from_pretrained(TRACKER).to(DEVICE).eval()
    session = processor.init_video_session(video=small, inference_device=DEVICE, dtype=torch.float32)
    processor.add_inputs_to_inference_session(inference_session=session, frame_idx=0, obj_ids=[1], input_boxes=[[box]])
    masks = []
    with torch.no_grad():
        tracker(inference_session=session, frame_idx=0)
        for out in tracker.propagate_in_video_iterator(session):
            m = processor.post_process_masks([out.pred_masks.cpu()], original_sizes=[[height, width]], binarize=True)
            masks.append(m[0][0, 0].numpy().astype(bool))
    return np.stack(masks)


def _embedder() -> tuple[object, torch.nn.Module]:
    from transformers import AutoImageProcessor, AutoModel

    return AutoImageProcessor.from_pretrained(EMBEDDER), AutoModel.from_pretrained(EMBEDDER).eval()


def _embed(embedder: tuple[object, torch.nn.Module], picture: Image.Image) -> torch.Tensor:
    processor, model = embedder
    with torch.no_grad():
        out = model(**processor(images=picture, return_tensors="pt")).last_hidden_state[:, 0]  # type: ignore[operator]
    return torch.nn.functional.normalize(out, dim=-1)[0]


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
    shape = {
        "grow": round(float(rel.max()), 3),
        "shrink": round(float(rel.min()), 3),
        "jitter": round(jitter, 3),
        "subject_motion": round(subject_motion, 3),
    }
    if reference is None:
        return shape
    embedder = _embedder()
    ref_small = _small([reference])[0]
    ref_hits = find(ref_small, subject)
    ref_box = ref_hits[0][1] if ref_hits else [0, 0, ref_small.shape[1], ref_small.shape[0]]
    ref_mask = np.zeros(ref_small.shape[:2], bool)
    x0, y0, x1, y1 = (int(v) for v in ref_box)
    ref_mask[max(0, y0) : y1, max(0, x0) : x1] = True
    ref = _embed(embedder, _crop(reference, ref_mask))  # type: ignore[arg-type]
    sims = []
    for i in (0, len(frames) // 2, len(frames) - 1):
        crop = _crop(frames[i], masks[min(i, len(masks) - 1)])
        sims.append(float(_embed(embedder, crop) @ ref) if crop is not None else 0.0)
    return shape | {"identity": round(min(sims), 4), "identity_drop": round(sims[0] - min(sims), 4)}


class Aesthetic(torch.nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.layers = torch.nn.Sequential(
            torch.nn.Linear(768, 1024), torch.nn.Dropout(0.2), torch.nn.Linear(1024, 128), torch.nn.Dropout(0.2),
            torch.nn.Linear(128, 64), torch.nn.Dropout(0.1), torch.nn.Linear(64, 16), torch.nn.Linear(16, 1),
        )  # fmt: skip

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.layers(x)


def main() -> None:
    clip_path, source_path = sys.argv[1:3]
    subject = sys.argv[3] if len(sys.argv) > 3 else None
    reference_path = sys.argv[4] if len(sys.argv) > 4 else None
    frames = frames_of(clip_path)
    source = cv2.imread(source_path)
    if source is None:
        raise SystemExit(f"cannot read {source_path}")
    sampled = frames[:: max(1, len(frames) // 6)]

    model = CLIPModel.from_pretrained("openai/clip-vit-large-patch14").to(DEVICE).eval()
    processor = CLIPProcessor.from_pretrained("openai/clip-vit-large-patch14")
    head = Aesthetic()
    weights = hf_hub_download("camenduru/improved-aesthetic-predictor", "sac+logos+ava1-l14-linearMSE.pth")
    head.load_state_dict(torch.load(weights, map_location="cpu"))
    head = head.to(DEVICE).eval()

    pictures = [Image.fromarray(cv2.cvtColor(f, cv2.COLOR_BGR2RGB)) for f in [source, *sampled]]
    with torch.no_grad():
        inputs = processor(images=pictures, return_tensors="pt").to(DEVICE)
        emb = model.get_image_features(**inputs)
        if not isinstance(emb, torch.Tensor):  # transformers 5 returns an output object
            emb = emb.pooler_output
        emb = emb / emb.norm(dim=-1, keepdim=True)
        aesthetic = head(emb[1:].float()).squeeze(-1).mean().item()
        text = processor(text=HEAD_LABELS, return_tensors="pt", padding=True).to(DEVICE)
        words = model.get_text_features(**text)
        if not isinstance(words, torch.Tensor):
            words = words.pooler_output
        words = words / words.norm(dim=-1, keepdim=True)
        frame_emb = emb[1:]
        heads = (model.logit_scale.exp() * frame_emb @ words.T).softmax(-1)[:, 0]
        head_rise = (heads.max() - heads[0]).item()
        drift = (emb[1:] @ emb[0]).min().item()

    base = red_share(frames[0])
    mags = flows(frames)
    mean_motion, peak_motion = motion(mags)
    scores = {
        "regrowth": round(max(red_share(f) for f in frames) - base, 5),
        "head": round(head_rise, 3),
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
