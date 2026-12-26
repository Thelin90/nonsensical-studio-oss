"""Runs inside ~/code/video-gen/.venv (torch, transformers, opencv), never imported by the studio.

Usage: edit_mask_worker.py SUBJECT ORIGINAL EDITED OUT.npz

Writes the subject mask in each picture (OWLv2 box, SAM 2.1 tiny mask, both Apache 2.0), the subject's box in the
original and the changed pixels, then prints one JSON line with their shares of the picture.
"""

import json
import sys
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import Owlv2ForObjectDetection, Owlv2Processor, Sam2Model, Sam2Processor

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the package, for the shared hardware choice
from nonsensical_studio.adapters.project.torch_runtime import DEVICE  # noqa: E402

DETECTOR = "google/owlv2-base-patch16-ensemble"
SEGMENTER = "facebook/sam2.1-hiera-tiny"
CHANGED = 25  # mean RGB difference after a 6 px blur: a redrawn part, above the edit's texture noise


def subject(picture: Image.Image, query: str, owl: tuple, sam: tuple) -> tuple[np.ndarray, list[float]]:
    """(bool mask, box) of the best OWLv2 hit, segmented by SAM 2.1."""
    owl_p, owl_m = owl
    with torch.inference_mode():
        found = owl_m(**owl_p(text=[[query]], images=picture, return_tensors="pt").to(DEVICE))
    side = max(picture.size)  # OWLv2 pads to a square
    hits = owl_p.post_process_grounded_object_detection(found, threshold=0.1, target_sizes=[(side, side)])[0]
    if len(hits["scores"]) == 0:
        return np.zeros((picture.height, picture.width), bool), [0.0, 0.0, 0.0, 0.0]
    box = hits["boxes"][hits["scores"].argmax()].tolist()
    sam_p, sam_m = sam
    inputs = sam_p(images=picture, input_boxes=[[box]], return_tensors="pt")
    with torch.inference_mode():
        out = sam_m(**inputs.to(DEVICE), multimask_output=False)
    mask = sam_p.post_process_masks(out.pred_masks.cpu(), inputs["original_sizes"].cpu())[0][0, 0].numpy().astype(bool)
    return mask, box


def main() -> None:
    query, original, edited, out = sys.argv[1:5]
    before, after = Image.open(original).convert("RGB"), Image.open(edited).convert("RGB")
    if after.size != before.size:
        after = after.resize(before.size, Image.Resampling.LANCZOS)
    owl = Owlv2Processor.from_pretrained(DETECTOR), Owlv2ForObjectDetection.from_pretrained(DETECTOR).to(DEVICE).eval()
    sam = Sam2Processor.from_pretrained(SEGMENTER), Sam2Model.from_pretrained(SEGMENTER).to(DEVICE).eval()
    subject_before, box = subject(before, query, owl, sam)
    subject_after, _ = subject(after, query, owl, sam)
    box_before = np.zeros_like(subject_before)
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    box_before[max(y0, 0) : y1, max(x0, 0) : x1] = True
    diff = np.abs(np.asarray(before, np.float32) - np.asarray(after, np.float32)).mean(2)
    changed = cv2.GaussianBlur(diff, (0, 0), 6) > CHANGED
    np.savez_compressed(out, subject_before=subject_before, subject_after=subject_after, box_before=box_before,
                        changed=changed)  # fmt: skip
    parts = {"subject_before": subject_before, "subject_after": subject_after, "changed": changed}
    shares = {k: round(float(v.mean()), 4) for k, v in parts.items()}
    print(json.dumps(shares))


if __name__ == "__main__":
    main()
