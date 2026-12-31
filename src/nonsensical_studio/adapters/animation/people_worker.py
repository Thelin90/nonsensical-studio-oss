"""Runs inside ~/code/video-gen/.venv (torch, transformers, opencv), never imported by the studio.

usage: python people_worker.py CLIP.mp4 STILL.png FRAMES QUERY [QUERY ...]  -> one JSON line

OWLv2 (Apache 2.0) looks for every QUERY (e.g. "person") in the still and in FRAMES evenly sampled frames of the take.
Prints {"times": [seconds], "still": [box], "frames": [[box]]}, a box being [score, x0, y0, x1, y1] as a share of the
picture, every detection above FLOOR. domain/animation/people.py decides who appeared or faded.
"""

import json
import sys
from pathlib import Path

import cv2
import torch
from PIL import Image
from torch.utils.data import DataLoader
from transformers import Owlv2ForObjectDetection, Owlv2Processor

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the package, for the shared hardware choice
from nonsensical_studio.adapters.project.torch_runtime import DEVICE, loader  # noqa: E402

DETECTOR = "google/owlv2-base-patch16-ensemble"
FLOOR = 0.1  # low, so a fading person is still found with a weak score
BATCH = 4


def sampled(path: str, count: int) -> tuple[list[float], list[Image.Image]]:
    """COUNT evenly spaced frames and their times, decoding only those."""
    cap = cv2.VideoCapture(path)
    fps, total = cap.get(cv2.CAP_PROP_FPS) or 24.0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    picks = {round(i * (total - 1) / max(count - 1, 1)) for i in range(count)}
    times, pictures = [], []
    for k in range(total):
        if not cap.grab():
            break
        if k in picks:
            times.append(round(k / fps, 2))
            pictures.append(Image.fromarray(cv2.cvtColor(cap.retrieve()[1], cv2.COLOR_BGR2RGB)))
    return times, pictures


def main() -> None:
    clip, still, count, queries = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4:]
    times, pictures = sampled(clip, count)
    processor = Owlv2Processor.from_pretrained(DETECTOR)
    model = Owlv2ForObjectDetection.from_pretrained(DETECTOR).eval().to(DEVICE)
    boxes: list[list[list[float]]] = []  # per picture, the still first
    pictures.insert(0, Image.open(still).convert("RGB"))  # a list is a map-style Dataset, kept in order
    for images in DataLoader(pictures, collate_fn=list, **loader(BATCH)):  # type: ignore[arg-type]
        inputs = processor(text=[queries] * len(images), images=images, return_tensors="pt").to(DEVICE)
        with torch.inference_mode():
            found = model(**inputs)
        found.logits, found.pred_boxes = found.logits.cpu(), found.pred_boxes.cpu()  # one copy per batch
        sides = [(max(im.size), max(im.size)) for im in images]  # OWLv2 pads to a square
        hits = processor.post_process_grounded_object_detection(found, threshold=FLOOR, target_sizes=sides)
        for image, hit in zip(images, hits, strict=True):
            w, h = image.size
            boxes.append([[round(s, 3), *(round(v / d, 4) for v, d in zip(b, (w, h, w, h), strict=True))]
                          for s, b in zip(hit["scores"].tolist(), hit["boxes"].tolist(), strict=True)])  # fmt: skip
    print(json.dumps({"times": times, "still": boxes[0], "frames": boxes[1:]}), flush=True)


if __name__ == "__main__":
    main()
