"""Runs inside ~/code/video-gen/.venv (torch, transformers), never imported by the studio.

usage: python still_identity_worker.py SUBJECT REFERENCE.png STILL.png [STILL.png ...]  -> one JSON line

Is the recurring subject the same animal in every still? OWLv2 (Apache 2.0) finds SUBJECT in each picture and
DINOv2-small (Apache 2.0) embeds the crop: DINO features separate individual animals and breeds far better than
CLIP's semantic ones. identity = cosine similarity of each crop to the reference crop (1 = the same picture).
A still where the subject is not found gets identity null.
"""

import json
import sys

import torch
from PIL import Image
from transformers import AutoImageProcessor, AutoModel, Owlv2ForObjectDetection, Owlv2Processor

DETECTOR = "google/owlv2-base-patch16-ensemble"
EMBEDDER = "facebook/dinov2-small"


def main() -> None:
    torch.set_num_threads(2)
    subject, reference, stills = sys.argv[1], sys.argv[2], sys.argv[3:]
    owl_p, owl = Owlv2Processor.from_pretrained(DETECTOR), Owlv2ForObjectDetection.from_pretrained(DETECTOR).eval()
    dino_p, dino = AutoImageProcessor.from_pretrained(EMBEDDER), AutoModel.from_pretrained(EMBEDDER).eval()

    def crop(path: str) -> Image.Image | None:
        image = Image.open(path).convert("RGB")
        side = max(image.size)  # OWLv2 pads to a square
        with torch.no_grad():
            found = owl(**owl_p(text=[[subject]], images=image, return_tensors="pt"))
        hits = owl_p.post_process_grounded_object_detection(found, threshold=0.1, target_sizes=[(side, side)])[0]
        if len(hits["scores"]) == 0:
            return None
        x0, y0, x1, y1 = (float(v) for v in hits["boxes"][int(hits["scores"].argmax())])
        return image.crop((max(0, x0), max(0, y0), min(image.width, x1), min(image.height, y1)))

    def embed(image: Image.Image) -> torch.Tensor:
        with torch.no_grad():
            out = dino(**dino_p(images=image, return_tensors="pt")).last_hidden_state[:, 0]
        return torch.nn.functional.normalize(out, dim=-1)[0]

    ref_crop = crop(reference)
    if ref_crop is None:
        raise SystemExit(f"subject {subject!r} not found in the reference {reference}")
    ref = embed(ref_crop)
    scores: dict[str, float | None] = {}
    for path in stills:
        c = crop(path)
        scores[path] = None if c is None else round(float(embed(c) @ ref), 4)
    print(json.dumps({"identity": scores}), flush=True)


if __name__ == "__main__":
    main()
