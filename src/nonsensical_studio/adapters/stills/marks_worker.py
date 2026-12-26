"""Runs inside ~/code/video-gen/.venv. Usage: marks_worker.py STILL CLEAN

Finds stray marks near the top and bottom edges (OWLv2, Apache 2.0), writes the still with them painted out to
CLEAN (OpenCV inpainting) and prints one JSON line with the boxes removed.
"""

import json
import sys
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import Owlv2ForObjectDetection, Owlv2Processor

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the package: marks rules and the shared hardware choice
from nonsensical_studio.adapters.project.torch_runtime import DEVICE  # noqa: E402
from nonsensical_studio.domain.stills.marks import QUERIES, stray_marks  # noqa: E402

DETECTOR = "google/owlv2-base-patch16-ensemble"
PAD, RADIUS = 10, 9  # px around each box, and the inpainting radius


def main() -> None:
    path, clean = sys.argv[1:3]
    picture = Image.open(path).convert("RGB")
    processor = Owlv2Processor.from_pretrained(DETECTOR)
    model = Owlv2ForObjectDetection.from_pretrained(DETECTOR, attn_implementation="sdpa").to(DEVICE).eval()
    with torch.inference_mode():
        found = model(**processor(text=[list(QUERIES)], images=picture, return_tensors="pt").to(DEVICE))
    side = max(picture.size)  # OWLv2 pads to a square
    hits = processor.post_process_grounded_object_detection(found, threshold=0.05, target_sizes=[(side, side)])[0]
    scored = [(s, tuple(b)) for s, b in zip(hits["scores"].tolist(), hits["boxes"].tolist(), strict=True)]
    marks = stray_marks(scored, picture.width, picture.height)
    if marks:
        bgr = cv2.cvtColor(np.asarray(picture), cv2.COLOR_RGB2BGR)
        mask = np.zeros(bgr.shape[:2], np.uint8)
        for x0, y0, x1, y1 in marks:
            mask[max(int(y0) - PAD, 0) : int(y1) + PAD, max(int(x0) - PAD, 0) : int(x1) + PAD] = 255
        cv2.imwrite(clean, cv2.inpaint(bgr, mask, RADIUS, cv2.INPAINT_TELEA))
    print(json.dumps({"removed": [[round(v) for v in box] for box in marks]}))


if __name__ == "__main__":
    main()
